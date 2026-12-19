#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Stage a clean working directory on the shared build volume."""
import argparse
from pathlib import Path
import shutil
import subprocess

from cases import PAIRS
from client import COUNTS, SPECIAL
from memory import EXPECTED

SRC = Path(__file__).resolve().parent


def prepare(root, phase, order, libsmb2=None):
    target, parent, _ = PAIRS[order - 1]
    d = root / phase / f"{order:02d}"
    d.mkdir(parents=True)
    (d / "results").mkdir()
    for suffix in ("*.py", "*.c", "*.diff", "*.sh"):
        for path in SRC.glob(suffix):
            shutil.copy2(path, d / path.name)
    special = any(i == order and (name in SPECIAL or (phase == "memory" and name not in COUNTS))
                  for i, name, *_ in EXPECTED)
    kind = "compound" if special and order != 6 else "cifs"
    if kind == "compound":
        diff = (SRC.parent / "common/compound-client.diff").read_bytes()
        if phase == "memory" and order != 13:
            diff += (SRC / "extra-client.diff").read_bytes()
        (d / "compound-client.diff").write_bytes(diff)
    (d / "case.conf").write_text(f"target={target}\nparent={parent}\nkind={kind}\n")
    if (root / "tree.sha256").is_file():
        shutil.copy2(root / "tree.sha256", d / "results")
    if order == 6:
        dest = d / "libsmb2"
        shutil.copytree(SRC.parent / "compound-write-reply/libsmb2", dest)
        if libsmb2:
            for name in ("libsrc", "deps"):
                shutil.copytree(libsmb2 / name, dest / name, symlinks=True)
        else:
            subprocess.run(["bash", "prepare.sh"], check=True, cwd=dest)
    return d


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("phase", choices=["timing", "memory"])
    p.add_argument("order", type=int, choices=range(1, len(PAIRS) + 1))
    p.add_argument("--libsmb2", type=Path, help="reuse verified dependencies for pair 6")
    args = p.parse_args()
    print(prepare(args.root.resolve(), args.phase, args.order, args.libsmb2))
