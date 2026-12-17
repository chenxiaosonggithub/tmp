#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Verify the CIFS logs and recalculate matched differences. No external packages."""
import csv
import hashlib
import json
import re
from pathlib import Path
from statistics import mean, median

ROOT = Path(__file__).resolve().parent / "results"
REVS = {"set": "b624dc8dfa9f7d2b09e8670a2ef0018892396822",
        "query": "e584cd5e4f724e7333b1ebd597de107d85943001",
        "base": "12049d4c57a30936eacf2918f61091a2f3d9b6ff"}
PARENTS = {"set": "query", "query": "base"}
MODES = ("nounix", "posix")
N = 180000
PAIRS = 6


def require(test, message):
    if not test:
        raise ValueError(message)


def read(name):
    return (ROOT / (name + ".log")).read_text()


def match(pattern, log):
    found = re.findall(pattern, log, re.M)
    require(len(found) == 1, f"expected one match for {pattern}, got {found}")
    return found[0]


def table(name, header, rows):
    with (ROOT / (name + ".tsv")).open("w", newline="") as f:
        writer = csv.writer(f, delimiter="\t", lineterminator="\n")
        writer.writerow(header.split())
        writer.writerows(rows)


def build_info(v):
    s = read(v + "-build")
    require(s.splitlines()[0] == REVS[v], v)
    for flag in ["build_rc=0", "CONFIG_CIFS_STATS2=y", "bzImage is ready", "DEPMOD"]:
        require(flag in s, f"{v} missing {flag}")
    return {k: match(r"^([a-f0-9]{64})  .*" + re.escape(k) + "$", s)
            for k in [".config", "bzImage", "cifs.ko", "ksmbd.ko", "vmlinux.notes"]} | {
        mod: match(r"^" + mod + r"\.ko +Build ID: (\w+)$", s) for mod in ["cifs", "ksmbd"]}


def blocks():
    for op, parent in PARENTS.items():
        for v in (op, parent):
            for phase in ("control", "boot"):
                yield phase, op, v, 0, f"{v}-{op}-{phase}"
        for i in range(PAIRS + 1):
            order = (op, parent) if i == 0 or i % 2 else (parent, op)
            for v in order:
                yield "pair", op, v, i, f"pair-{op}-{i}-{v}"


def client(builds):
    shared, mounts, boots, times, rows = set(), {}, {}, {}, []
    order = {op: [] for op in PARENTS}
    src = hashlib.sha256((ROOT.parent / "info.c").read_bytes()).hexdigest()
    for phase, op, v, index, name in blocks():
        s = read(name)
        label = f"{phase} {op} {v} {index}"
        require(s.startswith("block " + label + "\n") and s.rstrip().endswith("complete " + label), name)
        b = builds[v]
        require("cifs " + b["cifs"] + "\n" in s and b["cifs.ko"] + "  modules/" + v + ".ko" in s, name)
        require(b["vmlinux.notes"] + "  /sys/kernel/notes" in s, name)
        if phase == "pair":
            order[op].append(f"start {op} {index} {v}")
        require(src + "  info.c" in s, f"source mismatch {name}")
        lines = s.splitlines()
        boot = "base" if phase == "pair" else v
        require(lines[3] == boots.setdefault(boot, lines[3]), name)
        shared.add(tuple(lines[2:3] + lines[4:7] + lines[8:12]))
        for mode, mount in zip(MODES, re.findall(r"^//.*$", s, re.M), strict=True):
            opts = set(mount.split()[-1].split(","))
            require({mode, "vers=3.1.1", "nohandlecache", "nostrictsync", "actimeo=3600",
                     "closetimeo=0"} <= opts and mounts.setdefault(mode, mount) == mount, name)
        seq = [0, 1] if phase == "boot" else [index]
        expected = [(m, i) for m in MODES for i in seq]
        samples = [line.split()[1:] for line in lines if line.startswith("sample ")]
        raw = [json.loads(line) for line in lines if line.startswith("{")]
        require(len(raw) == (0 if phase == "control" else len(expected)), name)
        n = 10 if phase == "control" else N
        for j, ((mode, i), fields) in enumerate(zip(expected, samples, strict=True)):
            m, r, count, t, *counters = fields
            require((m, int(r), int(count)) == (mode, i, n), name)
            counts = list(map(int, counters))
            info = [n, 0] if op == "set" else [0, n]
            pools = [0, 2*n] if v == op else [n, n]
            require(counts == info + [0]*6 + pools + [n], f"{name}: {fields}")
            if phase == "control":
                require(t == "-", name)
                continue
            hf = raw[j]
            require(hf["exit_codes"] == [0] and hf["command"] == f"./info {op} {n}" and
                    hf["times"] == [float(t)] and float(t) > 10, name)
            times[phase, op, mode, i, v] = float(t)
            rows.append([phase, op, m, i, v, n, t, *counts, hf["user"], hf["system"]])
    require(len(shared) == 1 and len(set(boots.values())) == 3, "changed setup or missing reboot")
    for op, sequence in order.items():
        log = read("order-" + op).splitlines()
        require(log[-1] == "finished " + op and
                [line for line in log if line.startswith("start ")] == sequence, "pair order " + op)
    table("samples", "phase op mount round version N seconds SetInfos QueryInfos Creates Closes "
          "Flushes other failed reconnects large small SMBs user_s system_s", rows)
    print(f"{len(times)} timed runs including warmups, {min(times.values()):.6f}..{max(times.values()):.6f} s")
    return times


def compare(times):
    pairs, summary = [], []
    for op, parent in PARENTS.items():
        for mode in MODES:
            for phase, n in (("boot", 1), ("pair", PAIRS)):
                baseline, target, delta, pct = [], [], [], []
                for i in range(1, n + 1):
                    a = times[phase, op, mode, i, parent]
                    b = times[phase, op, mode, i, op]
                    baseline.append(a)
                    target.append(b)
                    delta.append(a-b)
                    pct.append((a-b)*100/a)
                    first = op if i % 2 else parent
                    pairs.append([phase, op, mode, i, first, a, b, f"{a-b:.9f}", f"{pct[-1]:.6f}"])
                fields = [median(baseline), median(target), median(delta), median(pct),
                          mean(delta), min(delta), max(delta), sum(baseline), sum(target),
                          sum(delta), sum(delta)*100/sum(baseline)]
                wins = sum(d > 0 for d in delta)
                summary.append([phase, op, mode, *[f"{x:.6f}" for x in fields], wins, n])
                print(phase, op, mode, *(f"{x:+.4f}" for x in fields), f"{wins}/{n}")
    table("pairs", "phase op mount round first parent_s target_s saved_s saved_pct", pairs)
    table("summary", "phase op mount parent_median_s target_median_s median_saved_s "
          "median_saved_pct mean_saved_s min_saved_s max_saved_s total_parent_s total_target_s "
          "total_saved_s total_saved_pct wins rounds", summary)


def server(builds):
    """Compare ksmbd command counts with equal numbers of control mounts."""
    common = set()
    boots = {}
    counts = {}
    for path in sorted(ROOT.glob("*.log")):
        s = path.read_text()
        if "ksmbd ID " not in s:
            continue
        tag = "base" if path.stem == "cleanup" else path.stem.split("-")[0]
        b = builds[tag]
        lines = s.splitlines()
        require(lines[4] == boots.setdefault(tag, lines[4]), path)
        common.add(tuple(lines[:4] + lines[5:11]))
        require(b["ksmbd.ko"] in s and b["ksmbd"] in s and b["vmlinux.notes"] in s, path)
        c = {k: int(v) for k, v in re.findall(r"^(\w+):\s+(\d+)$", s, re.M)}
        require(c["clients"] == c["open_files"] == 0, path)
        counts[path.stem] = c
    require(len(common) == 1 and len(set(boots.values())) == 3, "server setup changed")

    def diff(a, b):
        return {k: counts[b][k] - v for k, v in counts[a].items()}

    for op, parent in PARENTS.items():
        for v in (op, parent):
            key = f"{v}-{op}"
            pre = "query-set-postboot" if v == op == "query" else v + "-start"
            if key + "-preboot" in counts:
                control = diff(pre, key + "-preboot")
            else:
                # With no snapshot between control and boot, check against
                # an identical control repeated after the boot measurement.
                control = diff(key + "-postboot", key + "-postcontrol")
            both = diff(pre, key + "-postboot")
            # Each mount includes a size check before the loop and after each run.
            cmd = "SMB2_" + op.upper() + "_INFO"
            require(control["warning"] == 0 and control["error"] == control["other"], key)
            require(control["SMB2_SET_INFO"] == (20 if op == "set" else 0), key)
            require(control["SMB2_QUERY_INFO"] == (38 if op == "query" else 18), key)
            extra = {k: 2*value for k, value in control.items()}
            extra[cmd] += 4*N - 20
            extra["SMB2_QUERY_INFO"] += 2
            extra["success"] += 4*N - 20 + 2
            require(extra == both, f"unexpected boot counts {key}: {both}")
            print(key, "boot + control OK", "errors", both["error"], "other", both["other"])
            if v == op:
                reference = control
            else:
                require(reference == control, f"control changed between builds {op}")
        pair = diff(f"base-{op}-prepair", f"base-{op}-postpair")
        blocks = 2*(PAIRS+1)
        extra = {k: value*blocks for k, value in control.items()}
        extra[cmd] += blocks*(2*N-20)
        extra["success"] += blocks*(2*N-20)
        require(extra == pair, f"unexpected paired counts {op}: {pair}")
        print(op, "paired vs control OK", "errors", pair["error"], "other", pair["other"])


    prev = "base-query-postpair"
    for mode in MODES:
        key = "base-mount-" + mode
        if key in counts:
            c = diff(prev, key)
            require(c["warning"] == 0 and c["error"] == c["other"] == 2, key)
            print(mode, "mount only", "errors", c["error"], "other", c["other"])
            prev = key
    if "cleanup" in counts:
        require(counts["cleanup"] == counts[prev] and "removed test file and name" in read("cleanup"),
                "unexpected activity or missing cleanup")


if __name__ == "__main__":
    builds = {v: build_info(v) for v in REVS}
    for key in builds["set"]:
        require(len({b[key] for b in builds.values()}) == (3 if key in ("cifs", "cifs.ko") else 1), key)
    compare(client(builds))
    server(builds)
