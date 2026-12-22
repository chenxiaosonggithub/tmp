#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Functional test only. Run on an idle test mount, outside all timed samples."""
import ctypes
import multiprocessing as mp
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep

READERS = 4
fixed = {f"f{i:05d}" for i in range(512)}
valid = fixed | {"first", "second"}

def check_replaced_cache(d):
    # Leave a cursor in the warm list, then rebuild it through another open.
    cache = Path("/proc/fs/cifs/open_dirs")
    force = os.getenv("CIFS_TEST_DROP_DIR_CACHE") == "1"
    def cached(count):
        return any(d.name in line and f"valid dirents, dirents: {count} entries," in line
                   for line in cache.read_text().splitlines())

    getdents64 = ctypes.CDLL(None, use_errno=True).getdents64
    getdents64.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_size_t]
    getdents64.restype = ctypes.c_ssize_t
    buf = ctypes.create_string_buffer(512)
    old = os.open(d, os.O_RDONLY | os.O_DIRECTORY)
    try:
        if force:
            assert cached(len(fixed))
        n = getdents64(old, buf, len(buf))
        if n < 0:
            raise OSError(ctypes.get_errno(), "getdents64")
        assert n > 0
        offset = os.lseek(old, 0, os.SEEK_CUR)
        (d/"first").touch(exist_ok=False)
        if force:
            # Opt in only on an isolated test guest. This affects all CIFS mounts.
            cache.write_text("0\n")
            assert not cached(len(fixed))
        assert sorted(os.listdir(d)) == sorted(fixed | {"first"})
        if force:
            assert cached(len(fixed) + 1)

        # The mutation can reorder entries. Compare at the same cookie in
        # the new list, not against a snapshot taken before the mutation.
        fresh = os.open(d, os.O_RDONLY | os.O_DIRECTORY)
        try:
            assert os.lseek(fresh, offset, os.SEEK_SET) == offset
            expected = os.listdir(fresh)
        finally:
            os.close(fresh)
        assert 0 < len(expected) < len(fixed)
        assert os.listdir(old) == expected
        (d/"first").unlink()
        os.lseek(old, 0, os.SEEK_SET)
        assert sorted(os.listdir(old)) == sorted(fixed)
    finally:
        os.close(old)
    print("resume after directory change and rewind ok, forced cache replacement:", force)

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
        check_replaced_cache(d)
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
