#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check all sample, module, CPU, ordering and file-name records."""
import csv
from hashlib import sha256
import json
from math import expm1, log
from pathlib import Path
from statistics import mean
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from verify import validate, cases
from plan import plan
from stats import summary

if not __debug__:
    raise SystemExit("Assertions must be enabled")
root = Path(__file__).resolve().parents[1]
out = Path(sys.argv[1]) if len(sys.argv) > 1 else root / "results"
logs = out / "logs"
build = (out / "modules.log").read_text()
tools = (out / "tools.log").read_text()
assert (out / "kernel.rc").read_text().strip() == "build_rc=0"
assert sha256((root / "ksmbd.patch").read_bytes()).hexdigest() in build
text = [x.split()[0] for x in build.splitlines() if x.endswith("/text")]
assert len(text) == 2 and text[0] == text[1]
versions = {}
samples = []
pairs = []
groups = []


def load_log(label, role, rows):
    lines = (logs / label / (role + ".log")).read_text().splitlines()
    assert lines[-1] == "exit=0" and "7.4.0-rc6+ 4 CPUs" in lines[0]
    plan_sha = sha256("".join(" ".join(map(str, r)) + "\n" for r in rows).encode()).hexdigest()
    assert f"{plan_sha}  {label}.plan" in lines and plan_sha in tools
    q = [s.split()[0] for s in lines if s.endswith("  ./query-pin" if label.startswith("pin") else "  ./query")]
    assert len(q) == 1 and q[0] in tools
    parts = {}
    for line in lines:
        if line.startswith("sample "):
            key = line.split()[1]
            assert key not in parts
            parts[key] = []
        elif parts:
            parts[key].append(line)
    assert list(parts) == [f"{g}-{n}-{v}" for g,n,v,*_ in rows]
    return parts


def cpu(lines, key):
    def values(when):
        row, = [x.split()[3:] for x in lines if x.startswith(f"{when} {key} cpu ")]
        return list(map(int, row))

    delta = [y-x for x,y in zip(values("before"), values("after"))]
    return sum(delta[:3]+delta[5:7]), delta[7]


def check_names(label, key1, key2):
    with ZipFile(logs / "names.zip") as z, TemporaryDirectory() as tmp:
        for i, _ in enumerate(cases()):
            a, b = [z.read(f"{label}/{k}-{i}.txt") for k in (key1, key2)]
            assert a == b, (label, i)
            Path(tmp, f"ref-{i}.txt").write_bytes(a)
        validate(Path(tmp, "ref"))


def verify_label(label):
    rows = list(plan(label))
    sl = load_log(label, "server", rows)
    cl = load_log(label, "client", rows)
    checks = [f"{g}-{n}-{tag}" for g,n,tag,_,_,check in rows if check]
    check_names(label, *checks)
    if label == "ext4":
        fs = (logs / "ext4-fs.log").read_text()
        assert fs.endswith("exit=0\n") and "ext4 mf-bench 20000" in fs
    records = {}
    for pos, (g, n, tag, scans, pdf, check) in enumerate(rows):
        key = f"{g}-{n}-{tag}"
        module = tag.replace("repeat", "base")
        server, client = sl[key], cl[key]
        iso, name, ver, digest, filename = server[0].split()
        assert name == f"server-{module}" and filename == name + ".ko"
        assert any(x.startswith(digest+"  ") and x.endswith("/"+filename)
                   for x in build.splitlines()), digest
        assert versions.setdefault(name, ver) == ver
        assert any((" ext4 " if label == "ext4" else " tmpfs ") in x for x in server)
        if label.startswith("pin"):
            assert sum(l.startswith("Cpus_allowed_list:") and l.split()[1] == "2" for l in server) == 1
        if check:
            assert len([x for x in client if x.endswith(" ok")]) == len(list(cases()))
        scpu = cpu(server, key)
        ccpu = cpu(client, key)
        for case, count, entries, pages in (("all", scans, 20002, 57), ("pdf", pdf, 200, 1)):
            if not count:
                continue
            file = logs / label / f"{key}-{case}.json"
            raw = file.read_text().strip()
            assert raw in client
            data = json.loads(raw)
            assert (data["scans"], data["entries"], data["pages"], data["checks"]) == (
                count, entries, pages, "ok")
            t = data["elapsed_ns"]/1e9
            assert t > 0
            ticks = (*scpu,*ccpu) if case == "all" else ("",)*4
            samples.append([label, g, case, n, tag, module, pos%2+1, iso, entries, pages, count,
                            data["elapsed_ns"], count/t, *ticks])
            records.setdefault((g,case), {}).setdefault(n, {})[tag] = (t, scpu[0], count)
    assert len(list((logs / label).glob("*.json"))) == sum(1 + bool(r[4]) for r in rows)
    for (g,case), by_n in records.items():
        alt = "repeat" if g == "aa" else "suffix"
        before, after = [], []
        orders = {"base": [], alt: []}
        busy = []
        for n, versions_by_n in by_n.items():
            a, cpu_a, count = versions_by_n["base"]
            b, cpu_b, other = versions_by_n[alt]
            assert count == other
            first = next(iter(versions_by_n))
            orders[first].append(log(a/b))
            busy.append(log(cpu_b/cpu_a))
            before.append(a)
            after.append(b)
            pairs.append([label, g, case, n, first, count, a, b, b-a, 100*(a/b-1), 100*(1-b/a)])
        if label in ("smoke", "pincheck"):
            continue
        assert len(orders["base"]) == len(orders[alt])
        row = [label, g, case, count, *summary(before, after),
               *[100*expm1(mean(xs)) for xs in orders.values()],
               100*expm1(mean(busy)) if case == "all" else ""]
        groups.append(row)
        print(" ".join(f"{v:.3f}" if isinstance(v,float) else str(v) for v in row))


def save(name, fields, rows):
    with (out / f"{name}.csv").open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(fields.split())
        for row in rows:
            assert len(row) == len(fields.split())
            w.writerow([f"{x:.9f}" if isinstance(x,float) else x for x in row])


for name in ("smoke", "tmpfs", "ext4", "pincheck", "pinned", "pinmore"):
    verify_label(name)
assert len(set(versions.values())) == 2
save("samples", "fs group case pair tag module order timestamp entries pages scans elapsed_ns "
     "scans_s server_busy_ticks server_steal_ticks client_busy_ticks client_steal_ticks", samples)
save("pairs", "fs group case pair first scans before_s after_s delta_s throughput_pct reduction_pct", pairs)
save("summary", "fs group case scans pairs before_s after_s delta_s reduction_pct median_time_rate_pct "
     "paired_pct ci_low ci_high lower_one_sided block_pct block_low block_high block_lower_one_sided "
     "pair_median_pct pair_min_pct pair_max_pct faster base_first_pct other_first_pct server_busy_pct", groups)
print(len(samples), "samples,", len(pairs), "pairs including smoke, A/A and PDF checks")
