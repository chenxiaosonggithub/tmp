#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Verify the same-boot module comparison. Run from results/."""
import argparse
import re
from pathlib import Path
from statistics import mean, median

from summarize import CASES, N, boot_id, counters, read, require, samples

ORDER = "target parent target parent parent target parent target target parent parent target".split()
RUNS = [(mode, length, 0) for mode, length in CASES]


def check_server(key, version):
    server = read(version + "-verify.log")
    mod = re.search(r"^ksmbd ID (\w+)$", server, re.M)[1]
    digest = re.search(r"^(\w{64})  .*/ksmbd\.ko$", server, re.M)[1]
    cfg = re.search(r"^(\w{64})  .*/ksmbd\.conf$", server, re.M)[1]
    boot = boot_id(read("parent-verify.log"))
    lines = read(key + "-server.log").splitlines()
    files = [s for s in server.splitlines() if s.startswith("file ")]
    expect = [f"boot {boot}", f"ksmbd {mod}", f"sha256 {digest}",
              f"config {cfg}", server.splitlines()[0], *files]
    require(lines[:-2] == expect, key + " module, boot, configuration or test files")
    before, after = [s.split() for s in lines[-2:]]
    fields = "SMB2_QUERY_INFO SMB2_CREATE SMB2_CLOSE success warning error other requests".split()
    require(before == ["before"] + ["0"] * len(fields) and after[0] == "after", key + " counts")
    ctrl = [counters(read(version + "-ctrl." + when)) for when in ("before", "after")]
    expected = [ctrl[1][cmd] - ctrl[0][cmd] +
                ((N - 1) * len(CASES) if cmd in ("SMB2_QUERY_INFO", "success", "requests") else 0)
                for cmd in fields]
    require(list(map(int, after[1:])) == expected, f"{key} server counts {after}")


def metadata(text):
    return [s for s in text.splitlines() if not s.startswith(("checked ", "{", "bench "))]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pairs", type=int, choices=(4, 5), default=4,
                        help="measured pairs, excluding the warmup pair")
    count = parser.parse_args().pairs
    order = ORDER[:2 * (count + 1)]
    expected = {f"pair-{i}-{v}-{role}.log" for i, v in enumerate(order)
                for role in ("client", "server")}
    require({p.name for p in Path(".").glob("pair-*.log")} == expected,
            "pair logs do not match the expected order and pair count")
    rows = ["block\tpair\tphase\tversion\tmode\tlength\tcount\tseconds"]
    times = {}
    client = metadata(read("parent-bench.log"))
    for i, version in enumerate(order):
        key = f"pair-{i}-{version}"
        check_server(key, version)
        log = read(key + "-client.log")
        require(metadata(log) == client, key + " client boot, tools, mounts or module")
        phase = "warmup" if i < 2 else "measured"
        for (mode, length), (_, _, _, t) in zip(CASES, samples(key, log, RUNS), strict=True):
            rows.append(f"{i}\t{i//2}\t{phase}\t{version}\t{mode}\t{length}\t{N}\t{t}")
            times[mode, length, i//2, version] = t

    summary = ["mode\tlength\tmetric\tparent_s\ttarget_s\tsaved_s\tsaved_pct\tpaired_saved_s\tpaired_saved_pct\tfaster"]
    pairs = ["mode\tlength\tpair\tfirst\tparent_s\ttarget_s\tsaved_s\tsaved_pct"]
    for mode, length in CASES:
        parent = [times[mode, length, j, "parent"] for j in range(1, count + 1)]
        target = [times[mode, length, j, "target"] for j in range(1, count + 1)]
        saved = [p - t for p, t in zip(parent, target)]
        pct = [100 * d / p for d, p in zip(saved, parent)]
        for j, (p, t, d, rate) in enumerate(zip(parent, target, saved, pct), 1):
            pairs.append(f"{mode}\t{length}\t{j}\t{ORDER[2*j]}\t{p}\t{t}\t{d}\t{rate:.6f}")
        for metric in (median, mean):
            p, t = metric(parent), metric(target)
            summary.append(f"{mode}\t{length}\t{metric.__name__}\t{p}\t{t}\t{p-t}\t{100*(p-t)/p:.6f}"
                           f"\t{metric(saved)}\t{metric(pct):.6f}\t{sum(d > 0 for d in saved)}/{count}")
    for name, table in (("paired-samples", rows), ("pairs", pairs), ("paired-summary", summary)):
        Path(name + ".tsv").write_text("\n".join(table) + "\n")
    print(*pairs, *summary, sep="\n")
    print("Verified", len(times), "runs including warmups,", min(times.values()), "to", max(times.values()), "s")


if __name__ == "__main__":
    main()
