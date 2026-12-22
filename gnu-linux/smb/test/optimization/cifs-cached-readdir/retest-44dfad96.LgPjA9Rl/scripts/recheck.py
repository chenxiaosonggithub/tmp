#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Verify and summarize this fixed-order rerun of the cached readdir tests."""
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import median
from plan import plan

if not __debug__:
    raise SystemExit("Run without -O")
r = Path(__file__).resolve().parents[1]
logs = r / "logs"
expected = sha256(b"".join(b"%08d\n" % i for i in range(32768))).hexdigest()
orders, configs, mounts, clients, ls_versions = set(), set(), set(), set(), set()
samples, workers = [], []
commits = {"resume": "44dfad96a7200f8b25d5fe1659b6ae497c5bc2e5",
           "base": "4bb3eea0c8a992a935525491a18438fea11d7d2a"}
cases = {"ls-1":10, "ls-4":10, "lsU-1":6, "lsU-4":10, "lsU-8":6,
         "dir4-1":6, "dir4-4":6, "dir32-1":6, "dir32-4":6, "dir1m-4":6, "mixed-8":6}
buffers = {"ls":0, "lsU":0, "dir4":4096, "dir32":32768, "dir1m":1048576}
cycles, cache_bytes = {}, {}

def save(name, rows):
    with (r / (name + ".csv")).open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k:f"{v:.9f}" if isinstance(v,float) else v for k,v in row.items()})

def verify(line):
    label, count, digest, order = line.split()
    assert (label, count, digest) == ("verified", "32768", expected)
    orders.add(order)

def mount(line):
    assert line.startswith("//192.168.53.107/test cifs ")
    assert {"vers=3.1.1", "cache=none", "nosharesock", "nounix", "bsize=1048576"} <= set(line.split()[2].split(","))
    mounts.add(line)

def measure(tag, group, n, case, stamp, query, v):
    mode, jobs = case.split("-")
    jobs = int(jobs)
    assert (v["mode"], v["jobs"], v["seconds"]) == (mode, jobs, 11)
    w = v["workers"]
    assert len(w) == len({p["pid"] for p in w}) == jobs
    sizes = [4096,8192,12288,16384,24576,32768,49152,65536] if mode=="mixed" else [buffers[mode]]*jobs
    assert [p["buf"] for p in w] == sizes
    key = dict(version=tag, group=group, round=n, case=case, start=stamp)
    slowest = float("inf")
    for p in w:
        elapsed = p["stop_ns"] - p["start_ns"]
        assert elapsed >= 11_000_000_000 and p["cpu_us"] > 0 and p["scans"] > 0
        rate = p["scans"] * 1e9 / elapsed
        slowest = min(slowest, rate)
        workers.append(dict(**key, **p, seconds=elapsed/1e9, scans_s=rate))
    duration = max(p["stop_ns"] for p in w) - min(p["start_ns"] for p in w)
    overlap = min(p["stop_ns"] for p in w) - max(p["start_ns"] for p in w)
    assert duration == v["elapsed_ns"] and overlap == v["overlap_ns"] > 10_000_000_000
    assert sum(p["scans"] for p in w) == v["scans"]
    assert sum(p["cpu_us"] for p in w) == v["cpu_us"]
    assert 0 < v["p50_ns"] <= v["p95_ns"] <= v["p99_ns"] <= duration
    samples.append(dict(**key, jobs=jobs, queries=query, scans=v["scans"],
                        elapsed_s=duration/1e9, overlap_s=overlap/1e9,
                        scans_s=v["scans"]*1e9/duration, slowest_scans_s=slowest,
                        cpu_ms=v["cpu_us"]/v["scans"]/1000,
                        p50_ms=v["p50_ns"]/1e6, p95_ms=v["p95_ns"]/1e6,
                        p99_ms=v["p99_ns"]/1e6))

def check(tag):
    client = "client-" + tag
    build = (r / f"{tag}-build.txt").read_text().splitlines()
    assert build[0] == "commit " + commits[tag]
    assert (r / f"{tag}-build.rc").read_text().strip() == "build_rc=0"
    output = (r / f"{tag}-build.log").read_text()
    for token in ("No change to .config", "bzImage is ready", "fs/smb/client/cifs.ko",
                  "fs/smb/server/ksmbd.ko", "fs/smb/client/readdir.o", "DEPMOD"):
        assert token in output, token
    assert not re.search(r"fail|error:|\*\*\*", output, re.I)
    hashes = {x.split()[1]:x.split()[0] for x in build if len(x.split()[0]) == 64}

    def module(line, name):
        _, label, ver, digest, filename = line.split()
        assert label == name and filename == name + ".ko"
        assert f"{name} srcversion {ver}" in build and digest == hashes[filename]
        if name == client:
            clients.add(ver)

    def cache(line):
        match = re.fullmatch(r"valid dirents, dirents: 32768 entries, (\d+) bytes", line)
        assert match, line
        size = int(match[1])
        assert cache_bytes.setdefault(tag, size) == size

    def guest(lines):
        assert lines[0].endswith("7.4.0-rc6+ 4 CPUs")

    for name in hashes:
        if name.endswith((".sh", ".py")):
            assert sha256((r / "scripts" / name).read_bytes()).hexdigest() == hashes[name]
    server = (logs / f"server-{tag}.log").read_text().splitlines()
    guest(server)
    assert "create /tmp/s_test/mf-bench 32768" in server
    assert any(line.startswith("/tmp ") and "tmpfs" in line for line in server)
    module(next(x for x in server if x.endswith("server-fixed.ko")), "server-fixed")
    conf, = [x for x in server if x.endswith("/ksmbd.conf")]
    fixed = ("kernel.config", "x86_64-build/arch/x86/boot/bzImage", "server-fixed.ko", "scan", "interleave")
    configs.add((conf, *(hashes[x] for x in fixed)))
    func = (logs / f"functional-{tag}.log").read_text().splitlines()
    guest(func)
    module(func[2], client)
    mount(func[3])
    verify(func[4])
    assert json.loads(func[5]) == {"readers":8,"files":32768,"checks":"ok"}
    assert func[6].startswith("resume after directory change and rewind ok")
    assert func[7].startswith("ok 4 readers,") and float(func[7].split()[-1]) >= 11
    cycles[tag] = int(func[7].split()[-3])
    verify(func[8])
    changed = "empty, create, rename, unlink, reopen ok"
    assert func[9:] == [changed, "exit=0"]
    for group in ("ls","direct","confirm","single","dir4"):
        label = group + "-" + tag
        folder = logs / label
        name = label + ".plan"
        schedule = (r / name).read_bytes()
        if group == "dir4":
            rows = [(n, client, *(("dir4-1","dir4-4") if n%2 else ("dir4-4","dir4-1"))) for n in range(1,7)]
        else:
            rows = [row for row in plan(group) if row[1] == client]
        assert schedule == "".join(" ".join(map(str,row))+"\n" for row in rows).encode()
        assert hashes[name] == sha256(schedule).hexdigest()
        lines = (folder / "client.log").read_text().splitlines()
        guest(lines)
        assert lines[2] == "ls (GNU coreutils) 9.4" and lines[4].endswith("  /usr/bin/ls")
        ls_versions.add(lines[4])
        for tool in (name,"scan","interleave"):
            assert f"{hashes[tool]}  {tool}" in lines[:7]
        data = iter(lines[7:])
        assert len(list(folder.glob("*.json"))) == sum(len(row)-2 for row in rows)
        for n, actual, *modes in rows:
            assert actual == client and next(data) == f"start {n} {client} " + " ".join(modes)
            module(next(data), client)
            mount(next(data))
            cache(next(data))
            verify(next(data))
            if n == 1:
                assert json.loads(next(data)) == {"readers":8, "files":32768, "checks":"ok"}
            for case in modes:
                run = next(data)
                assert run.startswith(f"run {n} {client} {case} ")
                raw = (folder / f"{n}-{client}-{case}.json").read_text().strip()
                assert next(data) == raw
                kind, before, arrow, after = next(data).split()
                assert (kind,arrow) == ("QueryDirectories","->") and before == after
                queries, failed = map(int,before.split(","))
                assert queries > 0 and failed == 0
                cache(next(data))
                measure(tag, group, n, case, run.split()[-1], queries, json.loads(raw))
            verify(next(data))
            assert next(data) == changed
        assert list(data) == ["exit=0"]
    trace = (logs / f"trace-{tag}.log").read_text().splitlines()
    module(trace[0],client)
    mount(trace[1])
    assert trace[2] == "blksize=1048576"
    assert trace[3] == trace[-1] and trace[3].endswith("total 0 failed")
    assert trace[4] == "ls" and trace[8] == "lsU" and len(trace) == 13
    assert all("getdents64" in line and "count: 0x100000" in line for line in trace[5:8]+trace[9:12])
    for role in ("client","server"):
        cleanup = (logs / f"cleanup-{role}-{tag}.log").read_text().splitlines()
        assert "kernel warning matches=0" in cleanup and cleanup[-1] == "done"
        if role == "server":
            assert conf in cleanup and "remove /tmp/s_test/mf-bench 32768" in cleanup
    data = [s for s in samples if s["version"] == tag]
    assert len(data) == sum(cases.values())
    print(tag, commits[tag], len(data), "samples,", sum(x["scans"] for x in data), "scans,",
          cache_bytes[tag],"cache bytes,", cycles[tag],"change cycles")
    for case, count in cases.items():
        rates = [s["scans_s"] for s in data if s["case"] == case]
        assert len(rates) == count
        print(f"{case:9}  {count:2} runs  median {median(rates):8.2f} scans/s  range {min(rates):.2f}..{max(rates):.2f}")


if __name__ == "__main__":
    for tag in commits:
        check(tag)
    assert len(clients) == 2 and len(configs) == len(orders) == len(mounts) == len(ls_versions) == 1
    assert cache_bytes["resume"] - cache_bytes["base"] == (32768 // 64) * 8
    print("Matching build settings, server, tools, mount options and directory hashes")
    print("QueryDirectories (unchanged, no failures):", sorted({s["queries"] for s in samples}))
    print(f"{len(samples)} runs, {sum(s['scans'] for s in samples)} scans, {len(workers)} workers, "
          f"shortest worker {min(w['seconds'] for w in workers):.6f} s, "
          f"shortest overlap {min(s['overlap_s'] for s in samples):.6f} s")
    summary = []
    for case, n in cases.items():
        row = dict(case=case, runs_per_version=n)
        for key in ("scans_s","p99_ms","p95_ms","p50_ms","cpu_ms","slowest_scans_s"):
            a, b = ([s[key] for s in samples if s["case"] == case and s["version"] == tag]
                    for tag in ("base","resume"))
            x, y = median(a), median(b)
            row["base_"+key], row["resume_"+key] = x, y
            row["delta_"+key], row["pct_"+key] = y-x, (y/x-1)*100
            if key == "scans_s":
                row.update(base_min=min(a),base_max=max(a),resume_min=min(b),resume_max=max(b))
        summary.append(row)
        print(f"{case:9} {row['base_scans_s']:8.2f} -> {row['resume_scans_s']:8.2f} scans/s "
              f"({row['pct_scans_s']:+.2f}%), P99 {row['base_p99_ms']:.3f} -> "
              f"{row['resume_p99_ms']:.3f} ms ({row['pct_p99_ms']:+.2f}%)")
    save("samples",samples)
    save("workers",workers)
    save("summary",summary)

