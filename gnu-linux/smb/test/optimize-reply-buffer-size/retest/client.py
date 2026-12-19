#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run a fixed amount of SMB work per sample on a dedicated Fedora guest."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess as sp
import time

import early
from cases import CASES

RESULTS = Path("results")
BIN = Path("/tmp/series")
ROUNDS = 5

QUERIES = {"short": 1, "normalized": 2, "security": 4, "bad-fsctl": 8, "bad-info": 15}
SPECIAL = {"flush2", "query5", "write"}
# Fixed counts for both kernels and both mount modes.
COUNTS = {
    "fullsize": 140000, "basic": 140000, "short": 150000, "normalized": 145000,
    "security": 140000, "bad-fsctl": 150000, "bad-info": 155000,
    "dir-small": 26, "dir-large": 450, "acl-small": 92000, "acl-large": 92000,
    "copy": 45000, "stream-plain": 140000, "stream-named": 140000,
    "read": 75000, "seek": 45000, "fiemap": 170000, "ea-plain": 76, "ea-attr": 19,
    "write": 180000, "flush2": 120000, "query5": 160000,
}


# Calibration runs are separate from warm-up and timed samples.
PILOT = {
    "fullsize": 11250, "basic": 11250, "short": 12500, "normalized": 12083,
    "security": 11666, "bad-fsctl": 12500, "bad-info": 12916,
    "dir-small": 1, "dir-large": 30, "acl-small": 5461, "acl-large": 5461,
    "copy": 5000, "stream-plain": 9583, "stream-named": 9583,
    "read": 5416, "seek": 2500, "fiemap": 9166, "ea-plain": 4, "ea-attr": 1,
    "write": 9166, "flush2": 9583, "query5": 13333,
}


def require(ok, info):
    if not ok:
        raise RuntimeError(info)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def guest(tag, module):
    build = (RESULTS / f"{tag}-build.log").read_text()
    notes = digest("/sys/kernel/notes")
    require(notes + "  vmlinux.notes" in build, "wrong kernel")
    mod = "cifs" if module == "compound" else module
    ident = Path(f"/sys/module/{mod}/notes/.note.gnu.build-id").read_bytes()[16:].hex()
    if module == "compound":
        build = (RESULTS / "compound-module.log").read_text()
    require(ident and "Build ID: " + ident in build, f"wrong {module} module: {ident}")
    return dict(boot=Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
                kernel=os.uname().release, notes=notes, module=module, build_id=ident)


@contextmanager
def mounted(ip, mode, case):
    require(mode in ("nounix", "posix"), mode)
    require(not os.path.ismount("/mnt") and
            sp.run(["findmnt", "-rn", "-t", "cifs,smb3"]).returncode == 1, "mount busy")
    share = f"//{ip}/test"
    options = ["vers=3.1.1", "username=root", mode, "nohandlecache", "closetimeo=0",
               "nosharesock"]
    if case == "read":
        options.extend(["mfsymlinks", "actimeo=0"])
    elif case == "write" or case not in COUNTS:
        options.extend(["cache=none", "nolease"])
    elif case in QUERIES or case in ("basic", "fullsize", "flush2", "query5", "ea-plain", "ea-attr"):
        options.append("actimeo=3600")
    sp.run(["mount", "-t", "cifs", share, "/mnt", "-o", ",".join(options)], check=True)
    try:
        source, flags = sp.check_output(
            ["findmnt", "-rn", "-M", "/mnt", "-t", "cifs", "-o", "SOURCE,OPTIONS"],
            text=True).split()
        require(source == share and {mode, "vers=3.1.1", "nohandlecache"} <= set(flags.split(",")),
                (source, flags))
        if case == "read":
            require("mfsymlinks" in flags and "actimeo=0" in flags, flags)
        yield dict(share=source, options=options, actual=flags)
    finally:
        sp.run(["umount", "/mnt"], check=True)


def stats():
    s = Path("/proc/fs/cifs/Stats").read_text()
    require("0 session 0 share reconnects" in s, "reconnect")
    return {k: (int(n), int(f)) for k, n, f in
            re.findall(r"^(\w+): +(\d+) total +(\d+) failed", s, re.M)}


def workload(name, n, probe=False):
    if name in QUERIES:
        cmd = [BIN / "query", str(QUERIES[name]), "/mnt/sba", str(n)]
    elif name in ("basic", "fullsize"):
        cmd = ["bash", "-c", 'exec "$1" "$2" "$3" 9</mnt/sba', "_", BIN / "fixed", name, str(n)]
    elif name in ("flush2", "query5"):
        cmd = [BIN / "compound", name, str(n)]
    elif name == "write" or name not in COUNTS:
        cmd = [BIN / "extra", name, str(n)]
    else:
        return early.probe(name) if probe else early.run(name, n)
    start = time.perf_counter_ns()
    sp.run(cmd, check=True)
    return time.perf_counter_ns() - start


def check_counts(name, n, delta):
    key, count = {
        "bad-fsctl": ("IOCTLs", n), "flush2": ("Flushes", 2*n),
        "read": ("Reads", n), "write": ("Writes", n), "query5": ("QueryInfos", 5*n),
        "seek": ("IOCTLs", 2*n), "fiemap": ("IOCTLs", n), "copy": ("IOCTLs", 2*n),
        "ea-plain": ("QueryInfos", 2000*n), "ea-attr": ("QueryInfos", 8000*n),
        "acl-small": ("QueryInfos", 2*n), "acl-large": ("QueryInfos", 2*n),
    }.get(name, ("QueryInfos", n))
    if name.startswith("dir-"):
        total, fail = delta["QueryDirectories"]
        require(total >= n and total % n == 0 and not fail, delta)
        return
    total, fail = delta[key]
    slack = 6 if key == "QueryInfos" else 0
    require(count <= total <= count + slack, (name, count, delta))
    require(not fail, (name, key, fail))


def sample(name, n):
    before = stats()
    ns = workload(name, n)
    delta = {k: [a - before[k][0], b - before[k][1]] for k, (a, b) in stats().items()}
    print(name, n, ns, {k: v for k, v in delta.items() if any(v)}, flush=True)
    check_counts(name, n, delta)
    return dict(ns=ns, n=n, delta=delta)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("ip")
    p.add_argument("tag", choices=["target", "parent"])
    p.add_argument("phase", choices=["pilot", "test"])
    p.add_argument("pair", type=int, choices=range(1, 17))
    args = p.parse_args()
    os.sched_setaffinity(0, {1})
    for number, name, title in CASES:
        if number != args.pair:
            continue
        require(name != "write", "use direct.py")
        special = name in SPECIAL or name not in COUNTS
        meta = guest(args.tag, "compound" if special else "cifs")
        for mode in ("nounix", "posix"):
            stem = f"{args.tag}-{name}-{mode}"
            path = RESULTS / (stem + ".jsonl")
            if args.phase == "test" and path.exists():
                records = [json.loads(line) for line in path.read_text().splitlines()]
                if len(records) == ROUNDS + 2 and records[0]["boot"] == meta["boot"] and all(
                        r["ns"] > 10**10 and r["n"] == COUNTS[name] for r in records[2:]):
                    print("Already complete", stem)
                    continue
                raise RuntimeError(f"Inspect and set aside incomplete {path} before retrying")
            print("BEGIN", stem, args.phase, flush=True)
            with mounted(args.ip, mode, name) as mount:
                if name in ("seek", "fiemap"):
                    early.setup_ranges()
                if args.phase == "pilot":
                    sample(name, PILOT[name])
                else:
                    with path.open("x") as out:
                        def save(record):
                            print(json.dumps(record), file=out, flush=True)
                        save(dict(start_ns=time.time_ns(), **meta, **mount, name=name, tag=args.tag, mode=mode))
                        n = COUNTS[name]
                        save(dict(run=0, **sample(name, max(1, n // 24))))
                        for i in range(1, ROUNDS + 1):
                            r = sample(name, n)
                            save(dict(run=i, end_ns=time.time_ns(), **r))
                            require(r["ns"] > 10**10, f"increase count and repeat {name}")
            print("PASS", stem, flush=True)


if __name__ == "__main__":
    main()
