#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run between the two prompts from client SERVER trace.
set -euo pipefail
p=/sys/kernel/tracing/instances/cw-$$
mkdir "$p"
trap 'rmdir "$p"' EXIT
trap 'exit 130' INT TERM
event=$p/events/kmem/kmalloc
echo 'bytes_req >= 1000' > "$event/filter"
counts() {
    grep -E '^(SMB2_(CREATE|WRITE|CLOSE)|success|error):' /proc/fs/ksmbd/server
}
counts
echo 1 > "$event/enable"
echo 'Tracing. Wait for DONE on the client, then press Enter here.'
read -r -t 90
echo 0 > "$event/enable"
counts
awk '/kmalloc: call_site=smb2_allocate_rsp_buf/ {
    for (i=1; i<=NF; i++) if ($i ~ /^bytes_req=/) print $i
}' "$p/trace" | sort | uniq -c
