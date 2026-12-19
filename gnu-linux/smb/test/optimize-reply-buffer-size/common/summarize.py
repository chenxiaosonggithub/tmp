#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Validate one target / first-parent pair and export its SMB timings."""
import csv
import hashlib
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from statistics import median

MODES = ("nounix", "posix")
LABELS = ["", "FS_ATTRIBUTE", "规范化名称", "FILE_ALL", "安全描述符", "双 FLUSH",
          "末项 READ", "快照枚举", "不支持的 FSCTL", "五项复合请求",
          "4 KiB 清零", "取消稀疏标志", "4 MiB 压缩写", "命名流 READ",
          "读扩展属性", "不支持的查询类"]


def check(valid, message):
    if not valid:
        raise ValueError(message)


def one(pattern, text):
    matches = re.findall(pattern, text, re.M)
    check(len(matches) == 1, f"expected one match for {pattern!r}, got {len(matches)}")
    return matches[0]


def config(root):
    lines = (root / "case.conf").read_text().splitlines()
    cfg = dict(line.split("=", 1) for line in lines if line and not line.startswith("#"))
    for key in ("caseid", "order", "iterations"):
        cfg[key] = int(cfg[key])
    case = cfg["caseid"]
    check(1 <= case <= 15 and 1 <= cfg["order"] <= 15, "invalid caseid or order")
    check(cfg["iterations"] > 0, "invalid iteration count")
    for key in ("target", "parent"):
        check(re.fullmatch(r"[0-9a-f]{40}", cfg[key]), f"invalid {key} commit")
    check(cfg["target"] != cfg["parent"], "identical target and parent")
    program, kind = "query", "cifs"
    if case in (5, 6, 9):
        program, kind = "compound", "compound"
    elif case in (10, 11, 13):
        program, kind = "vfs", "stream" if case == 13 else "cifs"
    elif case == 12:
        program = "compress"
    check((cfg["program"], cfg["kind"]) == (program, kind), "wrong program or module")
    return cfg


def traffic(case, n, d):
    if case in (7, 8, 10, 11):
        return d["IOCTLs"] == (2 if case == 11 else 1) * n
    if case == 5:
        return d["Flushes"] == 2 * n
    if case == 12:
        return (d["Writes"] == n and d["W"] == n * 4194304
                and 0 < d["TX"] < n * 16384 + 65536)
    if case == 13:
        return d["Reads"] == n and d["R"] == n * 1024
    count = n * (5 if case == 9 else 1)
    return count <= d["QueryInfos"] <= count + 6 and (case != 6 or d["Reads"] == n)


def timings(log, case, count):
    check(re.findall(r"^MODE (\w+)$", log, re.M) == list(MODES), "wrong mount order")
    warmup = min(count, 48 if case == 12 else 4096)
    values = {}
    for segment in re.split(r"^MODE ", log, flags=re.M)[1:]:
        mode = segment.splitlines()[0]
        data = [json.loads(line) for line in re.findall(r"^DATA (.+)$", segment, re.M)]
        check([row["run"] for row in data] == [-1, 0, 1, 2, 3], f"{mode} runs")
        check([row["n"] for row in data] == [12, warmup, count, count, count],
              f"{mode} iteration counts")
        values[mode] = []
        for row in data:
            run = row["run"]
            check(row["case"] == case, f"{mode} run {run} case mismatch")
            check(traffic(case, row["n"], row["delta"]), f"{mode} run {run} traffic")
            if run > 0:
                check(row["ns"] > 10**10, f"{mode} run {run} took at most 10 seconds")
                values[mode].append(row["ns"])
    return values


def client_hashes(root, program, log):
    hashes = {}
    for digest, name in re.findall(r"^([0-9a-f]{64})  (.+)$", log, re.M):
        if name == "/sys/kernel/notes":
            continue
        # The temporary executable has a different directory on every boot.
        if Path(name).is_absolute() and Path(name).name == program:
            name = program
        else:
            check(name in (program + ".c", "measure.py", "client.sh", "case.conf"),
                  f"unexpected input {name}")
            check(hashlib.sha256((root / name).read_bytes()).hexdigest() == digest,
                  f"checksum mismatch for {name}")
        check(name not in hashes, f"duplicate checksum for {name}")
        hashes[name] = digest
    check({program, program + ".c", "measure.py", "client.sh"} <= hashes.keys(),
          "missing program or input checksum")
    return hashes


@dataclass
class Sample:
    environment: dict
    boots: tuple
    cifs: str
    ksmbd: str
    values: dict


def sample(root, folder, cfg, tag):
    build = (folder / f"{tag}-build.log").read_text()
    server = (folder / f"{tag}-server.log").read_text()
    client = (folder / f"{tag}.log").read_text()
    case = cfg["caseid"]
    check(client.endswith(f"PASS {tag} {case}\n"), "missing PASS")
    head, parent = build.splitlines()[:2]
    check(head == cfg[tag] and re.fullmatch(r"[0-9a-f]{40}", parent), "build commit")
    if tag == "target":
        check(parent == cfg["parent"], "first parent mismatch")
    check(one(r"^build_rc=(\d+)$", build) == "0" and "bzImage is ready" in build
          and "DEPMOD" in build and not re.search(r"warning:|error:", build, re.I),
          "incomplete build or compiler diagnostic")
    notes = one(r"^([0-9a-f]{64})  vmlinux.notes$", build)
    for log in (client, server):
        check(log.startswith("7.4.0-rc6+\n"), "kernel release")
        check(notes == one(r"^(\w+)  /sys/kernel/notes$", log), "kernel notes")
    ksmbd = one(r"^ksmbd (\w+)$", server)
    check(ksmbd == one(r"^ksmbd\.ko +Build ID: (\w+)$", build), "ksmbd Build ID")
    cifs, kind = one(r"^cifs (\w+) (\w+)$", client)
    check(kind == cfg["kind"], "CIFS module type")
    if kind == "cifs":
        expected = one(r"^cifs\.ko +Build ID: (\w+)$", build)
    else:
        expected = one(r"Build ID: (\w+)", (folder / f"{kind}-module.log").read_text())
    check(cifs == expected, "CIFS Build ID")
    mounts = re.findall(r"^//.+$", client, re.M)
    check(len(mounts) == 2, "mount count")
    for line, mode in zip(mounts, MODES):
        check(f",{mode}," in line and ",vers=3.1.1," in line, f"{mode} mount options")
    if case == 12:
        check(client.count("Compression: enabled (LZ77)") == 2, "compression negotiation")
    match = {
        "notes": notes,
        "config": one(r"^(\w+)  x86_64-build/\.config$", build),
        "bzImage": one(r"^(\w+)  .*bzImage$", build),
        "ksmbd.conf": one(r"^(\w+)  .*ksmbd\.conf$", server),
        "test file": one(r"^\S+ \d+ \d+ [0-9a-f]{64}$", server),
        "mounts": mounts,
        "client hashes": client_hashes(root, cfg["program"], client),
    }
    boots = (client.splitlines()[1], server.splitlines()[1])
    values = timings(client, case, cfg["iterations"])
    return Sample(match, boots, cifs, ksmbd, values)


def compare(root, folder):
    cfg = config(root)
    target = sample(root, folder, cfg, "target")
    parent = sample(root, folder, cfg, "parent")
    for key, value in target.environment.items():
        check(value == parent.environment[key], f"{key} differs between builds")
    check(all(a != b for a, b in zip(target.boots, parent.boots)), "unchanged boot ID")
    client_patch = cfg["caseid"] == 12
    check((target.cifs != parent.cifs) == client_patch, "unexpected CIFS Build ID comparison")
    check((target.ksmbd == parent.ksmbd) == client_patch, "unexpected ksmbd Build ID comparison")
    return cfg, {"target": target.values, "parent": parent.values}


def summary(values, mode):
    old, new = values["parent"][mode], values["target"][mode]
    p, q = median(old), median(new)
    spread = "分离" if max(new) < min(old) or max(old) < min(new) else "重叠"
    return p / 1e9, q / 1e9, (p - q) / 1e9, 100 * (p - q) / p, spread


def write(path, header, rows):
    with path.open("w", newline="") as fp:
        writer = csv.writer(fp, delimiter="\t", lineterminator="\n")
        writer.writerow(header.split())
        writer.writerows(rows)


def main():
    root = Path(__file__).absolute().parent
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else root / "results"
    cfg, values = compare(root, folder)
    order, case, n = cfg["order"], cfg["caseid"], cfg["iterations"]
    samples, rows = [], []
    for tag, groups in values.items():
        for mode, times in groups.items():
            for run, ns in enumerate(times, 1):
                samples.append([order, case, tag, cfg[tag][:12], mode, run, n, ns, ns / 1e9])
    for mode in MODES:
        p, q, saved, pct, spread = summary(values, mode)
        row = [order, case, LABELS[case], cfg["target"][:12], cfg["parent"][:12], mode, n,
               f"{p:.6f}", f"{q:.6f}", f"{saved:.6f}", f"{pct:.3f}", spread]
        rows.append(row)
        print(*row)
    write(folder / "summary.tsv",
          "order case workload target parent mount iterations parent_s target_s saved_s saved_pct ranges",
          rows)
    write(folder / "samples.tsv", "order case version commit mount run iterations ns seconds", samples)


if __name__ == "__main__":
    main()
