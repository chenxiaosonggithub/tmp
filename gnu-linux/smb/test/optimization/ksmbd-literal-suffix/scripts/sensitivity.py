#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Supplementary full scans only. No observations are removed from the main table."""
from math import log, expm1, comb
from statistics import mean
from pathlib import Path
from collections import defaultdict
import csv
import sys

out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "results"
data = defaultdict(list)
with (out / "pairs.csv").open() as f:
    for row in csv.DictReader(f):
        if row["group"] == "ab" and row["case"] == "all":
            data[row["fs"]].append(log(float(row["before_s"]) / float(row["after_s"])))
with (out / "sensitivity.csv").open("w") as f:
    writer = csv.writer(f, lineterminator="\n")
    writer.writerow(["fs", "pairs", "blocks", "pairs_above_minus_5pct",
                     "one_sided_sign_p", "omit_one_block_min_pct", "omit_one_block_max_pct"])
    for name, xs in data.items():
        n = len(xs)
        assert n % 2 == 0
        assert not any(x == log(.95) for x in xs)
        k = sum(x > log(.95) for x in xs)
        p = sum(comb(n,j) for j in range(k,n+1)) / 2**n
        blocks = [mean(xs[i:i+2]) for i in range(0,n,2)]
        loo = [100*expm1(mean(blocks[:i]+blocks[i+1:])) for i in range(len(blocks))]
        writer.writerow([name, n, n//2, k, f"{p:.8f}", f"{min(loo):.6f}", f"{max(loo):.6f}"])
