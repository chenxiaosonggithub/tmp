#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Use only between READY and DONE, outside all timed runs.
set -euo pipefail
export LC_ALL=C
p=/sys/kernel/tracing/instances/file-all-info-$$
mkdir "$p"
trap 'rmdir "$p"' EXIT
trap 'exit 130' INT TERM
echo 0 > "$p/tracing_on"
echo 'smb2_allocate_rsp_buf smb2_query_info smb2_open smb2_close get_file_all_info find_file_posix_info convert_to_nt_pathname smbConvertToUTF16' > "$p/set_ftrace_filter"
echo function > "$p/current_tracer"
echo 'bytes_req == 448 || bytes_req == 8368 || bytes_req == 66 || bytes_req == 136 || bytes_req == 137 || bytes_req == 202 || bytes_req == 274 || bytes_req == 404' > "$p/events/kmem/kmalloc/filter"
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
awk '
    /^# entries-in-buffer/ {print}
    /kmalloc: call_site=(smb2_allocate_rsp_buf|get_file_all_info|smb2_encode_query_name|convert_to_nt_pathname|find_file_posix_info)/ {
        for (i=1; i<=NF; i++) {
            if ($i ~ /^call_site=/) {split($i, a, /[=+]/); site=a[2]}
            if ($i ~ /^bytes_req=/) req=$i
            if ($i ~ /^bytes_alloc=/) print $1, site, req, $i
        }
        next
    }
    /: (smb2_(allocate_rsp_buf|query_info|open|close)|get_file_all_info|find_file_posix_info|convert_to_nt_pathname|smbConvertToUTF16)( |$|\+|<)/ {
        for (i=1; i<=NF; i++)
            if ($i ~ /^(smb2_|get_file_all_info|find_file_posix_info|convert_to_nt_pathname|smbConvertToUTF16)/) {
                split($i,a,"[+<]"); print $1, a[1]; break
            }
    }' "$p/trace"
