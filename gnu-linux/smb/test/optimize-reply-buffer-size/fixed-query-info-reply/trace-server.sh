#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Start after READY. End before the client closes fd 9.
set -euo pipefail
export LC_ALL=C
p=/sys/kernel/tracing/instances/qi-$$
mkdir "$p"
trap 'rmdir "$p"' EXIT
trap 'exit 130' INT TERM
echo 0 > "$p/tracing_on"
echo 'smb2_allocate_rsp_buf smb2_open smb2_query_info get_file_basic_info smb2_close' > "$p/set_ftrace_filter"
echo function > "$p/current_tracer"
echo 'bytes_req >= 448' > "$p/events/kmem/kmalloc/filter"
echo 1 > "$p/events/kmem/kmalloc/enable"
stats() {
    grep -E '^(SMB2_(QUERY_INFO|CREATE|CLOSE)|success|warning|error|other):' /proc/fs/ksmbd/server
}
stats
echo 1 > "$p/tracing_on"
echo "TRACING. Press Enter after DONE on the client."
read -r -t 240
echo 0 > "$p/tracing_on"
stats
awk '/kmalloc: call_site=smb2_allocate_rsp_buf/ {
        for (i=1; i<=NF; i++) if ($i ~ /^bytes_req=/) print $1, $i
        next
     }
     /: (smb2_(allocate_rsp_buf|open|query_info|close)|get_file_basic_info)( |$|\+|<)/ {
        for (i=1; i<=NF; i++) if ($i ~ /^(smb2_|get_file_basic_info)/) {
            split($i,a,"[+<]"); print $1, a[1]; break
        }
     }' "$p/trace"
