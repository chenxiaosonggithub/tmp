#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Functional test only. Run on an idle test mount, outside all timed samples."""
import multiprocessing as mp
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep

READERS = 4
fixed = {f"f{i:05d}" for i in range(512)}
valid = fixed | {"first", "second"}

def reader(d, ready, done, counts, index):
    assert set(os.listdir(d)) == fixed
    ready.wait(10)
    n = 0
    while not done.is_set():
        # A directory changed during readdir need not be an atomic snapshot.
        # Check for errors and unknown names, then do exact checks at rest.
        current = os.listdir(d)
        assert current and set(current) <= valid
        n += 1
        sleep(.002)
    assert n
    counts[index] = n
    for _ in range(3):
        names = os.listdir(d)
        assert len(names) == len(fixed) and set(names) == fixed

def main():
    assert __debug__ and os.path.ismount("/mnt")
    ctx = mp.get_context("fork")
    with TemporaryDirectory(prefix="cifs-scan-", dir="/mnt") as tmp:
        d = Path(tmp)
        for name in sorted(fixed):
            (d/name).touch(exist_ok=False)
        assert set(os.listdir(d)) == fixed
        ready = ctx.Barrier(READERS+1)
        done = ctx.Event()
        counts = ctx.Array("Q", READERS, lock=False)
        children = [ctx.Process(target=reader, args=(d,ready,done,counts,i)) for i in range(READERS)]
        for c in children:
            c.start()
        cycles = 0
        try:
            ready.wait(10)
            start = monotonic()
            while monotonic()-start < 11:
                (d/"first").touch(exist_ok=False)
                (d/"first").rename(d/"second")
                (d/"second").unlink()
                cycles += 1
                sleep(.05)
            elapsed = monotonic()-start
        finally:
            done.set()
            for c in children:
                c.join(15)
                if c.is_alive():
                    c.terminate()
                    c.join()
        assert all(c.exitcode == 0 for c in children)
        assert set(os.listdir(d)) == fixed and cycles
        print("ok",READERS,"readers, scan counts",list(counts),"cycles",cycles,"seconds",round(elapsed,3))

if __name__ == "__main__":
    main()
