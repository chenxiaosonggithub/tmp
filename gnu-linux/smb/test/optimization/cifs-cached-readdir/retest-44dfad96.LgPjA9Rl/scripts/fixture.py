#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
import sys
from pathlib import Path

base = Path("/tmp/s_test")
path = base / "mf-bench"
assert base.is_dir() and not base.is_symlink() and not path.is_symlink()
names = [f"{n:08d}" for n in range(32768)]
if sys.argv[1] == "create":
    path.mkdir()
    for name in names:
        (path / name).touch(exist_ok=False)
assert sorted(p.name for p in path.iterdir()) == names
if sys.argv[1] == "remove":
    for name in names:
        (path / name).unlink()
    path.rmdir()
print(sys.argv[1], path, len(names))
