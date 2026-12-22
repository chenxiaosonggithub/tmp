#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Generate the candidate commit text from the completed measurements."""
import csv
from pathlib import Path
import sys

r = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]/"results"
with (r/"summary.csv").open() as f:
    rows = {v["case"]:v for v in csv.DictReader(f) if v["group"]=="combined"}
with (r/"samples.csv").open() as f:
    samples = list(csv.DictReader(f))
assert len(samples)==2*sum(int(v["pairs"]) for v in rows.values())
extra = r / "4k"
order = "All tests used balanced pairs."
if extra.is_dir():
    order = ("The 4 KiB tests used separate boots, patched first.\n"
             "  # Other tests used balanced pairs.")
    with (extra / "summary.csv").open() as f:
        fixed = {v["case"]: v for v in csv.DictReader(f)}
    assert set(fixed) == {"dir4-1", "dir4-4"}
    with (extra / "samples.csv").open() as f:
        more = list(csv.DictReader(f))
    assert len(more) == 24 and all(v["buf"] == "4096" for v in more)
    for case, v in fixed.items():
        assert int(v["runs_per_version"]) == 6
        for version in ("base", "resume"):
            assert sum(s["version"] == version and "dir4-" + s["jobs"] == case
                       for s in more) == 6
    rows.update(fixed)
    samples.extend(more)
assert min(float(v["elapsed_s"]) for v in samples)>=11
assert min(float(v["overlap_s"]) for v in samples)>10
r4 = rows["ls-4"]
print(f"""smb: client: resume cached directory scans without serializing readers

Each getdents64() on a fully cached directory starts at the list
head, skipping entries up to ctx->pos under de_mutex. Small buffers
make the cost of a full scan quadratic. Even the final read at EOF
walks the entire list.

Remember the first entry that dir_emit() could not return and check
the last position for EOF. Use the hint only when it is at or before
the requested position. A seek or a competing reader can change the
starting point but the existing position check still handles gaps.

Stop accepting entries when the builder publishes the completed list.
Check validity under de_mutex, then drop it before copying entries to
userspace. Invalidation leaves the entries in place. Hold the tlink
and cached fid through the walk and use READ_ONCE() and WRITE_ONCE()
for the shared hint.

With four processes repeatedly running ls on the same directory,
median throughput rises from {float(r4["base_sps"]):.2f} to {float(r4["opt_sps"]):.2f} scans/s across all
readers, a gain of {float(r4["rate_pct"]):.2f}%. A single reader gains {float(rows["ls-1"]["rate_pct"]):.2f}%.

On x86-64 the hint adds one pointer per cached directory. There is
no new per-open allocation.

Memory Savings:

  Allocation                  Before (B)  After (B)  Reduction
  cached_fid                         440        448     -1.82%
  cached_dirent                      168        168      0.00%

Key Test Steps:

  # Server (ksmbd exports /tmp/s_test on tmpfs as "test")
  python: d = Path("/tmp/s_test/mf-bench")
          d.mkdir()
          for i in range(32768):
              (d / f"{{i:08d}}").touch()

  # Client (nounix, GNU coreutils 9.4, same directory per reader)
  opts=vers=3.1.1,username=root,nosharesock,cache=none
  mount -t cifs "//$server_ip/test" /mnt -o "$opts"
  export LC_ALL=C
  ls /mnt/mf-bench >/dev/null
  ls -U /mnt/mf-bench >/dev/null

  # For getdents64, use the listed buffer size. In the mixed case
  # give each reader one of 4, 8, 12, 16, 24, 32, 48 and 64 KiB.
  C program: int fd = open("/mnt/mf-bench", O_RDONLY | O_DIRECTORY);
             while (syscall(SYS_getdents64, fd, buf, size) > 0)
                     /* consume records */;
             close(fd);
  umount /mnt

  # Each reader repeated one operation for at least 11 seconds.
  # QUERY_DIRECTORY counts stayed constant during cached scans.
  # {order}
  # The table lists the number of timed runs per version.
  # Count full directory scans per second across all readers.
  # Compare the median scan rate of each version.
""")
print("Test Results (two 4-vCPU VMs):\n")
print("  Operation  Readers  Runs  Before (scans/s)  After (scans/s)       Gain")
names = {"ls":"ls", "lsU":"ls -U", "dir4":"4 KiB", "dir32":"32 KiB", "dir1m":"1 MiB", "mixed":"mixed"}
cases = sorted(rows,key=lambda k:(list(names).index(k.split("-")[0]),int(k.split("-")[1])))
for key in cases:
    v = rows[key]
    op,jobs = key.split("-")
    runs = v.get("runs_per_version", v.get("pairs"))
    print(f"  {names[op]:<9}{jobs:>9}{runs:>6}"
          f"{float(v['base_sps']):>18.2f}{float(v['opt_sps']):>17.2f}"
          f"{float(v['rate_pct']):>+10.2f}%")
