#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
import hashlib
import os
import subprocess
from pathlib import Path

d = "/mnt/mf-bench"
names = [f"{i:08d}" for i in range(32768)]
a = subprocess.check_output(["/usr/bin/ls", d])
b = subprocess.check_output(["/usr/bin/ls", "-U", d])
assert a.decode().splitlines() == names
assert b.decode().splitlines() == os.listdir(d)
assert sorted(b.decode().splitlines()) == names
print("verified", len(names), hashlib.sha256(a).hexdigest(), hashlib.sha256(b).hexdigest())
