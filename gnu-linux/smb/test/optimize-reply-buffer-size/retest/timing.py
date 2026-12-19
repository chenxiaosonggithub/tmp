#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Verify one target/first-parent timing pair in the current directory."""
import argparse
import csv
import json
import re
from statistics import mean, median, stdev

from cases import CASES, MODES, PAIRS, TAGS
from client import COUNTS, RESULTS, ROUNDS, SPECIAL, check_counts, require

STATS = ("QueryDirectories", "QueryInfos", "IOCTLs", "Reads", "Writes", "Flushes")


def tsv(name, header, rows):
    with (RESULTS / name).open("w", newline="") as out:
        writer = csv.writer(out, delimiter="\t", lineterminator="\n")
        writer.writerow(header.split())
        writer.writerows(rows)


def server(order, tag, phase="timing"):
    target, parent, _ = PAIRS[order - 1]
    build = (RESULTS / f"{tag}-build.log").read_text()
    commits = [target, parent] if tag == "target" else [parent]
    require(build.splitlines()[:len(commits)] == commits and "build_rc=0" in build.splitlines(),
            (tag, "wrong build", commits))
    log = (RESULTS / f"{tag}-compile.log").read_text()
    require(not re.search(r"fail!|error:|\*\*\*", log, re.I), (tag, "build failed"))
    for stage in ("configuration written|No change to", "bzImage is ready",
                  r"MODPOST|LD .*\.ko", "DEPMOD"):
        require(re.search(stage, log), (tag, "missing build stage", stage))

    info = json.loads((RESULTS / f"{tag}-server.json").read_text())
    config = re.search(r"^([a-f0-9]{64})  x86_64-build/\.config$", build, re.M)
    module = re.search(r"^ksmbd\.ko\s+Build ID: ([a-f0-9]+)$", build, re.M)
    require(config and info["notes"] + "  vmlinux.notes" in build.splitlines(), (tag, "kernel"))
    require(module and info["module"] == "ksmbd" and module[1] == info["build_id"], (tag, "ksmbd"))
    info["kernel_config"] = config[1]
    info["binaries"] = (RESULTS / f"{tag}-bin.sha256").read_text()
    restore = (RESULTS / f"{tag}-restore.log").read_text().splitlines()
    for exe in ("compound", "extra", "fixed", "query"):
        path = f"/tmp/series/{exe}"
        require(re.search(r"^[a-f0-9]{64}  " + path + "$", info["binaries"], re.M)
                and path + ": OK" in restore, (tag, path))

    tree = (RESULTS / "tree.sha256").read_text().strip()
    stop = RESULTS / f"{tag}-stop.log"
    if not stop.exists():
        stop = RESULTS / f"{tag}-cleanup.log"
    text = stop.read_text()
    require(tree == info["tree"] and f"tree verified {tree}" in text.splitlines(), stop)
    for key in ("clients", "open_files"):
        require(re.search(rf"^{key}:\s+0$", text, re.M), (stop, key))
    if phase == "timing":
        complete = RESULTS / f"{tag}-complete"
        require(complete.read_text().strip() == f"PASS {order} {tag}", complete)
    else:
        trace = RESULTS / f"{tag}-serve.log"
        require(trace.read_text().splitlines()[-1] == "trace disabled", trace)
    return info


def mounted_timing(tag, name, mode, host):
    path = RESULTS / f"{tag}-{name}-{mode}.jsonl"
    meta, warm, *runs = [json.loads(line) for line in path.read_text().splitlines()]
    require((meta["tag"], meta["name"], meta["mode"]) == (tag, name, mode), path)
    require(meta["kernel"] == host["kernel"] and meta["notes"] == host["notes"], path)
    if name in SPECIAL:
        build = (RESULTS / "compound-module.log").read_text()
        module = re.search(r"^\s*Build ID: ([a-f0-9]+)$", build, re.M)
        require(meta["module"] == "compound", path)
    else:
        build = (RESULTS / f"{tag}-build.log").read_text()
        module = re.search(r"^cifs\.ko\s+Build ID: ([a-f0-9]+)$", build, re.M)
        require(meta["module"] == "cifs", path)
    require(module and meta["build_id"] == module[1], (path, "client module"))
    require({mode, "vers=3.1.1", "nohandlecache"} <= set(meta["options"])
            <= set(meta["actual"].split(",")), (path, "mount"))

    n = COUNTS[name]
    require(len(runs) == ROUNDS and warm["n"] == max(1, n // 24), path)
    previous = meta["start_ns"]
    for i, sample in enumerate([warm, *runs]):
        require(sample["run"] == i and sample["ns"] > 0, (path, i))
        if i:
            require(sample["n"] == n and sample["ns"] > 10**10, (path, i, "count/time"))
            require(previous < sample["end_ns"], (path, i, "clock"))
            previous = sample["end_ns"]
        check_counts(name, sample["n"], sample["delta"])
    return meta, runs


def check_side(order, tag):
    host = server(order, tag)
    if order == 6:
        import direct
        errors = direct.verify_server(tag)
        print(tag, "libsmb2 ksmbd error counter delta", errors)
    data = {}
    for number, name, _ in CASES:
        if number != order:
            continue
        for mode in MODES:
            if name == "write":
                meta, runs = direct.timing(tag, mode, host)
            else:
                meta, runs = mounted_timing(tag, name, mode, host)
            for field in ("boot", "share", "build_id"):
                key = f"client_{field}"
                require(host.setdefault(key, meta[field]) == meta[field], (tag, name, mode, key))
            if name == "write":
                require(host.setdefault("first_ns", meta["bench_start_ns"]) == meta["bench_start_ns"]
                        and host.setdefault("last_ns", meta["bench_end_ns"]) == meta["bench_end_ns"]
                        and host["first_ns"] < host["last_ns"], (tag, "libsmb2 clock"))
            else:
                require(meta["start_ns"] > host.get("last_ns", 0), (tag, name, mode, "order"))
                host.setdefault("first_ns", meta["start_ns"])
                host["last_ns"] = runs[-1]["end_ns"]
            data[name, mode] = meta, runs
    require(data and host["boot"] and host["client_boot"] and host["boot"] != host["client_boot"],
            (tag, "guest boot IDs"))
    return host, data


def check(order, tag=None):
    commit = PAIRS[order - 1][0][:12]
    if tag:
        _, data = check_side(order, tag)
        print("PASS", commit, tag, len(data) * ROUNDS, "samples")
        return

    target, after_data = check_side(order, "target")
    parent, before_data = check_side(order, "parent")
    for key in ("kernel", "kernel_config", "binaries", "uuid", "config", "tree",
                "client_share", "client_build_id"):
        require(parent[key] == target[key], (commit, "mismatch", key))
    require(len({h[k] for h in (target, parent) for k in ("boot", "client_boot")}) == 4,
            (commit, "expected separate boots"))
    require(parent["build_id"] != target["build_id"], (commit, "identical ksmbd modules"))
    require(target["last_ns"] < parent["first_ns"], (commit, "target must finish first"))

    samples, summary = [], []
    for (name, mode), (before_meta, before_runs) in before_data.items():
        after_meta, after_runs = after_data[name, mode]
        for field in ("options", "actual"):
            require(before_meta[field] == after_meta[field], (commit, name, mode, field))
        pair = []
        for side, runs in (("parent", before_runs), ("target", after_runs)):
            pair.append([r["ns"] / 1e9 for r in runs])
            for r in runs:
                # A direct libsmb2 connection has no per-sample CIFS counters.
                stats = [""] * len(STATS) if name == "write" else [r["delta"][k][0] for k in STATS]
                samples.append([commit, name, mode, side, r["run"], r["n"], r["ns"], *stats])
        if name.startswith("dir-"):
            counts = {r["delta"]["QueryDirectories"][0] for r in before_runs + after_runs}
            require(len(counts) == 1, (commit, name, mode, "directory request counts", counts))
        before, after = map(median, pair)
        summary.append([commit, name, mode, COUNTS[name], before, after,
                        round(before - after, 9), round(100 * (1 - after / before), 4),
                        *(round(f(vals), 9) for vals in pair for f in (min, max, mean, stdev))])
    tsv("samples.tsv", "commit case mode kernel round count ns dirs queries ioctls reads writes flushes",
        samples)
    tsv("summary.tsv", "commit case mode count before_s after_s saved_s saved_pct "
        "before_min before_max before_mean before_sd after_min after_max after_mean after_sd", summary)
    for row in summary:
        print(*row[:8])
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("order", type=int, choices=range(1, len(PAIRS) + 1))
    parser.add_argument("--tag", choices=TAGS, help="verify only this side without writing tables")
    args = parser.parse_args()
    check(args.order, args.tag)
