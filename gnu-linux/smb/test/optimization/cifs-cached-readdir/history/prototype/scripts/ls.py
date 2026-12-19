#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
import json
import subprocess
import sys
from time import monotonic_ns
from fixture import names

cmd = ["ls", "-U1", "--color=never", "/mnt/cached"]
expected = sorted(names("cached"))

def check():
    data = subprocess.check_output(cmd).decode().splitlines()
    assert sorted(data) == expected
    return data

before = check()
loops = int(sys.argv[1])
start = monotonic_ns()
for _ in range(loops):
    subprocess.run(cmd, stdout=subprocess.DEVNULL, check=True)
elapsed = monotonic_ns() - start
assert check() == before
print(json.dumps(dict(scans=loops, elapsed_ns=elapsed, entries=len(before), checks="ok")))
