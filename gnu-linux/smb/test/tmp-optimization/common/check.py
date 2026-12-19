#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Recreate archived reports on temporary copies, optionally for a single case."""
import csv
from pathlib import Path
import re
from shutil import copytree
from subprocess import check_output
import sys
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parents[1]
io = root / "common/io"
views = {
    root / "ksmbd-decrypt-in-place": ("seal", "decrypt-in-place"),
    root / "ksmbd-inline-aux": ("read", "inline-aux"),
    root / "ksmbd-dequeue-wake": ("write", "dequeue-wake"),
}


def select(file, key, variant):
    """Take the original CSV lines unchanged, including each matched baseline."""
    lines = file.read_bytes().splitlines(keepends=True)
    yield lines[0]
    for line in lines[1:]:
        a, b = line.decode().split(",")[:2]
        if file.name == "trace.csv":
            keep = (a == "series" and b.startswith(f"1-{key}-")) or (
                a == "compound" and b in ("base", variant))
        else:
            keep = a == key
        if keep:
            yield line


def compare(path, expected):
    if path.read_bytes() != expected:
        raise ValueError(f"Different content in {path.relative_to(root)}")


def check(requested=None):
    archived = io / "results"
    with TemporaryDirectory() as tmp:
        out = Path(tmp) / "results"
        copytree(archived, out)
        tables = sorted(archived.glob("*.csv"))
        for table in tables:
            (out / table.name).unlink()

        check_output([sys.executable, "-B", io / "scripts/summary.py", out])
        if sorted(f.name for f in out.glob("*.csv")) != [f.name for f in tables]:
            raise ValueError(f"Unexpected tables in {io}")
        for table in tables:
            compare(table, (out / table.name).read_bytes())
        with (out / "samples.csv").open() as f:
            count = sum(1 for _ in csv.DictReader(f))
        print(f"{io.relative_to(root)}: {count} samples verified")
        for target, (key, tag) in views.items():
            if requested and requested != target:
                continue
            for table in tables:
                rows = list(select(out / table.name, key, tag))
                if len(rows) < 2:
                    raise ValueError(f"No rows for {target} in {table}")
                compare(target / "results" / table.name, b"".join(rows))
            print(f"  {target.relative_to(root)}: matched {key}")
            if requested:
                print((target / "results/summary.csv").read_text().strip())


def check_paths():
    # All documentation links are relative to the Markdown file.
    for path in root.rglob("*"):
        if path.is_symlink():
            if not path.resolve(strict=True).is_relative_to(root):
                raise ValueError(f"External link: {path}")
        if path.suffix != ".md":
            continue
        for link in re.findall(r"\]\(([^)]+)\)", path.read_text()):
            if "://" in link:
                continue
            (path.parent / link.split("#")[0]).resolve(strict=True)
    print("Documentation and relative links verified")


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 1:
        raise SystemExit("Run with python3 -B and no arguments")
    # The per-prototype scripts/summary.py links point to this checker.
    case = Path(__file__).parent.resolve().parent
    if case in views:
        check(case)
    elif case == root:
        check_paths()
        check()
    else:
        raise SystemExit(f"Unexpected location: {case}")
