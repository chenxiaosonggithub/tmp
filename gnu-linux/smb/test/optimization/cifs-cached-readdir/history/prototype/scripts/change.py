#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
from pathlib import Path
import tempfile
import os

with tempfile.TemporaryDirectory(dir="/mnt") as tmp:
    d = Path(tmp)
    def check(expected):
        for _ in range(3):
            assert sorted(os.listdir(d)) == sorted(expected)
    check([])
    f = d / "first"
    f.touch(exist_ok=False)
    check(["first"])
    f.rename(d / "second")
    check(["second"])
    (d / "second").unlink()
    check([])
    print("empty, create, rename, unlink, reopen ok")
