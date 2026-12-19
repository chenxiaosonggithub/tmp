#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check one patch's Memory Savings table against two sets of ksmbd traces."""
import argparse
from collections import Counter
import csv
from pathlib import Path
import re

from cases import MODES, PAIRS

RESULTS = Path("results")
# Patch order, probe, handler sequence and request as named in Memory Savings.
# C=create Q=query_info D=query_dir X=close I=ioctl R=read W=write F=flush
EXPECTED = [
    (1, "dir-small", "CD", "CREATE + QUERY_DIRECTORY"),
    (1, "dir-large", "D", "QUERY_DIRECTORY"),
    (2, "acl-small", "Q", "QUERY_INFO (security)"),
    (3, "copy", "I", "IOCTL"),
    (3, "fixed-ioctl-compound", "CIX", "CREATE + IOCTL + CLOSE"),
    (4, "stream-named", "CQX", "CREATE + QUERY_INFO + CLOSE"),
    (4, "stream-single", "Q", "QUERY_INFO"),
    (5, "read", "CRX", "CREATE + READ + CLOSE"),
    (6, "write", "CWX", "CREATE + WRITE + CLOSE"),
    (7, "seek", "I", "IOCTL (16 B)"),
    (7, "ranges16-compound", "CIX", "CREATE + IOCTL (16 B) + CLOSE"),
    (7, "fiemap", "I", "IOCTL (16 KiB)"),
    (7, "ranges16k-compound", "CIX", "CREATE + IOCTL (16 KiB) + CLOSE"),
    (8, "ea-attr", "CQX", "CREATE + QUERY_INFO + CLOSE"),
    (8, "ea-single", "Q", "QUERY_INFO"),
    (9, "basic", "CQX", "CREATE + QUERY_INFO + CLOSE"),
    (10, "short", "CQX", "CREATE + QUERY_INFO + CLOSE"),
    (11, "normalized", "CQX", "CREATE + QUERY_INFO + CLOSE"),
    (11, "normalized-single", "Q", "QUERY_INFO"),
    (12, "security", "CQX", "CREATE + QUERY_INFO + CLOSE"),
    (12, "security-pair", "CQ", "CREATE + QUERY_INFO"),
    (13, "flush2", "FF", "FLUSH + FLUSH"),
    (14, "bad-fsctl", "CIX", "CREATE + IOCTL + CLOSE"),
    (14, "unsupported-ioctl-single", "I", "IOCTL"),
    (15, "reparse5", "CQIQX", "Reparse point chain (16 KiB)"),
    (15, "query5", "QQQQQ", "5 x FILE_BASIC_INFORMATION"),
    (16, "bad-info", "CQX", "CREATE + QUERY_INFO + CLOSE"),
]
HANDLERS = dict(open="C", query_info="Q", query_dir="D", close="X", ioctl="I",
                read="R", write="W", flush="F")


def allocations(path):
    pending = {}
    records = []
    trace = path.read_text()
    counts = re.search(r"entries-in-buffer/entries-written:\s*(\d+)/(\d+)", trace)
    if not counts or counts[1] != counts[2]:
        raise ValueError(f"incomplete trace: {path}")
    for line in trace.splitlines():
        pid = re.search(r"-(\d+)\s+\[\d+\]", line)
        if not pid:
            continue
        worker = int(pid[1])
        fn = re.search(r": smb2_(\w+)", line)
        if fn and fn[1] == "allocate_rsp_buf":
            record = {"pid": worker, "chain": "", "size": None, "kmalloc": None}
            pending[worker] = record
            records.append(record)
            continue
        if worker not in pending:
            continue
        record = pending[worker]
        if fn and fn[1] in HANDLERS:
            record["chain"] += HANDLERS[fn[1]]
        elif "series_alloc:" in line and record["size"] is None and not record["chain"]:
            record["size"] = int(re.search(r"size=(\d+)", line)[1])
        elif "kmalloc: call_site=smb2_allocate_rsp_buf" in line:
            if record["kmalloc"] is not None or record["chain"]:
                raise ValueError((path, worker, "unexpected kmalloc", line))
            record["kmalloc"] = int(re.search(r"bytes_req=(\d+)", line)[1])
    if not records:
        raise ValueError(f"no allocation records in {path}")
    for r in records:
        if r["size"] is None or r["kmalloc"] not in (None, r["size"]):
            raise ValueError((path, r))
    return Counter((r["chain"], r["size"], r["kmalloc"]) for r in records)


def inspect(tag, case, mode):
    return allocations(RESULTS / f"{tag}-{case}-{mode}.trace")


def claims(order):
    """Read request names, bytes and percentages from git show -s --format=%B."""
    message = Path("message.txt").read_text()
    table = message.split("Memory Savings:", 1)[1].split("Key Test Steps:", 1)[0]
    lines = [s.strip() for s in table.splitlines() if s.strip()]
    probes = [probe for i, *probe in EXPECTED if i == order]
    if not lines[0].startswith("Request") or len(lines) != len(probes) + 1:
        raise ValueError(f"unexpected Memory Savings table: {table}")
    for (name, chain, expected), line in zip(probes, lines[1:]):
        label, before, after, pct = line.rsplit(None, 3)
        if label != expected or not re.fullmatch(r"\d+\.\d\d%", pct):
            raise ValueError(line)
        sizes = {"parent": int(before.replace(",", "")), "target": int(after.replace(",", ""))}
        yield name, chain, label, sizes, pct[:-1]


def build(order, tag):
    target, parent, _ = PAIRS[order - 1]
    path = RESULTS / f"{tag}-build.log"
    text = path.read_text()
    commits = [target, parent] if tag == "target" else [parent]
    if text.splitlines()[:len(commits)] != commits or "build_rc=0" not in text:
        raise ValueError(f"wrong build for pair {order}: {path}")
    notes = re.search(r"^([a-f0-9]{64})  vmlinux\.notes$", text, re.M)
    module = re.search(r"^ksmbd\.ko\s+Build ID: ([a-f0-9]+)$", text, re.M)
    if not notes or not module:
        raise ValueError(f"missing build identifiers: {path}")
    return notes[1], module[1]


def evidence(path, keys):
    with path.open() as f:
        header = f.readline().strip()
    match = re.fullmatch(r"# probe=(\S+) boot=(\S+) notes=(\S+) ksmbd=(\S+)", header)
    if not match or match[1] != path.stem or (match[3], match[4]) != keys:
        raise ValueError(f"wrong trace or guest build: {path}")
    return match[2]


def measurement(case, mode, chain, counts):
    # CIFS path lookup sends separate FILE_ALL / POSIX information requests
    # during open. The complete distribution remains in allocations.tsv.
    data = Counter()
    lookup = 9388 if mode == "nounix" else 9404
    for (cmd, size, _), n in counts.items():
        if cmd == chain and not (cmd == "CQX" and size == lookup):
            data[size] += n
    # Four calls by default. Each ACL, copy or seek call sends two requests.
    # Four EA files each cause four queries. The directory walk uses all pages
    # after the initial CREATE + QUERY_DIRECTORY. libsmb2 excludes its setup.
    expected = {"acl-small": 8, "copy": 8, "seek": 8, "ea-attr": 16, "write": 10,
                "dir-large": 63 if mode == "nounix" else 95}.get(case, 4)
    if len(data) != 1 or sum(data.values()) != expected:
        raise ValueError((case, mode, chain, expected, counts))
    actual = next(iter(data))
    return actual, expected, counts[chain, actual, actual]


def tsv(name, header, rows):
    with (RESULTS / name).open("w", newline="") as out:
        writer = csv.writer(out, delimiter="\t", lineterminator="\n")
        writer.writerow(header.split())
        writer.writerows(rows)


def check(order, tag=None):
    commit = PAIRS[order - 1][0][:12]
    tags = (tag,) if tag else ("target", "parent")
    builds = {side: build(order, side) for side in tags}
    boots = {}
    audit, rows, failed = [], [], []
    for case, chain, label, sizes, pct in claims(order):
        for mode in MODES:
            observed = {}
            for side in tags:
                path = RESULTS / f"{side}-{case}-{mode}.trace"
                boot = evidence(path, builds[side])
                if boots.setdefault(side, boot) != boot:
                    raise ValueError(f"multiple {side} boots: {path}")
                counts = allocations(path)
                for (cmd, b, km), n in sorted(counts.items(), key=str):
                    audit.append([path.stem, cmd or "-", b, km or "-", n])
                observed[side] = measurement(case, mode, chain, counts)
            reduction = "-"
            if not tag:
                reduction = f"{100 * (1 - observed['target'][0] / observed['parent'][0]):.2f}"
            ok = all(observed[s][0] == sizes[s] for s in tags) and (tag is not None or pct == reduction)
            status = "PASS" if ok else "MISMATCH"
            if not ok:
                failed.append((case, mode, sizes, pct, observed, reduction))
            for side in tags:
                rows.append([commit, case, mode, side, chain, *observed[side],
                             sizes[side], pct, reduction, status, label])
            print(commit, case, mode, status, {s: observed[s][0] for s in tags}, reduction)
    if not tag:
        if boots["target"] == boots["parent"] or builds["target"][1] == builds["parent"][1]:
            raise ValueError("expected separate boots and different ksmbd modules")
        tsv("allocations.tsv", "trace chain kvmalloc_size kmalloc_bytes_req count", audit)
        tsv("memory.tsv", "commit probe mode kernel chain bytes requests kmalloc_confirmed "
            "expected_bytes expected_pct observed_pct status request", rows)
    if failed:
        raise ValueError(f"Memory Savings mismatch: {failed}")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("order", type=int, choices=range(1, len(PAIRS) + 1))
    parser.add_argument("--tag", choices=("target", "parent"),
                        help="check one side immediately, without writing the paired tables")
    args = parser.parse_args()
    check(args.order, args.tag)
