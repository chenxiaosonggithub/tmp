#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Recompute the two fixed-size 4096-byte cases from the two full builds."""
import csv
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import sys

if not __debug__:
    raise SystemExit("Run without -O")
d = Path(__file__).resolve().parents[1]
r = Path(sys.argv[1]) if len(sys.argv) > 1 else d / "results/4k"
logs = r / "logs"
expected = sha256(b"".join(b"%08d\n" % i for i in range(32768))).hexdigest()
orders, configs, mounts, clients = set(), set(), set(), set()
samples, workers = [], []


def save(name, fields, rows):
    with (r / (name + ".csv")).open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(fields.split())
        for row in rows:
            assert len(row) == len(fields.split())
            writer.writerow([f"{x:.9f}" if isinstance(x, float) else x for x in row])


def measure(tag, n, jobs, v, queries):
    w = v["workers"]
    assert (v["mode"], v["jobs"], v["seconds"]) == ("dir4", jobs, 11)
    assert len(w) == len({a["pid"] for a in w}) == jobs
    for a in w:
        dt = a["stop_ns"] - a["start_ns"]
        assert a["buf"] == 4096 and dt >= 11_000_000_000
        assert a["scans"] > 0 and a["cpu_us"] > 0
        workers.append([tag, n, jobs, a["pid"], a["buf"], dt / 1e9, a["scans"],
                        a["scans"] * 1e9 / dt, a["cpu_us"] / 1e6])
    elapsed = max(a["stop_ns"] for a in w) - min(a["start_ns"] for a in w)
    overlap = min(a["stop_ns"] for a in w) - max(a["start_ns"] for a in w)
    assert elapsed == v["elapsed_ns"] and overlap == v["overlap_ns"] > 10_000_000_000
    assert sum(a["scans"] for a in w) == v["scans"]
    assert sum(a["cpu_us"] for a in w) == v["cpu_us"]
    assert 0 < v["p50_ns"] <= v["p95_ns"] <= v["p99_ns"] <= elapsed
    rate = v["scans"] * 1e9 / elapsed
    samples.append([tag, n, jobs, 4096, elapsed / 1e9, overlap / 1e9, queries,
                    v["scans"], rate, 1000 / rate, v["cpu_us"] / v["scans"] / 1000,
                    v["p50_ns"] / 1e6, v["p95_ns"] / 1e6, v["p99_ns"] / 1e6])


def check(tag):
    group = "dir4-" + tag
    folder = logs / group
    plan = (r / (group + ".plan")).read_bytes()
    build = (r / (tag + "-build.txt")).read_text().splitlines()
    assert (r / (tag + "-build.rc")).read_text().strip() == "build_rc=0"
    if tag == "base":
        # A message-only rewrite changed the parent ID after these measurements.
        assert build[0] in {"commit " + (d / "results" / name).read_text().strip()
                            for name in ("base.txt", "tested-base.txt")}
    hashes = {s.split()[1]: s.split()[0] for s in build if len(s.split()[0]) == 64}
    assert hashes[group + ".plan"] == sha256(plan).hexdigest()
    server = (logs / ("server-" + tag + ".log")).read_text().splitlines()
    assert "create /tmp/s_test/mf-bench 32768" in server
    assert any(line.startswith("/tmp ") and "tmpfs" in line for line in server)
    conf, = [s for s in server if s.endswith("  /usr/local/etc/ksmbd/ksmbd.conf")]
    fixed = ("x86_64-build/arch/x86/boot/bzImage", "kernel.config", "server-fixed.ko",
             "scan", "interleave", "run.sh", "common.sh", "fixture.py", "verify.py", "change.py")
    configs.add((conf, *(hashes[name] for name in fixed)))

    def module(line, name):
        _, module, version, digest, filename = line.split()
        assert module == name and filename == name + ".ko"
        assert digest == hashes[filename] and f"{name} srcversion {version}" in build
        return version

    module(next(s for s in server if s.endswith("server-fixed.ko")), "server-fixed")
    lines = (folder / "client.log").read_text().splitlines()
    for item in (lines, server):
        assert item[0].endswith("7.4.0-rc6+ 4 CPUs")
    for name in (group + ".plan", "scan", "interleave"):
        assert f"{hashes[name]}  {name}" in lines
    for role in ("client", "server"):
        cleanup = (logs / f"cleanup-{role}-{tag}.log").read_text().splitlines()
        assert "kernel warning matches=0" in cleanup and cleanup[-1] == "done"
        if role == "server":
            assert conf in cleanup and "remove /tmp/s_test/mf-bench 32768" in cleanup

    data = iter(lines[7:])
    def verify():
        status, count, digest, raw = next(data).split()
        assert (status, count, digest) == ("verified", "32768", expected)
        orders.add(raw)

    cache = "valid dirents, dirents: 32768 entries, 5799936 bytes"
    assert len(plan.splitlines()) == 6 and len(list(folder.glob("*.json"))) == 12
    for n, row in enumerate(plan.decode().splitlines(), 1):
        sequence = (1, 4) if n % 2 else (4, 1)
        assert row == f"{n} client-{tag} dir4-{sequence[0]} dir4-{sequence[1]}"
        assert next(data) == "start " + row
        clients.add(module(next(data), "client-" + tag))
        mount = next(data)
        assert all(s in mount for s in ("/test cifs ", "vers=3.1.1", "cache=none", "nosharesock", "nounix"))
        mounts.add(mount)
        assert next(data) == cache
        verify()
        if n == 1:
            assert json.loads(next(data)) == {"readers": 8, "files": 32768, "checks": "ok"}
        for jobs in sequence:
            assert next(data).startswith(f"run {n} client-{tag} dir4-{jobs} ")
            raw = (folder / f"{n}-client-{tag}-dir4-{jobs}.json").read_text().strip()
            assert next(data) == raw
            kind, before, arrow, after = next(data).split()
            assert (kind, arrow) == ("QueryDirectories", "->") and before == after
            queries, fails = map(int, before.split(","))
            assert queries > 0 and fails == 0 and next(data) == cache
            measure(tag, n, jobs, json.loads(raw), queries)
        verify()
        assert next(data) == "empty, create, rename, unlink, reopen ok"
    assert list(data) == ["exit=0"]


check("resume")
check("base")
assert len(clients) == 2 and len(configs) == len(orders) == len(mounts) == 1
save("workers", "version round jobs pid buf elapsed_s scans scans_s cpu_s", workers)
save("samples", "version round jobs buf elapsed_s overlap_s queries scans scans_s s_per_1000 "
     "cpu_ms_scan p50_ms p95_ms p99_ms", samples)
summary = []
for jobs in (1, 4):
    base, opt = [[s for s in samples if s[0] == tag and s[2] == jobs]
                 for tag in ("base", "resume")]
    assert len(base) == len(opt) == 6
    a, b = ([median(col) for col in list(zip(*runs))[8:]] for runs in (base, opt))
    reduction = 100 * (1 - b[1] / a[1])
    summary.append([f"dir4-{jobs}", len(base), a[0], b[0], b[0] - a[0],
                    100 * (b[0] / a[0] - 1), a[1], b[1], reduction,
                    a[2], b[2], a[4], b[4], a[5], b[5]])
    print(f"readers={jobs}, 6 runs per build: {a[0]:.2f} -> {b[0]:.2f} scans/s, "
          f"{a[1]:.3f} -> {b[1]:.3f} s/1000 ({reduction:.2f}% less time), "
          f"P99 {a[5]:.3f} -> {b[5]:.3f} ms")
save("summary", "case runs_per_version base_sps opt_sps delta_sps rate_pct "
     "base_s_per_1000 opt_s_per_1000 reduction_pct base_cpu_ms opt_cpu_ms "
     "base_p95_ms opt_p95_ms base_p99_ms opt_p99_ms", summary)
print(f"{len(samples)} runs, {len(workers)} workers, "
      f"min worker time {min(w[5] for w in workers):.6f} s, "
      f"min overlap {min(s[5] for s in samples):.6f} s")
