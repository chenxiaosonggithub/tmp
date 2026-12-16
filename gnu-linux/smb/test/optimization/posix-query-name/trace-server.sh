#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run only after all four files are open. No tracing during benchmarks.
set -euo pipefail
export LC_ALL=C
p=/sys/kernel/tracing/instances/posix-name-$$
mkdir "$p"
trap 'rmdir "$p"' EXIT
trap 'exit 130' INT TERM
echo 0 > "$p/tracing_on"
echo 'smb2_query_info get_file_all_info find_file_posix_info convert_to_nt_pathname smbConvertToUTF16' > "$p/set_ftrace_filter"
echo function > "$p/current_tracer"
echo 'bytes_req == 66 || bytes_req == 129 || bytes_req == 130 || bytes_req == 131 || bytes_req == 256 || bytes_req == 258 || bytes_req == 260' > "$p/events/kmem/kmalloc/filter"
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
    /kmalloc: call_site=(find_file_posix_info|smb2_encode_query_name|convert_to_nt_pathname)/ {
        for (i=1; i<=NF; i++) {
            if ($i ~ /^call_site=/) {split($i, a, /[=+]/); site=a[2]}
            if ($i ~ /^bytes_req=/) print $1, site, $i
        }
        next
    }
    /: (smb2_query_info|get_file_all_info|find_file_posix_info|convert_to_nt_pathname|smbConvertToUTF16)( |$|\+|<)/ {
        for (i=1; i<=NF; i++)
            if ($i ~ /^(smb2_query_info|get_file_all_info|find_file_posix_info|convert_to_nt_pathname|smbConvertToUTF16)/) {
                split($i,a,"[+<]"); print $1, a[1]; break
            }
    }' "$p/trace"
