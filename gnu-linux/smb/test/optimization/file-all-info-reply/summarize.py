#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run from results/ to verify and compare standalone FILE_ALL_INFORMATION queries."""
import argparse
import hashlib
import json
import re
from collections import Counter
from decimal import Decimal
from pathlib import Path
from statistics import mean, median

COMMITS = {"target": "cbe784a67741bed31ae10ec6ba55d22c68626733",
           "parent": "d5bcdaabbba771ef35453c296ad34c22c29fd6d1"}
MODES = ("nounix", "posix")
LENGTHS = (64, 134, 135, 200)
CASES = [(mode, length) for mode in MODES for length in (64, 200)]
N = 200000
TRACE_N = 10


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(name):
    return Path(name).read_text()


def check_build(version, server, client, expected_commit):
    build = read(version + "-build.log")
    require(build.splitlines()[0] == expected_commit and "build_rc=0" in build
            and "bzImage is ready" in build and "DEPMOD " in build
            and "MODPOST Module.symvers" in build and ".config" in build
            and not re.search(r"fail!|error:|\*\*\*", build, re.I), version + " build")
    notes = re.search(r"(\w{64})  vmlinux.notes", build)[1]
    for log in (server, client):
        require(notes + "  /sys/kernel/notes" in log and "kvm-clock" in log, version + " kernel")
    for module, log, count in (("cifs", client, len(MODES)), ("ksmbd", server, 1)):
        mod_id = re.search(rf"/{module}\.ko\n +Build ID: (\w+)", build)[1]
        digest = re.search(rf"(\w{{64}})  .*/{module}\.ko", build)[1]
        require(log.count(f"{module} ID {mod_id}\n") == count and digest in log, module)
        print(version, module, mod_id)
    hashes = re.findall(r"^([0-9a-f]{64})  .*/(?:\.config|bzImage|cifs\.ko)$", build, re.M)
    require(len(hashes) == 3, version + " build hashes")
    return notes, hashes


def counters(text):
    return {k: int(v) for k, v in re.findall(r"^(\w+):\s+(\d+)$", text, re.M)}


def check_server(version, runs):
    # Each lseek adds one successful QUERY_INFO. The residual requests and
    # statuses must equal those in the one-query-per-file control.
    fixed = {}
    for suffix, requests in (("-ctrl", len(CASES)), ("", len(runs) * N)):
        key = version + suffix
        before, after = [counters(read(key + ext)) for ext in (".before", ".after")]
        for state in (before, after):
            require(state["clients"] == state["open_files"] == 0, key + " busy")
        delta = {cmd: after[cmd] - before[cmd] for cmd in before}
        print(key, "server", *(f"{k}={delta[k]}" for k in (
            "SMB2_QUERY_INFO", "SMB2_CREATE", "SMB2_CLOSE", "warning", "error", "other")))
        for cmd in ("SMB2_QUERY_INFO", "requests", "success"):
            require(delta[cmd] >= requests, key + " " + cmd)
            delta[cmd] -= requests
        if suffix:
            fixed = delta
        require(delta == fixed, key + " extra commands or changed status counts")
    return fixed


def check_client(version, server, client):
    names = re.findall(r"^file /tmp/s_test/([a-zA-Z0-9_-]+) inode \d+ bytes 5 ", server, re.M)
    require(tuple(map(len, names)) == LENGTHS, version + " filenames")
    manifest = hashlib.sha256(("\n".join(names) + "\n").encode()).hexdigest()
    require(manifest + "  names\n" in client, version + " manifest")
    mounts = re.findall(r"^//.*$", client, re.M)
    require(len(mounts) == len(MODES) and all(f",{m}," in line and ",vers=3.1.1," in line
                                              for m, line in zip(MODES, mounts)), version + " mounts")
    for phase in ("bench", "control", "trace"):
        suffix = "trace-client" if phase == "trace" else phase
        log = read(f"{version}-{suffix}.log")
        require(re.findall(r"^//.*$", log, re.M) == mounts
                and log.split("//", 1)[0] == client.split("//", 1)[0]
                and re.findall(r"^cifs ID .+$", log, re.M) == re.findall(r"^cifs ID .+$", client, re.M)
                and log.endswith("complete " + phase + "\n"), phase + " mounts/tools")
        require(re.findall(r"^unmounted (\w+)$", log, re.M) == list(MODES), phase + " umount")
        if phase == "bench":
            continue
        if phase == "control":
            expected = [f"control {mode} {length} 0 1 - 1 0 0 0 0" for mode, length in CASES]
            require(log.count("checked 1 size 5\n") == len(CASES), "control sizes")
        else:
            n = TRACE_N * len(LENGTHS)
            expected = [f"trace {mode} 0 {n} - {n} 0 0 0 0" for mode in MODES]
            require(re.findall(rf"^length (\d+)\nchecked {TRACE_N} size 5$", log, re.M)
                    == list(map(str, LENGTHS)) * len(MODES), "boundary checks")
        require(re.findall(rf"^{phase} .+$", log, re.M) == expected, phase + " counters")
    return mounts


def samples(version, client, runs):
    lines = client.splitlines()
    indices = [i for i, s in enumerate(lines) if s.startswith("bench ")]
    require(len(indices) == len(runs), version + " sample count")
    for i, (mode, length, run) in zip(indices, runs):
        key = f"{version}-{mode}-{length}-{run}"
        fields = lines[i].split()
        require(fields[1:5] == [mode, str(length), str(run), str(N)], key)
        require(list(map(int, fields[6:])) == [N, 0, 0, 0, 0], key + " CIFS counters")
        t = Decimal(fields[5])
        result = json.loads(lines[i - 1])
        require(lines[i - 2] == f"checked {N} size 5" and t.is_finite() and t > 10
                and result["times"] == [float(t)] and result["command"] == f"./query {N}"
                and result["exit_codes"] == [0], key + " hyperfine")
        yield key, result, "\t".join([version] + fields[1:]), t


def check_trace(version, mode):
    key = f"{version}-{mode}"
    trace = read(key + "-trace.log")
    before, after = map(counters, trace.split("TRACING."))
    for cmd in ("SMB2_QUERY_INFO", "SMB2_CREATE", "SMB2_CLOSE", "success", "warning", "error", "other"):
        expected = TRACE_N * len(LENGTHS) if cmd in ("SMB2_QUERY_INFO", "success") else 0
        require(after[cmd] - before[cmd] == expected, key + " " + cmd)
    recorded, written = re.search(r"entries-in-buffer/entries-written:\s*(\d+)/(\d+)", trace).groups()
    require(recorded == written, key + " lost trace data")
    # Retain both the requested size and the slab size reported by kmalloc.
    events = iter(re.findall(r"^(\S+) ((?:smb2_|get_file_|find_file_|convert_to_|smbConvert)\w+)"
                             r"(?: bytes_req=(\d+) bytes_alloc=(\d+))?$", trace, re.M))
    response = 448 if version == "target" else 8368
    utf16_site = ("smb2_encode_query_name" if "smb2_encode_query_name bytes_req=" in trace
                  else "get_file_all_info")
    for length in LENGTHS:
        allocations = Counter()
        expected = [("smb2_allocate_rsp_buf", response), ("smb2_query_info", None),
                    ("get_file_all_info", None), ("convert_to_nt_pathname", None),
                    ("convert_to_nt_pathname", length + 2)]
        # Backslash, filename and NUL must all fit in 272 UTF-16 bytes.
        utf16 = 2 * (length + 2)
        if version == "target" and utf16 > 272:
            expected.append((utf16_site, utf16))
        expected.append(("smbConvertToUTF16", None))
        for n in range(TRACE_N):
            label = f"{key} {length} #{n + 1}"
            first = next(events, None)
            require(first and first[1:] == ("smb2_allocate_rsp_buf", "", ""),
                    f"{label} expected response allocation, got {first}")
            for site, req in expected:
                actual = next(events, None)
                require(actual and actual[:3] == (first[0], site, str(req or "")),
                        f"{label} expected {site} {req}, got {actual}")
                if req:
                    allocated = int(actual[3])
                    require(allocated >= req, label + " bytes_alloc")
                    allocations[site, req, allocated] += 1
        print(key, length, "bytes,", TRACE_N, "standalone FILE_ALL_INFORMATION")
        for (site, req, allocated), count in allocations.items():
            print(" ", site, "bytes_req", req, "bytes_alloc", allocated, "count", count)
            yield f"{version}\t{mode}\t{length}\t{site}\t{req}\t{allocated}\t{count}"
    require(next(events, None) is None, key + " extra trace events")


def boot_id(log):
    ids = re.findall(r"^[0-9a-f-]{36}$", log, re.M)
    require(len(ids) == 1, "boot ID")
    return ids[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", default=COMMITS["target"],
                        help="expected full target commit ID (default: %(default)s)")
    parser.add_argument("--runs", type=int, default=3, help="measured runs per case, excluding warmup")
    args = parser.parse_args()
    require(args.runs > 0, "expected at least one measured run")
    runs = [(mode, length, i) for mode, length in CASES for i in range(args.runs + 1)]
    require(re.fullmatch(r"[a-f0-9]{40}", args.target) and args.target != COMMITS["parent"],
            "expected a full target commit ID different from the parent")
    rows = ["version\tmode\tlength\trun\tcount\tseconds\tqueryinfos\tcreates\tcloses\tfailed\treconnects"]
    allocations = ["version\tmode\tlength\tcall_site\tbytes_req\tbytes_alloc\tcount"]
    raw, times, common, boots, modules = {}, {}, {}, set(), set()
    warmups = []
    for version, commit in dict(COMMITS, target=args.target).items():
        server = read(version + "-verify.log")
        client = read(version + "-bench.log")
        server_boot, client_boot = boot_id(server), boot_id(client)
        boots.update([server_boot, client_boot])
        modules.add(re.search(r"ksmbd ID (\w+)", server)[1])
        build = check_build(version, server, client, commit)
        mounts = check_client(version, server, client)
        fixed = check_server(version, runs)
        common[version] = (build, mounts, fixed, client.split("//", 1)[0].replace(client_boot, ""),
                           [s for s in server.splitlines() if s != server_boot and
                            not s.endswith("ksmbd.ko") and not s.startswith("ksmbd ID ")])
        for mode in MODES:
            allocations.extend(check_trace(version, mode))
        for (mode, length, run), (key, result, row, t) in zip(runs, samples(version, client, runs), strict=True):
            rows.append(row)
            raw[key] = result
            if run:
                times.setdefault((version, mode, length), []).append(t)
            else:
                warmups.append(t)
    require(common["target"] == common["parent"], "configuration, mounts, tools or files differ")
    require(len(boots) == 4 and len(modules) == 2, "check reboots and ksmbd IDs")
    print("Reboots, kernel, config, client, tools, mounts, share and test data verified.")
    summary = ["mode\tlength\tmetric\tparent_s\ttarget_s\tsaved_s\tsaved_pct\tsaved_us_per_query"]
    for mode, length in CASES:
        for metric in (median, mean):
            p = metric(times["parent", mode, length])
            t = metric(times["target", mode, length])
            saved = p - t
            summary.append(f"{mode}\t{length}\t{metric.__name__}\t{p}\t{t}\t{saved}\t{100*saved/p:.6f}"
                           f"\t{saved*1000000/N:.6f}")
    Path("samples.tsv").write_text("\n".join(rows) + "\n")
    Path("hyperfine.json").write_text(json.dumps(raw, indent=2) + "\n")
    Path("allocations.tsv").write_text("\n".join(allocations) + "\n")
    Path("summary.tsv").write_text("\n".join(summary) + "\n")
    print(*summary, sep="\n")
    measured = [t for group in times.values() for t in group]
    for label, values in (("measured", measured), ("warmup", warmups)):
        print(len(values), label, "runs,", min(values), "to", max(values), "s")


if __name__ == "__main__":
    main()
