#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run from results/ to verify the counterbalanced ksmbd module comparison."""
import hashlib
import json
import re
from decimal import Decimal
from pathlib import Path
from statistics import mean, median

ORDER = "target parent target parent parent target parent target target parent".split()
MODES = ("nounix", "posix")
N = 200000


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check_server(key, version, boot):
    primary = Path(version + "-verify.log").read_text()
    mod = re.search(r"^ksmbd ID (\w+)$", primary, re.M)[1]
    digest = re.search(r"^(\w{64})  .*/ksmbd\.ko$", primary, re.M)[1]
    cfg = re.search(r"^(\w{64})  .*/ksmbd\.conf$", primary, re.M)[1]
    inode = re.search(r"^file /tmp/s_test/\S{64} inode (\d+) bytes 5 ", primary, re.M)[1]
    lines = Path(key + "-server.log").read_text().splitlines()
    require(lines[:5] == [f"boot {boot}", f"ksmbd {mod}", f"sha256 {digest}",
                          f"config {cfg}", f"file {inode} 5"], key + " server identity")
    before, after = [s.split() for s in lines[5:]]
    require(before == ["before"] + ["0"] * 7 and after[0] == "after" and len(after) == 8,
            key + " server counters")
    delta = [int(a) - int(b) for a, b in zip(after[1:], before[1:])]
    # The primary control had two successful queries plus the same mount overhead.
    require(delta == [2*N + 14, 14, 14, 2*N + 56, 0, 4, 4], f"{key} server delta {delta}")


def metadata(lines):
    return [s for s in lines if not s.startswith(("checked ", "{", "bench "))]


def check_client(key, expected):
    lines = Path(key + "-client.log").read_text().splitlines()
    require(metadata(lines) == expected, key + " client boot, tools, mounts or module")
    indices = [i for i, line in enumerate(lines) if line.startswith("bench ")]
    require(len(indices) == len(MODES) and len(lines) == len(expected) + 6, key + " samples")
    for mode, i in zip(MODES, indices):
        fields = lines[i].split()
        require(fields[:4] == ["bench", mode, "0", str(N)] and
                fields[5:] == [str(N), "0", "0", "0", "0"] and
                lines[i-2] == f"checked {N} size 5" and lines[i+1] == f"unmounted {mode}",
                key + " " + mode + " query validation")
        t = Decimal(fields[4])
        hf = json.loads(lines[i-1], parse_float=Decimal)
        require(t.is_finite() and t > 10 and hf["times"] == [t] and
                hf["command"] == f"./query {N}" and hf["exit_codes"] == [0],
                key + " " + mode + " hyperfine")
        yield mode, t


def main():
    # Use the new boot IDs for all blocks. The rest must match the primary run.
    server = Path("paired-verify.log").read_text().splitlines()
    original = Path("target-verify.log").read_text().splitlines()
    original[4] = server[4]
    require(server == original, "server data or configuration changed")
    primary = Path("target-bench.log").read_text()
    script = Path("../client.sh").read_bytes()
    single = script.replace(b"{0..5}", b"0").replace(b"client.sh", b"single.sh")
    old = hashlib.sha256(script).hexdigest() + "  client.sh"
    new = hashlib.sha256(single).hexdigest() + "  single.sh"
    require(old in primary and primary.endswith("complete bench\n"), "primary client")
    expected = metadata(primary.replace(old, new).splitlines())
    expected[1] = Path("pair-0-target-client.log").read_text().splitlines()[1]
    require(re.fullmatch(r"[0-9a-f-]{36}", expected[1]) and expected[1] != server[4],
            "client boot ID")
    rows = ["block\tpair\tphase\tversion\tmode\tcount\tseconds"]
    times = {}
    for i, version in enumerate(ORDER):
        key = f"pair-{i}-{version}"
        check_server(key, version, server[4])
        phase = "warmup" if i < 2 else "measured"
        for mode, t in check_client(key, expected):
            rows.append(f"{i}\t{i//2}\t{phase}\t{version}\t{mode}\t{N}\t{t}")
            times[mode, i//2, version] = t

    summary = ["mode\tmetric\tparent_s\ttarget_s\tsaved_s\tsaved_pct\tpaired_saved_s\tpaired_saved_pct"]
    for mode in MODES:
        parent = [times[mode, j, "parent"] for j in range(1, 5)]
        target = [times[mode, j, "target"] for j in range(1, 5)]
        saved = [p - t for p, t in zip(parent, target)]
        pct = [100 * d / p for d, p in zip(saved, parent)]
        for j, (d, rate) in enumerate(zip(saved, pct), 1):
            print(f"{mode} blocks {2*j},{2*j+1} parent - target = {d} s ({rate:.6f}%)")
        # Difference of medians and median of paired differences may diverge.
        for metric in (median, mean):
            p, t = metric(parent), metric(target)
            summary.append(f"{mode}\t{metric.__name__}\t{p}\t{t}\t{p-t}\t{100*(p-t)/p:.6f}"
                           f"\t{metric(saved)}\t{metric(pct):.6f}")
    Path("paired-samples.tsv").write_text("\n".join(rows) + "\n")
    Path("paired-summary.tsv").write_text("\n".join(summary) + "\n")
    print(*summary, sep="\n")
    print("Verified all 20 runs, including 4 warmups, minimum", min(times.values()), "s")


if __name__ == "__main__":
    main()
