#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Archive raw evidence from one verified pair without binaries or credentials."""
import argparse
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

OUTPUT = Path(__file__).resolve().parent / "results"


def pack(d, dest):
    phase, n = d.parent.name, d.name
    if phase not in ("timing", "memory") or not n.isdecimal() or not 1 <= int(n) <= 16:
        raise ValueError("expected .../{timing,memory}/01 through 16")
    results = d / "results"
    tables = ("samples", "summary") if phase == "timing" else ("allocations", "memory")
    if not all((results / f"{t}.tsv").is_file() for t in tables):
        raise ValueError("run the verifier first")
    dest.mkdir(exist_ok=True, parents=True)
    name = dest / f"{n}-{phase}.zip"
    with ZipFile(name, "x", ZIP_DEFLATED, compresslevel=9) as archive:
        for f in (d / "message.txt", d / "case.conf", *sorted(results.iterdir())):
            if f.name not in ("ack", "request") and f.is_file():
                archive.write(f, str(f.relative_to(d)))
    with ZipFile(name) as archive:
        if archive.testzip() is not None:
            raise RuntimeError(name)
    print(name)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("pair", type=Path)
    p.add_argument("--dest", type=Path, default=OUTPUT)
    args = p.parse_args()
    pack(args.pair.resolve(), args.dest)
