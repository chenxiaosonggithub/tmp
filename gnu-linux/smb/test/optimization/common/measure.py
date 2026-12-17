#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from time import perf_counter_ns

case, count, runs, tmp, phase = sys.argv[1:]
case, count, runs = map(int, (case, count, runs))
files = {10: "smb-zero", 11: "smb-noholes", 12: "smb-comp", 13: "smb-ads:bench", 14: "smb-ea"}
chain = {5: "flush2", 6: "qread256", 9: "query5"}
file = "/mnt/" + files.get(case, "sba")
cmd = ["query", str(case), file]
if case in chain:
    cmd = ["compound", chain[case]]
elif case in (10, 11, 13):
    cmd = ["vfs", str(case), file]
elif case == 12:
    cmd = ["compress", file]
cmd[0] = tmp + "/" + cmd[0]
os.sched_setaffinity(0, {1})

def snap():
    s = Path("/proc/fs/cifs/Stats").read_text()
    assert "0 session 0 share reconnects" in s
    d = {k: int(v) for k, v in re.findall(r"^(\w+): +(\d+) total", s, re.M)}
    d["TX"] = int(Path("/sys/class/net/ens2/statistics/tx_bytes").read_text())
    bytecounts = re.search(r"Bytes read: *(\d+)\s+Bytes written: *(\d+)", s)
    d["R"], d["W"] = map(int, bytecounts.groups())
    return d

def measure(i, n):
    pre = snap()
    if phase != "smoke":
        start = perf_counter_ns()
    subprocess.run(cmd + [str(n)], check=True)
    ns = None if phase == "smoke" else perf_counter_ns() - start
    delta = {k: v-pre[k] for k, v in snap().items()}
    print("DATA", json.dumps(dict(case=case, run=i, n=n, ns=ns, delta=delta)), flush=True)
    if case in (7,8,10,11):
        assert delta["IOCTLs"] == n * (2 if case == 11 else 1)
    elif case == 5:
        assert delta["Flushes"] == 2*n
    elif case == 12:
        assert delta["Writes"] == n and delta["W"] == n*4194304
        assert delta["TX"] < n*16384 + 65536
    elif case == 13:
        assert delta["Reads"] == n and delta["R"] == n*1024
    else:
        expect = n * (5 if case == 9 else 1)
        assert expect <= delta["QueryInfos"] <= expect + 6
        if case == 6:
            assert delta["Reads"] == n
    if i > 0:
        assert ns > 10_000_000_000, "increase count and repeat the pair"

assert count > 0 and runs >= 0
if phase == "smoke":
    measure(-1, count)
    sys.exit(0)
measure(-1, 12)
measure(0, min(count, 48 if case == 12 else 4096))
if not runs:
    measure(-2, count)
for i in range(1, runs + 1):
    measure(i, count)
