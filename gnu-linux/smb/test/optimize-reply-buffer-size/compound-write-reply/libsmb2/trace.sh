#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run on the server while ./client SERVER MODE trace is waiting at READY.
set -euo pipefail
p=/sys/kernel/tracing/instances/posix-compound-$$
mkdir "$p"
cleanup() {
    echo 0 > "$p/tracing_on"
    echo 0 > "$p/events/kmem/kmalloc/enable"
    echo nop > "$p/current_tracer"
    rmdir "$p"
}
trap cleanup EXIT
trap 'exit 130' INT TERM
echo 0 > "$p/tracing_on"
echo 'smb2_allocate_rsp_buf smb2_open create_posix_rsp_buf smb2_write smb2_close' > "$p/set_ftrace_filter"
echo function > "$p/current_tracer"
echo 'bytes_req >= 448' > "$p/events/kmem/kmalloc/filter"
echo 1 > "$p/events/kmem/kmalloc/enable"
stats() {
    grep -E '^(SMB2_(CREATE|WRITE|CLOSE)|written_bytes|success|error):' /proc/fs/ksmbd/server
}
stats
echo > "$p/trace"
echo 1 > "$p/tracing_on"
echo 'Tracing. Wait for DONE on the client, then press Enter here.'
read -r -t 120
echo 0 > "$p/tracing_on"
stats
awk '/kmalloc: call_site=smb2_allocate_rsp_buf/ {
         for (i=1; i<=NF; i++) if ($i ~ /^bytes_req=/) print $1, $i
         next
     }
     /: (smb2_(allocate_rsp_buf|open|write|close)|create_posix_rsp_buf)( |$|\+|<)/ {
         for (i=1; i<=NF; ++i)
             if ($i ~ /^(smb2_|create_posix_rsp_buf)/) {split($i,a,"[+<]"); print $1, a[1]; break}
     }' "$p/trace"
