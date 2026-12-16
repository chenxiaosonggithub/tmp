#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Verify raw logs in results/ before comparing the two kernels."""
import hashlib
import json
import re
from decimal import Decimal
from pathlib import Path
from statistics import mean, median

COMMITS = {"target": "e53b004bdbc5563608df81ce0491a5d7f20ba348",
           "parent": "d5bcdaabbba771ef35453c296ad34c22c29fd6d1"}
MODES = ("nounix", "posix")
LENGTHS = (64, 127, 128, 129)
N = 200000
RUNS = [(mode, i) for mode in MODES for i in range(6)]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(name):
    return Path(name).read_text()


def check_build(version, server, client):
    build = read(version + "-build.log")
    require(build.splitlines()[0] == COMMITS[version] and "build_rc=0" in build
            and "bzImage is ready" in build and "DEPMOD " in build
            and "MODPOST Module.symvers" in build and ".config" in build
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
    # Remove the one successful QUERY_INFO per statx. What remains should
    # match the mount/open/close/unmount overhead in the single-query control.
    fixed = {}
    for suffix, requests in (("-ctrl", 2), ("", len(RUNS) * N)):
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
    names = re.findall(r"^file /tmp/s_test/(\w[\w-]+) inode \d+ bytes 5 ", server, re.M)
    require(tuple(map(len, names)) == LENGTHS, version + " filenames")
    manifest = hashlib.sha256(("\n".join(names) + "\n").encode()).hexdigest()
    require(manifest + "  names\n" in client, version + " manifest")
    mounts = re.findall(r"^//.*$", client, re.M)
    require(len(mounts) == 2 and all(f",{m}," in line and ",vers=3.1.1," in line
                                     for m, line in zip(MODES, mounts)), version + " mounts")
    for phase in ("bench", "control", "trace"):
        suffix = "trace-client" if phase == "trace" else phase
        log = read(f"{version}-{suffix}.log")
        require(re.findall(r"^//.*$", log, re.M) == mounts
                and log.split("//", 1)[0] == client.split("//", 1)[0]
                and log.endswith("complete " + phase + "\n"), phase + " mounts/tools")
        require(re.findall(r"^unmounted (\w+)$", log, re.M) == list(MODES), phase + " umount")
        if phase == "bench":
            continue
        n = 1 if phase == "control" else 40
        expected = [f"{phase} {mode} 0 {n} - {n} 0 0 0 0" for mode in MODES]
        require(re.findall(rf"^{phase} .+$", log, re.M) == expected, phase + " counters")
        if phase == "trace":
            require(re.findall(r"^length (\d+)\nchecked 10 size 5$", log, re.M)
                    == list(map(str, LENGTHS)) * 2, "boundary checks")
        else:
            require(log.count("checked 1 size 5\n") == 2, "control sizes")
    return mounts


def samples(version, client):
    lines = client.splitlines()
    indices = [i for i, s in enumerate(lines) if s.startswith("bench ")]
    require(len(indices) == len(RUNS), version + " sample count")
    for i, (mode, run) in zip(indices, RUNS):
        key = f"{version}-{mode}-{run}"
        fields = lines[i].split()
        require(fields[1:4] == [mode, str(run), str(N)], key)
        require(list(map(int, fields[5:])) == [N, 0, 0, 0, 0], key + " CIFS counters")
        t = Decimal(fields[4])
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
        expected = 40 if cmd in ("SMB2_QUERY_INFO", "success") else 0
        require(after[cmd] - before[cmd] == expected, key + " " + cmd)
    recorded, written = re.search(r"entries-in-buffer/entries-written:\s*(\d+)/(\d+)", trace).groups()
    require(recorded == written, key + " lost trace data")
    chain = "find_file_posix_info" if mode == "posix" else "get_file_all_info"
    events = iter(re.findall(r"^(\S+) ((?:smb2_|get_file_|find_file_|convert_to_|smbConvert)\w+"
                             r"(?: bytes_req=\d+)?)$", trace, re.M))
    for length in LENGTHS:
        alloc = mode == "posix" and (version == "parent" or length >= 128)
        for n in range(10):
            worker, first = next(events)
            require(first == "smb2_query_info", key + " " + first)
            expected = [chain, "convert_to_nt_pathname"]
            # The original NT pathname (with backslash + NUL) is also 130
            # bytes for a 128-byte filename. Keep that allocation separate.
            expected.append(f"convert_to_nt_pathname bytes_req={length + 2}")
            if alloc:
                expected.append(f"find_file_posix_info bytes_req={2 * (length + 1)}")
            for event in expected + ["smbConvertToUTF16"]:
                actual = next(events, None)
                require(actual == (worker, event), f"{key} {length} #{n} {event} got {actual}")
        print(key, length, "bytes:", chain, "x10, UTF-16 temporary allocations",
              f"10 x {2 * (length + 1)} B" if alloc else "0")
    require(next(events, None) is None, key + " extra trace events")


def main():
    rows = ["version\tmode\trun\tcount\tseconds\tqueryinfos\tcreates\tcloses\tfailed\treconnects"]
    raw, times, common, boots, modules = {}, {}, {}, set(), set()
    warmups = []
    for version in COMMITS:
        server = read(version + "-verify.log")
        client = read(version + "-bench.log")
        boots.update([server.splitlines()[4], client.splitlines()[1]])
        modules.add(re.search(r"ksmbd ID (\w+)", server)[1])
        build = check_build(version, server, client)
        mounts = check_client(version, server, client)
        fixed = check_server(version)
        common[version] = (build, mounts, fixed, client.splitlines()[:1] + client.splitlines()[2:13],
                           [s for i, s in enumerate(server.splitlines()) if i != 4 and
                            not s.endswith("ksmbd.ko") and not s.startswith("ksmbd ID ")])
        for mode in MODES:
            check_trace(version, mode)
        for (mode, run), (key, result, row, t) in zip(RUNS, samples(version, client)):
            rows.append(row)
            raw[key] = result
            if run:
                times.setdefault((version, mode), []).append(t)
            else:
                warmups.append(t)
    require(common["target"] == common["parent"], "configuration, mounts, tools or files differ")
    require(len(boots) == 4 and len(modules) == 2, "check reboots and ksmbd IDs")
    print("Reboots, kernel, config, client, tools, mounts, share and test data verified.")
    summary = ["mode\tmetric\tparent_s\ttarget_s\tsaved_s\tsaved_pct\tsaved_us_per_query"]
    for mode in MODES:
        for metric in (median, mean):
            p = metric(times["parent", mode])
            t = metric(times["target", mode])
            saved = p - t
            summary.append(f"{mode}\t{metric.__name__}\t{p}\t{t}\t{saved}\t{100*saved/p:.6f}"
                           f"\t{saved*1000000/N:.6f}")
    Path("samples.tsv").write_text("\n".join(rows) + "\n")
    Path("hyperfine.json").write_text(json.dumps(raw, indent=2) + "\n")
    Path("summary.tsv").write_text("\n".join(summary) + "\n")
    print(*summary, sep="\n")
    measured = [t for group in times.values() for t in group]
    for label, values in (("measured", measured), ("warmup", warmups)):
        print(len(values), label, "runs,", min(values), "to", max(values), "s")


if __name__ == "__main__":
    main()
