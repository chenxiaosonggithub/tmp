#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Validate a completed comparison and summarize per-run fio and trace data."""
import csv
import json
import re
import sys
from pathlib import Path
from statistics import median

cases = {"seal": "decrypt-in-place", "read": "inline-aux", "write": "dequeue-wake"}
root = Path(sys.argv[1])
series = root / "series"
client = (series / "client.log").read_text()
server = (series / "server.log").read_text()
rounds = int(re.search(r"rounds=(\d+)", client)[1])
assert rounds > 0
repeat = root / "repeat-write"
if repeat.exists():
    # One interrupted measurement in the original run. Replace the entire pair.
    assert rounds == 4 and "client exit=2" in client and "server exit=1" in server
    assert len((series / "4-write-base.cpu").read_text().splitlines()) == 1
    assert "client exit=0" in (repeat / "client.log").read_text()
    assert "server exit=0" in (repeat / "server.log").read_text()
else:
    assert "client exit=0" in client and "server exit=0" in server
assert client.count("verified 8 MiB") == len(cases) * 2
assert len(list(series.glob("*.json"))) == rounds * len(cases) * 2
ticks = int(re.search(r"(?m)^([0-9]+)$", server)[1])  # getconf CLK_TCK
hashes = dict((s.split()[-1].split("/")[-1], s.split()[0])
              for s in (root / "variants.log").read_text().splitlines()
              if s.endswith(".ko") and re.match(r"^[a-f0-9]{64} ", s))
metrics = ("MiB_s", "p99_us", "guest_cpu_s_GiB")
rows, summary = [], []
for case, patch in cases.items():
    data = {"base": [], patch: []}
    for n in range(1, rounds + 1):
        for tag in data:
            key = f"{n}-{case}-{tag}"
            source = repeat if repeat.exists() and case == "write" and n == 4 else series
            c = (source / "client.log").read_text()
            s = (source / "server.log").read_text()
            for log in (c, s):
                assert f"{key} ok\n" in log
            event = s.split(f" {key}\n", 1)[1].splitlines()
            assert event[1] == f"{hashes[tag + '.ko']}  {tag}.ko"
            mount = c.split(f" {key}\n", 1)[1].splitlines()[0]
            assert " cifs " in mount and "vers=3.1.1," in mount and "cache=none," in mount
            assert (",seal," in mount) == (case == "seal")
            fio = json.loads((source / f"{key}.json").read_text())
            job, = fio["jobs"]
            opts = job["job options"]
            assert job["error"] == 0 and job["jobname"] == case
            assert opts["bs"] == ("1m" if case == "seal" else "4k")
            assert opts["rw"] == ("read" if case == "read" else "write")
            assert (opts["numjobs"], opts["direct"], opts["ioengine"]) == ("4", "1", "psync")
            io = job[opts["rw"]]
            assert not io["short_ios"] and not io["drop_ios"] and io["runtime"] >= 10000
            a, b = (list(map(int, line.split()[1:])) for line in
                    (source / f"{key}.cpu").read_text().splitlines())
            busy_s = sum(b[i] - a[i] for i in [0, 1, 2, 5, 6]) / ticks
            values = (io["bw_bytes"] / 2**20,
                      io["clat_ns"]["percentile"]["99.000000"] / 1000,
                      busy_s / (io["io_bytes"] / 2**30))
            data[tag].append(values)
            rows.append([case, n, tag, source.name, io["runtime"], io["io_bytes"], *values])
    for i, name in enumerate(metrics):
        a, b = ([row[i] for row in samples] for samples in data.values())
        x, y = median(a), median(b)
        better = sum(t > s if i == 0 else t < s for s, t in zip(a, b))
        summary.append([case, patch, name, x, y, y-x, 100*(y/x-1), min(a), max(a),
                        min(b), max(b), better, rounds])
        print(f"{case:6} {name:16} {x:.3f} -> {y:.3f}  {100*(y/x-1):+.2f}%  better {better}/{rounds}")

def write_csv(name, fields, contents):
    with (root / name).open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(fields)
        writer.writerows(contents)

write_csv("samples.csv", ["case", "round", "variant", "source", "ms", "bytes", *metrics], rows)
write_csv("summary.csv", ["case", "variant", "metric", "base_median", "new_median",
          "delta", "delta_pct", "base_min", "base_max", "new_min", "new_max",
          "better_pairs", "pairs"], summary)
traces = []
events = ["smb2_read ", "smb2_write ", "smb3_decrypt_req ", "ksmbd_decompress_work_request ",
          "ksmbd_conn_try_dequeue_request ", "__wake_up <-ksmbd_conn_try_dequeue_request",
          "call_site=ksmbd_iov_pin_rsp_read"]
assert len(list(series.glob("*.trace"))) == 6
if (root / "compound").exists():
    comp = root / "compound"
    assert len(list(comp.glob("*.trace"))) == 4
    assert "server exit=0" in (comp / "server.log").read_text()
    assert "client exit=0" in (comp / "client.log").read_text()
    assert (comp / "client.log").read_text().count("verified 100 x CREATE") == 8
for run in ("series", "compound"):
    for trace in sorted((root / run).glob("*.trace")):
        lines = trace.read_text().splitlines()
        assert lines.count("overrun: 0") == lines.count("dropped events: 0") == 4
        size = re.search(r"(\d+)/(\d+)", lines[0])
        assert size[1] == size[2]
        counts = [sum(line.startswith(event) for line in lines) for event in events]
        assert counts[0] > 0 and counts[4] > 0
        traces.append([run, trace.stem, *counts])
        print(run, trace.stem, counts)
write_csv("trace.csv", ["run", "name", "READ", "WRITE", "decrypt", "decompress_work",
          "dequeue", "wake_from_dequeue", "kmalloc_24_or_32_from_pin"], traces)
