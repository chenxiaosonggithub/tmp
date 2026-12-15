#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run in the directory containing both client logs."""

import csv
import re
from pathlib import Path
from statistics import mean, median, stdev


OPS = 120_000
RUNS = 10
MIN_NS = 10_000_000_000


def load(version):
    path = Path(f"{version}-client.log")
    lines = path.read_text().splitlines()
    if not lines or not lines[0].startswith("dialect=0x311 ") or not lines[0].endswith(" bytes=1024"):
        raise SystemExit(f"{path}: expected SMB 3.1.1 and 1024-byte writes")
    count = 1 + OPS * (RUNS + 1)
    if lines[-1] != f"verified {count} CREATE+WRITE(1024)+CLOSE including setup":
        raise SystemExit(f"{path}: response verification missing")
    durations = []
    for line_no, line in enumerate(lines, 1):
        fields = line.split()
        if not fields or fields[0] not in ("warmup", "sample"):
            continue
        i = len(durations)
        expected = ["warmup" if i == 0 else "sample", str(i), str(OPS)]
        if (i > RUNS or len(fields) != 4 or fields[:3] != expected
                or not re.fullmatch(r"[1-9][0-9]*", fields[3])):
            raise SystemExit(f"{path}:{line_no}: invalid timing record: {line}")
        ns = int(fields[3])
        if ns < MIN_NS:
            raise SystemExit(f"{path}:{line_no}: {fields[0]} {i} took {ns} ns, "
                             f"below the 10 s minimum ({MIN_NS} ns)")
        durations.append(ns)
    if len(durations) != RUNS + 1:
        raise SystemExit(f"{path}: expected one warmup and {RUNS} samples")
    return durations[1:]


def main():
    data = {v: load(v) for v in ("parent", "target")}
    with open("samples.csv", "w", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(["version", "run", "compounds", "elapsed_s"])
        for version, times in data.items():
            for i, ns in enumerate(times, 1):
                out.writerow([version, i, OPS, f"{ns / 1e9:.9f}"])
            print(f"{version}: range {min(times) / 1e9:.6f}..{max(times) / 1e9:.6f} s, "
                  f"sample stdev {stdev(times) / 1e9:.6f} s")

    with open("summary.csv", "w", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(["metric", "parent_s", "target_s", "delta_s", "change_pct"])
        for stat in (median, mean):
            p = stat(data["parent"])
            t = stat(data["target"])
            delta = t - p
            pct = 100 * delta / p
            out.writerow([stat.__name__, f"{p / 1e9:.10f}", f"{t / 1e9:.10f}",
                          f"{delta / 1e9:+.10f}", f"{pct:+.6f}"])
            print(f"{stat.__name__}: parent {p / 1e9:.6f} s -> target {t / 1e9:.6f} s, "
                  f"delta {delta / 1e9:+.6f} s ({pct:+.2f}%), "
                  f"{p / OPS / 1000:.3f} -> {t / OPS / 1000:.3f} us/compound")


if __name__ == "__main__":
    main()
