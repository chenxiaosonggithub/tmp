#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Record the ext4 test tree and verify the running ksmbd module."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess as sp

import early
from client import guest, digest, require, RESULTS

ROOT = Path("/tmp/s_test")
UUID = "a2eafaca-8d09-4c86-8bce-7b13a088c48c"
FILES = ["sba", "smb-compound-bench", "smb-series-extra"]
WRITE = ROOT / "cw-libsmb2-a385001c1ee8.dat"
TREE = ROOT / "smb-series"
MANIFEST = RESULTS / "tree.sha256"


def create():
    for path in [TREE, WRITE, *(ROOT / n for n in FILES)]:
        require(not os.path.lexists(path), path)
    for name in FILES:
        path = ROOT / name
        with path.open("xb") as f:
            f.write(b"A" * 4096)
        path.chmod(0o660)
    os.setxattr(ROOT / "smb-series-extra", "user.bench", b"abc")
    with WRITE.open("xb") as fp:
        fp.write(b"W" * 1024)
    WRITE.chmod(0o670)
    early.prepare(ROOT)


def verify(op):
    paths = [ROOT / n for n in FILES] + [WRITE, TREE] + sorted(TREE.rglob("*"))
    h = hashlib.sha256()
    for path in paths:
        require(not path.is_symlink() and (path.is_file() or path.is_dir()), path)
        attrs = {k: os.getxattr(path, k).hex() for k in sorted(os.listxattr(path))
                 if k.startswith(("user.bench", "user.DosStream.", "system.posix_acl_"))}
        info = [str(path.relative_to(ROOT)), path.stat().st_ino, path.stat().st_mode,
                digest(path) if path.is_file() else None, attrs]
        h.update((json.dumps(info) + "\n").encode())
    stamp = f"{h.hexdigest()} {len(paths)}\n"
    if op == "create":
        with MANIFEST.open("x") as out:
            out.write(stamp)
    require(MANIFEST.read_text() == stamp, ("tree changed", stamp))
    print("tree verified", stamp.strip())
    if op == "cleanup":
        for p in reversed(paths):
            if p.is_file():
                p.unlink()
            else:
                p.rmdir()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("tag", choices=["target", "parent"])
    parser.add_argument("op", choices=["create", "reuse", "record", "stop", "cleanup"])
    args = parser.parse_args()
    uuid = sp.check_output(["findmnt", "-rn", "-M", ROOT, "-t", "ext4", "-o", "UUID"],
                           text=True).strip()
    require(uuid == UUID, uuid)
    if args.op == "record":
        info = guest(args.tag, "ksmbd")
        info.update(uuid=uuid, config=digest("/usr/local/etc/ksmbd/ksmbd.conf"),
                    tree=MANIFEST.read_text().strip())
        with (RESULTS / f"{args.tag}-server.json").open("x") as out:
            print(json.dumps(info), file=out)
        print(info)
        return
    if args.op in ("cleanup", "stop"):
        counters = Path("/proc/fs/ksmbd/server").read_text()
        print(counters)
        require(["clients:", "0"] in [s.split() for s in counters.splitlines()], "clients active")
        sp.run(["systemctl", "stop", "ksmbd"], check=True)
    if args.op == "create":
        create()
    verify(args.op)
    if args.op in ("cleanup", "stop"):
        sp.run(["umount", ROOT], check=True)


if __name__ == "__main__":
    main()
