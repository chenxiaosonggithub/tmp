#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Recheck both sides before aggregating the original measurements."""
import csv
import hashlib
import json
import re
import sys
from pathlib import Path
from statistics import median
from verify import cases, validate
from tempfile import TemporaryDirectory
from zipfile import ZipFile

if not __debug__:
    raise SystemExit("Use Python without -O")
root = Path(__file__).resolve().parents[1]
out = Path(sys.argv[1]) if len(sys.argv) == 2 else root / "results"
logs = out / "logs"
modules = (out / "modules.log").read_text()
hashes = {Path(filename).name: sha for sha, filename in
          re.findall(r"^([a-f0-9]{64})  (\S+)$", modules, re.M)}
for file in (root / "patches").glob("*.patch"):
    assert hashlib.sha256(file.read_bytes()).hexdigest() == hashes[file.name]
assert len({hashes[f"{tag}.ko"] for tag in ("client-resume", "client-base",
                                              "server-suffix", "server-base")}) == 4
versions = {}
samples, pairs, summary = [], [], []

def check_log(path, side, rounds, variant):
    lines = path.read_text().splitlines()
    assert lines[-1] == "exit=0", path
    assert "7.4.0-rc6+ 4 CPUs" in lines[0]
    order = []
    for n in range(1, rounds + 1):
        tags = [variant, "base"] if n % 2 else ["base", variant]
        order.extend(f"{n} {side}-{tag}" for tag in tags)
    assert [x for x in lines if re.match(r"^\d+ (server|client)-", x)] == order
    return lines

def check_module(line):
    _, tag, version, digest, module = line.split()
    assert tag + ".ko" == module and hashes[module] == digest
    assert versions.setdefault(tag, version) == version

def sequence(label, rounds, seconds, cases_to_time, *, size=0, check_names=False):
    folder = logs / label
    side = label.split("-")[0]
    variant = "suffix" if side == "server" else "resume"
    if label == "server-aa":
        variant = "repeat"
    cl = check_log(folder / "client.log", side, rounds, variant)
    if side == "server":
        ml = check_log(folder / "server.log", side, rounds, variant)
    else:
        ml = cl
        qlines = [line for line in cl if line.startswith("QueryDirectories ")]
        assert len(qlines) == 2 * rounds
        for line in qlines:
            _, before, arrow, after = line.split()
            assert before == after and arrow == "->" and re.fullmatch(r"[1-9]\d*,0", before)
        assert sum("valid dirents, dirents: 32768 entries" in line for line in cl) == 2 * rounds
        if size == "ls":
            assert cl.count("empty, create, rename, unlink, reopen ok") == 2 * rounds
    loaded = [line for line in ml if line.endswith(".ko")]
    assert len(loaded) == 2 * rounds
    for line in loaded:
        check_module(line)
        requested = ml[ml.index(line)-1].split()[1]
        if label == "server-aa":
            requested = "server-base"
        assert line.split()[1] == requested
    assert len(list(folder.glob("*.json"))) == 2 * rounds * len(cases_to_time)
    if check_names:
        for n in range(1, rounds + 1):
            with ZipFile(logs / "names.zip") as z, TemporaryDirectory() as temp:
                for i, _ in enumerate(cases()):
                    a, b = (z.read(f"{label}/{n}-{side}-{tag}-{i}.txt")
                            for tag in ("base", variant))
                    assert a == b, (label, n, i)
                    Path(temp, f"ref-{i}.txt").write_bytes(a)
                validate(Path(temp, "ref"))
    for case, count in cases_to_time.items():
        rates = [[], []]
        deltas = []
        pages = set()
        for n in range(1, rounds + 1):
            for idx, tag in enumerate(("base", variant)):
                suffix = "-" + case if side == "server" else ""
                path = folder / f"{n}-{side}-{tag}{suffix}.json"
                assert path.read_text().strip() in cl
                r = json.loads(path.read_text())
                assert r["entries"] == count and r["checks"] == "ok"
                assert r["elapsed_ns"] > 0 and r["scans"] > 0
                if size == "ls":
                    assert r["scans"] == seconds
                else:
                    assert r["elapsed_ns"] >= 1e9 * seconds
                    if size:
                        assert r["bufsize"] == size
                    else:
                        assert r["pages"] > 0
                        pages.add(r["pages"])
                rate = r["scans"] * 1e9 / r["elapsed_ns"]
                rates[idx].append(rate)
                samples.append([label, case, n, 1 if n % 2 == idx else 2, tag, count,
                                r.get("pages", ""), r["scans"], r["elapsed_ns"], rate, 1000/rate])
            a, b = (v[-1] for v in rates)
            delta = 100 * (b/a - 1)
            deltas.append(delta)
            pairs.append([label, case, n, a, b, b-a, delta, 100*(1-a/b)])
        assert len(pages) <= 1
        a, b = map(median, rates)
        table = [label, case, rounds, a, b, b-a, 100*(b/a-1), 1000/a, 1000/b,
                 100*(1-a/b), min(deltas), max(deltas), sum(x > 5 for x in deltas)]
        summary.append(table)
        print(" ".join(f"{x:.3f}" if isinstance(x, float) else str(x) for x in table))

def save(name, columns, data):
    with (out / (name + ".csv")).open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(columns.split())
        for row in data:
            w.writerow([f"{x:.8f}" if isinstance(x, float) else x for x in row])

for backend in ("client-backend.log", "ls-backend.log"):
    line = (logs / backend).read_text().strip().splitlines()[-1]
    assert line.split()[1] == "server-base"
    check_module(line)
sequence("server-pilot", 1, 2, {"pdf": 200}, check_names=True)
sequence("server-confirm", 6, 6, {"pdf": 200})
sequence("server-control", 4, 2, {"short": 256, "wildcard": 200, "all": 20002, "frequent": 5000})
fslog = (logs / "server-ext4-fs.log").read_text()
assert "/tmp/s_test/docs" in fslog and " ext4 " in fslog and fslog.endswith("exit=0\n")
sequence("server-ext4", 4, 4, {"pdf": 200}, check_names=True)
sequence("server-full", 6, 6, {"all": 20002})
sequence("server-aa", 6, 6, {"all": 20002})
sequence("client-pilot", 1, 1, {"getdents": 32768}, size=32768)
sequence("client-confirm", 6, 5, {"getdents": 32768}, size=32768)
sequence("client-control", 2, 1, {"getdents": 32768}, size=4096)
sequence("client-ls", 4, 200, {"ls": 32768}, size="ls")
assert len(set(versions.values())) == 4
save("samples", "label case pair order tag entries data_pages scans elapsed_ns scans_s ms_scan", samples)
save("pairs", "label case pair base_s opt_s delta_s throughput_pct time_saved_pct", pairs)
save("summary", "label case pairs base_s opt_s delta_s throughput_pct base_ms opt_ms time_saved_pct "
     "pair_min_pct pair_max_pct pairs_above_5pct", summary)
print("verified", len(samples), "samples,", len(pairs), "pairs")
