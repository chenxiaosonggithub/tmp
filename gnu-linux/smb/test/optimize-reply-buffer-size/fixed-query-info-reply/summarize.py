#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run from results/. Validate the original logs before reporting savings."""
import json
import re
import struct
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from statistics import mean, median

COMMITS = {"target": "c8bb12197583bca106dc9120d35d876f8316cc47",
           "parent": "e27284baeb3064d9aecb31abf2a20a4dfef5d469"}
MODES = ("nounix", "posix")
QUERIES = ("fullsize", "basic")
N = 120000
RUNS = [(m, q, i) for m in MODES for q in QUERIES for i in range(6)]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def nt_time(value):
    date, zone = value.rsplit(" ", 1)
    date, fraction = date.split(".")
    t = datetime.strptime(date + " " + zone, "%Y-%m-%d %H:%M:%S %z")
    return (int(t.timestamp()) + 11644473600) * 10000000 + int(fraction[:7])


def expected_replies(server):
    fs = re.search(r"^fullsize (.+)$", server, re.M).group(1)
    times = re.findall(r"[amc]time (\d+-\d+-\d+ [\d:.]+ [+-]\d+)", server)
    atime, mtime, ctime = map(nt_time, times)
    # The empty test file was created once and never modified.
    return {"fullsize": struct.pack("<QQQII", *map(int, fs.split())),
            "basic": struct.pack("<QQQQII", ctime, atime, mtime, ctime, 0x20, 0)}


def check_build(version, server, client):
    build = Path(version + "-build.log").read_text()
    require(build.splitlines()[0] == COMMITS[version] and "build_rc=0" in build
            and "bzImage is ready" in build and "DEPMOD " in build
            and not re.search(r"fail!|error:|\*\*\*", build, re.I), version + " build")
    notes = re.search(r"(\w{64})  vmlinux.notes", build)[1]
    for log in (server, client):
        require(notes + "  /sys/kernel/notes" in log and "kvm-clock" in log, version + " kernel")
    for module, log, count in (("cifs", client, 2), ("ksmbd", server, 1)):
        mod_id = re.search(rf"/{module}\.ko\n +Build ID: (\w+)", build)[1]
        digest = re.search(rf"(\w{{64}})  .*/{module}\.ko", build)[1]
        require(log.count(f"{module} ID {mod_id}\n") == count and digest in log, module)
        print(version, module, mod_id)
    hashes = re.findall(r"^([0-9a-f]{64})  .*/(?:\.config|bzImage|cifs\.ko)$", build, re.M)
    require(len(hashes) == 3, version + " build hashes")
    return notes, hashes


def counters(text):
    return {k: int(v) for k, v in re.findall(r"^(\w+):\s+(\d+)$", text, re.M)}


def check_server(version):
    # Subtract each phase's measured workload. The remaining commands and
    # statuses must match the short mount/open/query/close control.
    fixed = {}
    for suffix, requests in (("-ctrl", 4), ("", len(RUNS) * N)):
        key = version + suffix
        before, after = [counters(Path(key + ext).read_text()) for ext in (".before", ".after")]
        for state in before, after:
            require(state["clients"] == state["open_files"] == 0, key + " busy")
        delta = {cmd: after[cmd] - before[cmd] for cmd in before}
        commands = ("SMB2_QUERY_INFO", "SMB2_CREATE", "SMB2_CLOSE")
        for cmd in commands:
            require(delta[cmd] >= requests, key + " " + cmd)
            delta[cmd] -= requests
        delta["requests"] -= 3 * requests
        delta["success"] -= 3 * requests
        if suffix:
            fixed = delta
        require(delta == fixed, key + " extra commands or changed status counts")
        status = [after[k] - before[k] for k in ("warning", "error", "other")]
        print(key, "server QUERY_INFO/CREATE/CLOSE", *[requests + delta[c] for c in commands],
              "warning/error/other", *status)
    return fixed


def check_trace(version, mode):
    trace = Path(f"{version}-{mode}-trace.log").read_text()
    before, after = map(counters, trace.split("TRACING."))
    for cmd in ("SMB2_QUERY_INFO", "SMB2_CREATE", "SMB2_CLOSE"):
        require(after[cmd] - before[cmd] == 20, mode + " trace " + cmd)
    for key in ("error", "other", "warning"):
        require(before[key] == after[key], mode + " trace " + key)
    size = 1468 if version == "target" else 4194756
    events = iter(re.findall(r"^(\S+) (smb2_\w+|bytes_req=\d+|get_file_basic_info)$", trace, re.M))
    for i in range(20):
        worker, first = next(events)
        require(first == "smb2_allocate_rsp_buf", first)
        expected = [f"bytes_req={size}", "smb2_open", "smb2_query_info"]
        if i >= 10:
            expected.append("get_file_basic_info")
        for event in expected + ["smb2_close"]:
            require(next(events) == (worker, event), f"{version} {mode} {i} {event}")
    require(next(events, None) is None, mode + " extra events")
    print(version, mode, "10 fullsize + 10 basic compounds,", size, "bytes requested each")


def check_client(version, server, client):
    replies = expected_replies(server)
    mounts = re.findall(r"^//.*$", client, re.M)
    require(len(mounts) == 2 and all(f",{m}," in line and ",vers=3.1.1," in line
                                     for m, line in zip(MODES, mounts)), version + " mounts")
    for phase, count in (("bench", N), ("control", 1), ("trace", 10)):
        suffix = "trace-client" if phase == "trace" else phase
        log = client if phase == "bench" else Path(f"{version}-{suffix}.log").read_text()
        require(re.findall(r"^//.*$", log, re.M) == mounts and
                log.endswith("complete " + phase + "\n"), phase + " mounts")
        seen = re.findall(r"^reply (.+)$", log, re.M)
        expected = [f"{q} {count} {len(data)} {data.hex()}" for q, data in replies.items()
                    for _ in range(6 if phase == "bench" else 1)] * 2
        require(seen == expected, phase + " response data")
    print(version, "verified capacity, timestamps, attributes and reply lengths")
    return mounts


def samples(version, client):
    lines = client.splitlines()
    indices = [i for i, s in enumerate(lines) if s.startswith("sample ")]
    require(len(indices) == len(RUNS), version + " sample count")
    for i, (mode, query, run) in zip(indices, RUNS):
        key = f"{version}-{mode}-{query}-{run}"
        fields = lines[i].split()
        require(fields[1:5] == [mode, query, str(run), str(N)], key)
        require(list(map(int, fields[6:])) == [N, N, N, 0, 0], key + " CIFS counters")
        t = Decimal(fields[5])
        result = json.loads(lines[i - 1])
        require(t.is_finite() and t > 10 and result["times"] == [float(t)]
                and result["command"] == f"./query {query} {N}"
                and result["exit_codes"] == [0], key + " hyperfine")
        yield key, result, "\t".join([version] + fields[1:]), t


def main():
    rows = ["version\tmode\tquery\trun\tcount\tseconds\tqueryinfos\tcreates\tcloses\tfailed\treconnects"]
    raw, times, common, boots, modules = {}, {}, {}, set(), set()
    warmups = []
    for version in COMMITS:
        server = Path(version + "-verify.log").read_text()
        client = Path(version + "-bench.log").read_text()
        boots.update([server.splitlines()[4], client.splitlines()[1]])
        modules.add(re.search(r"ksmbd ID (\w+)", server)[1])
        build = check_build(version, server, client)
        mounts = check_client(version, server, client)
        fixed = check_server(version)
        common[version] = (build, mounts, fixed, client.splitlines()[:1] + client.splitlines()[2:12],
                           [s for i, s in enumerate(server.splitlines()) if i != 4 and
                            not s.endswith("ksmbd.ko") and not s.startswith("ksmbd ID ")])
        for mode in MODES:
            check_trace(version, mode)
        for (mode, query, run), (key, result, row, t) in zip(RUNS, samples(version, client)):
            rows.append(row)
            raw[key] = result
            if run:
                times.setdefault((version, mode, query), []).append(t)
            else:
                warmups.append(t)

    require(common["target"] == common["parent"], "configuration, mounts, tools or data differ")
    require(len(boots) == 4 and len(modules) == 2, "check reboots and ksmbd IDs")
    print("Reboots, kernel, config, client, tools, mounts, share and test data verified.")
    summary = ["mode\tquery\tmetric\tparent_s\ttarget_s\tsaved_s\tsaved_pct"]
    for mode in MODES:
        for query in QUERIES:
            for metric in (median, mean):
                p = metric(times["parent", mode, query])
                t = metric(times["target", mode, query])
                saved = p - t
                summary.append(f"{mode}\t{query}\t{metric.__name__}\t{p}\t{t}\t{saved}\t{100*saved/p:.6f}")
    Path("samples.tsv").write_text("\n".join(rows) + "\n")
    Path("hyperfine.json").write_text(json.dumps(raw, indent=2) + "\n")
    Path("summary.tsv").write_text("\n".join(summary) + "\n")
    print(*summary, sep="\n")
    measured = [t for group in times.values() for t in group]
    for label, values in (("measured", measured), ("warmup", warmups)):
        print(len(values), label, "runs,", min(values), "to", max(values), "s")


if __name__ == "__main__":
    main()
