#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check supporting logs, not needed for deriving the timed data."""
from pathlib import Path
import re
import sys

assert __debug__
d = Path(__file__).resolve().parents[1]
r = Path(sys.argv[1]) if len(sys.argv)>1 else d/"results"
logs = r/"logs"
ml = (r/"modules.log").read_text().splitlines()
def read(name):
    return (logs/(name+".log")).read_text().splitlines()
def module_line(line, tag):
    date, name, ver, digest, file = line.split()
    assert tag == name and file == tag+".ko"
    assert any(s.startswith(digest+"  ") and s.endswith("/"+file) for s in ml)
    return ver
def check_client(lines):
    for tag in ("client-base", "client-resume"):
        line, = [s for s in lines if s.endswith(tag+".ko")]
        ver = module_line(line,tag)
        assert any(ver in s and s.endswith(tag+".ko") for s in read("ls/client"))

server = read("server")
config, = [s for s in server if s.endswith("  /usr/local/etc/ksmbd/ksmbd.conf")]
module, = [s for s in server if s.endswith("  server-fixed.ko")]
if (logs/"recheck.log").exists():
    recheck = read("recheck")
    assert config in recheck
    assert "active" in recheck
    assert module_line(module,"server-fixed") in recheck
    assert any(module.endswith(line) and line.endswith("  server-fixed.ko") for line in recheck)
    assert recheck[-1]=="check /tmp/s_test/mf-bench 32768"
    print("Unchanged ksmbd configuration, module and file list")
if (logs/"functional.log").exists():
    func = read("functional")
    check_client(func)
    assert func[-1]=="exit=0"
    assert func.count("empty, create, rename, unlink, reopen ok")==2
    assert sum('"checks":"ok"' in s for s in func)==2
    verified = [s for s in func if s.startswith("verified ")]
    assert len(verified)==4 and len(set(verified))==1
    assert verified[0] in read("ls/client")
    concurrent = [s for s in func if s.startswith("ok 4 readers")]
    assert len(concurrent)==2
    for s in concurrent:
        assert float(s.split()[-1])>=11 and int(s.split()[-3])>0
        print(s)

trace = read("trace")
check_client(trace)
assert trace.count("blksize=1048576")==2
assert trace.count("ls")==trace.count("lsU")==2
queries = [s for s in trace if s.startswith("QueryDirectories:")]
assert len(queries)==4 and queries[0]==queries[1] and queries[2]==queries[3]
assert all(s.endswith("total 0 failed") for s in queries)
events = [s for s in trace if "sys_getdents64(" in s]
assert len(events)==12
for i,s in enumerate(trace):
    if s in ("ls","lsU"):
        calls = trace[i+1:i+4]
        assert all("sys_getdents64(" in t and "count: 0x100000)" in t for t in calls)
        assert len(set(t.split()[0] for t in calls))==1
print("Each cached ls and ls -U issued 3 getdents64 calls with a 1 MiB buffer")
for name in ("client","server"):
    prefix = "cleanup" if (logs/("cleanup-"+name+".log")).exists() else "after"
    lines = read(prefix+"-"+name)
    assert "kernel warning matches=0" in lines and "7.4.0-rc6+" in lines
    if prefix=="cleanup" and name=="server":
        assert config in lines
        assert "remove /tmp/s_test/mf-bench 32768" in lines
print("No monitored client or server kernel warnings")
