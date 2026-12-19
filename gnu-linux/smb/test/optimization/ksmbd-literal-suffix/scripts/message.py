#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Write the measured medians only after successful validation."""
from pathlib import Path
import csv
import sys

d = Path(__file__).resolve().parents[1]
r = Path(sys.argv[1]) if len(sys.argv) > 1 else d / "results"
with (r / "summary.csv").open() as f:
    data = {(row["fs"], row["case"]): row for row in csv.DictReader(f)
            if row["group"] == "ab"}
rows = []
for fs, mode, case in (("tmpfs", "tmpfs", "all"), ("ext4", "ext4", "all"),
                       ("pinned", "tmpfs pin 1", "all"), ("pinmore", "tmpfs pin 2", "all"), ("tmpfs", "tmpfs", "pdf"),
                       ("ext4", "ext4", "pdf")):
    row = data[fs, case]
    pattern = "*" if case == "all" else "*.pdf"
    before, after, reduction = (float(row[k]) for k in ("before_s", "after_s", "reduction_pct"))
    rows.append(f"  {mode:<15}{pattern:<8}{row['pairs']:>5}{row['scans']:>7}"
                f"{before:>12.3f}{after:>11.3f}{reduction:>10.2f}%")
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

  # Median seconds per batch of hot scans, with balanced run order.
  # Both pin runs use vCPU 2 for the client and server TCP thread.
  # For '*' on tmpfs the paired geometric mean scan rate changed by""")
print(f"  # {diff:+.2f}% (95% CI {lo:+.2f}% to {hi:+.2f}%) over {main['pairs']} pairs.")
print("""
Test Results (two 4-vCPU VMs):

  Mode           Pattern Pairs  Scans  Before (s)  After (s)  Reduction""")
print("\n".join(rows))
