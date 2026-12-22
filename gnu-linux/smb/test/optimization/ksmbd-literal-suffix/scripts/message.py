#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Write the measured medians only after successful validation."""
from pathlib import Path
import csv
from statistics import median
import sys

d = Path(__file__).resolve().parents[1]
r = Path(sys.argv[1]) if len(sys.argv) > 1 else d / "results"
with (r / "summary.csv").open() as f:
    data = {(row["fs"], row["case"]): row for row in csv.DictReader(f)
            if row["group"] == "ab"}
with (r / "samples.csv").open() as f:
    samples = [s for s in csv.DictReader(f) if s["group"] == "ab"]
rows = []
for fs, mode, case in (("tmpfs", "tmpfs", "all"), ("ext4", "ext4", "all"),
                       ("pinned", "tmpfs pin 1", "all"), ("pinmore", "tmpfs pin 2", "all"), ("tmpfs", "tmpfs", "pdf"),
                       ("ext4", "ext4", "pdf")):
    row = data[fs, case]
    pattern = "*" if case == "all" else "*.pdf"
    rates = []
    for tag in ("base", "suffix"):
        batch = [s for s in samples if (s["fs"], s["case"], s["tag"]) == (fs, case, tag)]
        assert len(batch) == int(row["pairs"])
        assert all(s["scans"] == row["scans"] for s in batch)
        rates.append(median(int(s["scans"]) * 1e9 / int(s["elapsed_ns"]) for s in batch))
    before, after = rates
    gain = 100 * (after / before - 1)
    rows.append(f"  {mode:<12}{pattern:<7}{row['pairs']:>6}{row['scans']:>6}"
                f"{before:>17.2f}{after:>16.2f}{gain:>+8.2f}%")
main = data["tmpfs", "all"]
diff, lo, hi = (float(main[k]) for k in ("paired_pct", "ci_low", "ci_high"))
print("""smb/server: match literal suffixes directly in directory searches

For a pattern such as "*.pdf", match_pattern() retries the literal
part at successive offsets in every directory entry. Only the last
four bytes can match that suffix.

Identify a single leading '*' followed by a literal suffix once per
QUERY_DIRECTORY request. Reject shorter names and compare just the
trailing bytes with strncasecmp(). This keeps the byte-wise case
folding of match_pattern() and works with non-NUL-terminated names.
Keep using match_pattern() for a bare '*' and other patterns.

With 20,000 files, "*.pdf" returns 200 entries on one page. A bare
'*' returns 20,002 entries including the dot entries over 57 pages.
The small slowdown for '*' in the first CPU-pinned run did not
recur in the longer series or with default scheduling.

The suffix length fits in existing padding on x86-64. The response
buffer sizes below are unchanged for a 64 KiB output limit.

Memory Savings:

  Request                           Before (B)  After (B)  Reduction
  QUERY_DIRECTORY                       65,612     65,612      0.00%
  CREATE + QUERY_DIRECTORY + CLOSE      66,628     66,628      0.00%

Key Test Steps:

  # Server (ksmbd exports /tmp/s_test as "test")
  # Use tmpfs or a warm ext4 directory on a RAM-backed loop device.
  python: d = Path("/tmp/s_test/mf-bench")
          d.mkdir()
          for i in range(20000):
              ext = ("jpg", "csv", "xlsx", "txt")[i % 4]
              if i % 100 == 0:
                  ext = "PDF" if i % 200 else "pdf"
              name = f"project-{i%47:02d}-2026-12-{1+i%28:02d}-"
              (d / f"{name}report-revision-{i:06d}.{ext}").touch()

  # Client (libsmb2, one connection per batch)
  # Each scan opens mf-bench, queries until NO_MORE_FILES and closes.
  C program: smb2_set_version(ctx, SMB2_VERSION_0311);
             smb2_connect_share(ctx, server, "test", "root");
             o.name = "mf-bench";
             o.create_options = SMB2_FILE_DIRECTORY_FILE;
             o.desired_access = SMB2_GENERIC_READ;
             o.create_disposition = SMB2_FILE_OPEN;
             wait_for(smb2_cmd_create_async(ctx, &o, result,
                                            (void *)OPEN));
             q.file_information_class =
                     SMB2_FILE_ID_FULL_DIRECTORY_INFORMATION;
             q.name = pattern;  /* "*" or "*.pdf" */
             q.output_buffer_length = 65536;
             memcpy(q.file_id, fid, sizeof(fid));
             wait_for(smb2_cmd_query_directory_async(ctx, &q,
                                                     result,
                                                     (void *)QUERY));
             memcpy(c.file_id, fid, sizeof(fid));
             wait_for(smb2_cmd_close_async(ctx, &c, result,
                                           (void *)CLOSE));

  # Each batch contains the listed number of complete scans.
  # Run batches in balanced order and compare median scan rates.
  # Both pin runs use vCPU 2 for the client and server TCP thread.
  # For '*' on tmpfs the paired geometric mean scan rate changed by""")
print(f"  # {diff:+.2f}% (95% CI {lo:+.2f}% to {hi:+.2f}%) over {main['pairs']} pairs.")
print("""
Test Results (two 4-vCPU VMs):

  Mode        Pattern Pairs Scans Before (scans/s) After (scans/s)     Gain""")
print("\n".join(rows))
