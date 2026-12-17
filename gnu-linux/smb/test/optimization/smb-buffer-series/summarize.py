#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check the recorded builds, traffic and measurement pairs before reporting."""
import csv
import hashlib
import json
import re
import sys
from pathlib import Path
from statistics import median

root = Path(__file__).resolve().parent
folder = Path(sys.argv[1]) if len(sys.argv) > 1 else root / "results"
modes = ("nounix", "posix")
labels = ["", "FS_ATTRIBUTE", "规范化名称", "FILE_ALL", "安全描述符", "双 FLUSH",
          "末项 READ", "快照枚举", "不支持的 FSCTL", "五项复合请求",
          "4 KiB 清零", "取消稀疏标志", "4 MiB 压缩写", "命名流 READ", "读扩展属性", "不支持的查询类"]
samples, summary = [], []
def one(regexp, text):
    values = re.findall(regexp, text, re.M)
    assert len(values) == 1, (regexp, values)
    return values[0]

def sample(tag, t):
    b = (folder / f"{tag}-build.log").read_text()
    s = (folder / f"{tag}-server.log").read_text()
    c = (folder / f"{tag}-{t}.log").read_text()
    assert c.endswith(f"PASS {tag} {t}\n")
    assert "build_rc=0" in b and "bzImage is ready" in b and "DEPMOD" in b
    assert "warning:" not in b and "error:" not in b
    assert re.findall("^MODE (\\w+)$", c, re.M) == list(modes)
    sha = one(r"^(\w+)  vmlinux.notes$", b)
    for log in (c, s):
        assert sha == one(r"^(\w+)  /sys/kernel/notes$", log)
    ks = one(r"^ksmbd.ko +Build ID: (\w+)", b)
    assert ks == one(r"^ksmbd (\w+)$", s)
    ci, kind = one(r"^cifs (\w+) (\w+)$", c)
    assert kind == ("compound" if t in (5,6,9) else "stream" if t == 13 else "cifs")
    if kind == "cifs":
        assert ci == one(r"^cifs.ko +Build ID: (\w+)", b)
    else:
        assert ci == one(r"Build ID: (\w+)", (folder / f"{kind}-module.log").read_text())
    match = [sha, one(r"^(\w+)  x86_64-build/.config$", b),
             one(r"^(\w+)  .*bzImage$", b), one(r"^(\w+)  .*ksmbd.conf$", s),
             re.findall(r"^s(?:ba|mb-\S+) .+$", s, re.M),
             re.findall("^//.+$", c, re.M), re.findall(r"^(\w{64})  ", c, re.M)]
    assert len(match[4]) == 7 and len(match[5]) == 2
    for digest, name in re.findall(r"^(\w{64})  ([a-z]+\.(?:c|py|sh))$", c, re.M):
        assert hashlib.sha256((root/name).read_bytes()).hexdigest() == digest, name
    for line, mode in zip(match[5], modes):
        assert "," + mode + "," in line and "vers=3.1.1" in line
    for log in (c,s):
        assert log.startswith("7.4.0-rc6+\n")
    if t == 12:
        assert c.count("Compression: enabled") == 2
    by_mode = {}
    for segment in c.split("MODE ")[1:]:
        mode = segment.splitlines()[0]
        data = [json.loads(line[5:]) for line in segment.splitlines() if line.startswith("DATA ")]
        assert [row["run"] for row in data] == [-1, 0, 1, 2, 3]
        assert all(row["case"] == t for row in data)
        match.append([row["n"] for row in data])
        by_mode[mode] = []
        for row in data[2:]:
            n, ns = row["n"], row["ns"]
            assert ns > 10**10 and n == data[2]["n"]
            d = row["delta"]
            if t in (7,8,10,11):
                assert d["IOCTLs"] == (2 if t == 11 else 1)*n
            elif t == 5:
                assert d["Flushes"] == 2*n
            elif t == 12:
                assert d["Writes"] == n and d["W"] == n*4194304 and d["TX"] < n*16384+65536
            elif t == 13:
                assert d["Reads"] == n and d["R"] == n*1024
            else:
                cnt = n * (5 if t == 9 else 1)
                assert cnt <= d["QueryInfos"] <= cnt + 6
                if t == 6:
                    assert d["Reads"] == n
            samples.append([t, tag, b[:12], mode, row["run"], n, ns, ns/1e9])
            by_mode[mode].append(ns/1e9)
    assert match[-1] == match[-2]
    return dict(commit=b.splitlines()[0], parent=b.splitlines()[1], match=match,
                ids=(ci,ks), boots=(c.splitlines()[1], s.splitlines()[1]), values=by_mode, n=n)

def compare(t):
    new, old = sample(t,t), sample(t-1,t)
    assert new["parent"] == old["commit"]
    assert all(a != b for a, b in zip(new["boots"], old["boots"]))
    assert new["match"] == old["match"], [(a,b) for a,b in zip(new["match"],old["match"]) if a!=b]
    assert [a != b for a,b in zip(new["ids"],old["ids"])] == [t==12, t!=12]
    for mode in modes:
        a,b = old["values"][mode],new["values"][mode]
        p,q = median(a),median(b)
        spread = "分离" if max(b)<min(a) or max(a)<min(b) else "重叠"
        row = [t, labels[t], new["commit"][:12],old["commit"][:12],mode,new["n"],
               f"{p:.6f}", f"{q:.6f}", f"{p-q:.6f}", f"{100*(p-q)/p:.3f}", spread]
        summary.append(row)
        print(*row)

def write(name, headers, rows):
    with (folder/name).open("w") as out:
        w = csv.writer(out, delimiter="\t", lineterminator="\n")
        w.writerow(headers.split())
        w.writerows(rows)

if __name__ == "__main__":
    for t in (map(int,sys.argv[2:]) if len(sys.argv)>2 else range(1,16)):
        compare(t)
    print(len(samples), "samples", min(r[-1] for r in samples), max(r[-1] for r in samples))
    if len(summary) == 30:
        write("summary.tsv","case workload target parent mount iterations parent_s target_s saved_s saved_pct ranges",summary)
        write("samples.tsv","case version commit mount run iterations ns seconds",samples)
