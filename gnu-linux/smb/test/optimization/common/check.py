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
directory = root / "common/directory"
cifs = root / "cifs-cached-readdir"
ksmbd = root / "ksmbd-literal-suffix"
# Each key is a directory with a view of one original experiment.
views = {
    ksmbd / "history/prototype": (directory, "server"),
    cifs / "history/prototype": (directory, "client"),
}


def select(file, key):
    lines = file.read_bytes().splitlines(keepends=True)
    yield lines[0]
    yield from (line for line in lines[1:] if line.startswith((key + "-").encode()))


def compare(path, expected):
    if path.read_bytes() != expected:
        raise ValueError(f"Different content in {path.relative_to(root)}")


def check(folder, requested=None):
    archived = folder / "results"
    with TemporaryDirectory() as tmp:
        out = Path(tmp) / "results"
        copytree(archived, out)
        tables = sorted(archived.glob("*.csv"))
        # Require the scripts to regenerate every table, including sensitivity.csv.
        for table in tables:
            (out / table.name).unlink()

        def run(script):
            return check_output([sys.executable, "-B", folder / "scripts" / script, out])

        summary = run("summary.py")
        compare(archived / "check.log", summary)
        if folder == ksmbd:
            run("sensitivity.py")
        if sorted(f.name for f in out.glob("*.csv")) != [f.name for f in tables]:
            raise ValueError(f"Unexpected tables in {folder}")
        for table in tables:
            compare(table, (out / table.name).read_bytes())
        if folder == cifs and (archived / "4k").is_dir():
            extra = out / "4k"
            expected = archived / "4k"
            for table in expected.glob("*.csv"):
                (extra / table.name).unlink()
            checked = check_output([sys.executable, "-B", folder / "scripts/summary4k.py", extra])
            compare(expected / "check.log", checked)
            for table in expected.glob("*.csv"):
                compare(table, (extra / table.name).read_bytes())
            print(checked.decode().strip())
        for script, filename in (("tables.py", "tables.md"), ("message.py", "commit.txt"),
                                 ("extra_checks.py", "extra_checks.log")):
            if (folder / "scripts" / script).is_file():
                compare(archived / filename, run(script))
        with (out / "samples.csv").open() as f:
            count = sum(1 for _ in csv.DictReader(f))
        print(f"{folder.relative_to(root)}: {count} samples verified")
        for target, (suite, key) in views.items():
            if suite != folder or (requested and requested != target):
                continue
            for table in tables:
                rows = list(select(out / table.name, key))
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
        check(views[case][0], case)
    elif case == root:
        check_paths()
        for folder in (directory, ksmbd, cifs / "history/mutex", cifs):
            check(folder)
    else:
        raise SystemExit(f"Unexpected location: {case}")
