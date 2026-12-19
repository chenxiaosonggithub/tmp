#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run and recheck the libsmb2 CREATE + WRITE + CLOSE benchmark."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import tempfile
import time

from client import COUNTS, RESULTS, ROUNDS, digest, require

MODES = ("nounix", "posix")
N = COUNTS["write"]
PER_MODE = 1 + (ROUNDS + 1) * N  # setup, one full warm-up, timed samples
FILE = "cw-libsmb2-a385001c1ee8.dat"


def check_log(path, mode, total):
    lines = path.read_text().splitlines()
    posix = "verified" if mode == "posix" else "absent"
    require(lines[:3] == [f"mode={mode}", f"posix_negotiate={posix}",
                          f"dialect=0x311 path={FILE} bytes=1024"], path)
    require(lines[-1] == f"verified {total} CREATE+WRITE(1024)+CLOSE "
            f"including setup posix_create={posix}", path)
    return lines


def samples(tag, mode):
    path = RESULTS / f"{tag}-bench-{mode}.log"
    lines = check_log(path, mode, PER_MODE)
    require(len(lines) == ROUNDS + 5, path)
    records = []
    for i, line in enumerate(lines[3:-1]):
        kind, run, n, ns = line.split()
        require(kind == ("sample" if i else "warmup") and int(run) == i
                and int(n) == N and int(ns) > 10**10, line)
        records.append(dict(run=i, n=N, ns=int(ns)))
    return records


def verify_server(tag):
    """Check real ksmbd counters. This client bypasses the CIFS mount."""
    def snapshot(phase):
        text = (RESULTS / f"{tag}-write-{phase}.log").read_text()
        data = {k: int(v) for k, v in re.findall(r"^(\w+):\s+(\d+)$", text, re.M)}
        require(data["clients"] == data["open_files"] == 0, (tag, phase))
        return data

    pre, post = snapshot("pre"), snapshot("post")
    expected = 2 * PER_MODE
    for name, n in (("SMB2_CREATE", expected), ("SMB2_WRITE", expected),
                    ("SMB2_CLOSE", expected), ("written_bytes", 1024 * expected),
                    ("SMB2_NEGOTIATE", 2)):
        require(post[name] - pre[name] == n, (tag, name, pre[name], post[name], n))
    return post["error"] - pre["error"]


def timing(tag, mode, host):
    path = RESULTS / f"{tag}-write-{mode}.jsonl"
    meta, *runs = [json.loads(line) for line in path.read_text().splitlines()]
    require((meta["tag"], meta["mode"], meta["name"]) == (tag, mode, "write"), path)
    require(meta["kernel"] == host["kernel"] and meta["notes"] == host["notes"], path)
    require(meta["module"] == "libsmb2" and meta["actual"] == f"3.1.1,{mode}", path)
    build = (RESULTS / f"{tag}-libsmb2-build.log").read_text()
    require(meta["build_id"] + "  client" in build.splitlines(), path)
    require(runs == samples(tag, mode), path)
    return meta, runs[1:]


def trace(work, ip, tag, mode):
    # The C client waits after its initial compound and after 10 further
    # requests. Exclude setup and disconnect from the allocation trace.
    from trace_vm import record

    path = RESULTS / f"{tag}-libsmb2-trace-{mode}.log"
    with path.open("x") as log, sp.Popen(
            ["./client", ip, mode, "trace"], cwd=work, text=True,
            stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.STDOUT) as proc:
        def until(prefix):
            for line in proc.stdout:
                print(line, file=log, end="", flush=True)
                if line.startswith(prefix):
                    return
            raise RuntimeError(f"missing {prefix} in {path}")

        until("READY:")
        with record(f"{tag}-write-{mode}"):
            proc.stdin.write("\n")
            proc.stdin.flush()
            until("DONE:")
        proc.stdin.write("\n")
        proc.stdin.flush()
        log.write(proc.stdout.read())
        require(proc.wait() == 0, path)
    check_log(path, mode, 11)
    print("PASS", tag, "trace write", mode)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("ip")
    p.add_argument("tag", choices=("target", "parent"))
    p.add_argument("phase", nargs="?", default="bench", choices=("bench", "trace", "connect"))
    args = p.parse_args()
    tag = args.tag
    notes = digest("/sys/kernel/notes")
    require(notes + "  vmlinux.notes" in (RESULTS / f"{tag}-build.log").read_text(),
            "wrong kernel")
    require(os.environ.get("PASSWD"), "export PASSWD first")
    env = dict(os.environ, LC_ALL="C")
    del env["PASSWD"]
    require(sp.run(["findmnt", "-rn", "-t", "cifs,smb3"], env=env).returncode == 1,
            "unexpected CIFS mount")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "libsmb2"
        shutil.copytree("libsmb2", work, symlinks=True)
        suffix = "" if args.phase == "bench" else "-" + args.phase
        with (RESULTS / f"{tag}-libsmb2{suffix}-build.log").open("x") as log:
            sp.run(["bash", "build.sh"], cwd=work, env=env, check=True,
                   stdout=log, stderr=sp.STDOUT)
        binary = digest(work / "client")
        os.sched_setaffinity(0, {1})
        if args.phase == "connect":
            sp.run(["bash", "client.sh", args.ip, tag, "connect"], cwd=work,
                   env=dict(env, PASSWD=os.environ["PASSWD"]), check=True)
            for mode in MODES:
                path = work / f"{tag}-connect-{mode}.log"
                with (RESULTS / path.name).open("xb") as out:
                    out.write(path.read_bytes())
            return
        if args.phase == "trace":
            for mode in MODES:
                trace(work, args.ip, tag, mode)
            return
        start = time.time_ns()
        try:
            sp.run(["bash", "client.sh", args.ip, tag, "bench"], cwd=work,
                   env=dict(env, PASSWD=os.environ["PASSWD"], SMB_ROUNDS=str(ROUNDS)), check=True)
            end = time.time_ns()
        finally:
            for raw in work.glob(f"{tag}-bench-*.log"):
                with (RESULTS / raw.name).open("xb") as out:
                    out.write(raw.read_bytes())
        for mode in MODES:
            meta = dict(bench_start_ns=start, bench_end_ns=end,
                        boot=Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
                        kernel=os.uname().release, notes=notes, module="libsmb2",
                        build_id=binary, share=f"//{args.ip}/test", name="write",
                        tag=tag, mode=mode, options=["libsmb2", "3.1.1", mode],
                        actual=f"3.1.1,{mode}")
            records = samples(tag, mode)
            with (RESULTS / f"{tag}-write-{mode}.jsonl").open("x") as out:
                for row in [meta, *records]:
                    print(json.dumps(row), file=out)
            print("PASS", tag, "write", mode)


if __name__ == "__main__":
    main()
