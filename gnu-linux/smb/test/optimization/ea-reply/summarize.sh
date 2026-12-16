#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run in results/ with target-bench.log and parent-bench.log.
set -euo pipefail
export LC_ALL=C
python3 - <<'PY'
import json
from decimal import Decimal
from pathlib import Path
from statistics import mean, median

modes = ("nounix", "posix")
scans = {"plain": 56, "attr": 14}
expected = [(mode, tree, i) for mode in modes for tree in scans for i in range(6)]
samples = ["version\tmode\ttree\trun\tscans\tseconds\tqueryinfos\tcreates\tcloses"
           "\tquerydirectories\tfailed\treconnects"]
results = {}
directories = {}
times = {}

for version in ("target", "parent"):
    log = Path(version + "-bench.log")
    lines = iter(log.read_text().splitlines())
    count = 0
    for line in lines:
        if line.startswith("{"):
            raise SystemExit(f"{log}: unexpected JSON without sample")
        if not line.startswith("sample "):
            continue
        fields = line.split()
        if len(fields) != 12 or count >= len(expected):
            raise SystemExit(f"{log}: unexpected sample: {line}")
        _, mode, tree, run, n, seconds, *counters = fields
        i = int(run)
        key = f"{version}-{mode}-{tree}-{i}"
        if (mode, tree, i) != expected[count] or int(n) != scans[tree]:
            raise SystemExit(f"{key}: expected {expected[count]} and its fixed scan count")
        count += 1
        result = json.loads(next(lines, "null"))
        t = Decimal(seconds)
        if (not isinstance(result, dict) or not t.is_finite() or t <= 10
                or result.get("command") != "getfattr -R -d" + (" " + tree) * scans[tree]
                or result.get("exit_codes") != [0] or result.get("times") != [float(t)]):
            raise SystemExit(f"{key}: invalid command, exit status or duration")

        q, c, x, d, failed, reconnects = map(int, counters)
        # The first lookup of the tree may issue one extra QUERY_INFO.
        allowed = (112000, 112001) if i == 0 else (112000,)
        if (q not in allowed or c != q + scans[tree] or x != c
                or failed or reconnects or d < scans[tree]
                or d != directories.setdefault((mode, tree), d)):
            raise SystemExit(f"{key}: invalid CIFS counters: {line}")
        samples.append("\t".join([version] + fields[1:]))
        results[key] = result
        if i:
            times.setdefault((version, mode, tree), []).append(t)
    if count != len(expected):
        raise SystemExit(f"{log}: missing sample {expected[count]}")

summary = ["mode\ttree\tmetric\tparent_s\ttarget_s\tsaved_s\tsaved_pct"]
for mode in modes:
    for tree in scans:
        for metric in (median, mean):
            p = metric(times["parent", mode, tree])
            t = metric(times["target", mode, tree])
            saved = p - t
            summary.append(f"{mode}\t{tree}\t{metric.__name__}\t{p}\t{t}\t{saved}\t{100*saved/p:.6f}")

Path("samples.tsv").write_text("\n".join(samples) + "\n")
Path("hyperfine.json").write_text(json.dumps(results, indent=2) + "\n")
Path("summary.tsv").write_text("\n".join(summary) + "\n")
print(*summary, sep="\n")
measured = [t for group in times.values() for t in group]
print(f"{len(measured)} measured runs, {min(measured)} to {max(measured)} s")
PY
