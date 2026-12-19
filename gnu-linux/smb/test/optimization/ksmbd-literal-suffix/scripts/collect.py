#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Copy the completed logs once. Ignore empty handshake files."""
from pathlib import Path
import sys
from zipfile import ZipFile, ZIP_DEFLATED
import shutil

src = Path(sys.argv[1]) / "logs"
dest = Path(sys.argv[2]) / "logs"
assert (src / "fixture.log").is_file() and not dest.exists()
dest.mkdir()
with ZipFile(dest / "names.zip", "x", compression=ZIP_DEFLATED) as z:
    for p in sorted(src.rglob("*")):
        rel = p.relative_to(src)
        if not p.is_file() or "sync" in rel.parts:
            continue
        if p.suffix == ".txt":
            z.write(p, str(rel))
        else:
            (dest / rel).parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(p, dest / rel)
            assert (dest / rel).read_bytes() == p.read_bytes()
with ZipFile(dest / "names.zip") as z:
    for n in z.namelist():
        assert z.read(n) == (src / n).read_bytes()
    print(len(z.namelist()), "name lists verified")
