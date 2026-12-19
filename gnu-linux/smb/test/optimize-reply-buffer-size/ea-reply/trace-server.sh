#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run once per mount after client.sh announces READY.
set -euo pipefail
export LC_ALL=C
p=/sys/kernel/tracing/instances/ea-server-$$
mkdir "$p"
trap 'rmdir "$p"' EXIT
trap 'exit 130' INT TERM
echo 0 > "$p/tracing_on"
echo 'smb2_allocate_rsp_buf smb2_open smb2_query_info smb2_get_ea smb2_close' > "$p/set_ftrace_filter"
echo function > "$p/current_tracer"
echo 'bytes_req >= 448' > "$p/events/kmem/kmalloc/filter"
echo 1 > "$p/events/kmem/kmalloc/enable"
stats() {
    grep -E '^(SMB2_(QUERY_INFO|CREATE|CLOSE)|success|warning|error|other):' /proc/fs/ksmbd/server
}
stats
echo 1 > "$p/tracing_on"
echo "TRACING. Wait for DONE on client, then press Enter."
read -r -t 180
echo 0 > "$p/tracing_on"
stats
awk '/kmalloc: call_site=smb2_allocate_rsp_buf/ {
        for (i=1; i<=NF; i++) if ($i ~ /^bytes_req=/) print $1, $i
        next
     }
     /: smb2_(allocate_rsp_buf|open|query_info|get_ea|close)( |$|\+|<)/ {
        for (i=1; i<=NF; i++) if ($i ~ /^smb2_/) {
            split($i,a,"[+<]"); print $1, a[1]; break
        }
     }' "$p/trace"
