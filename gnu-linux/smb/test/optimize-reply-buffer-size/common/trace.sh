#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# In a private instance on the ksmbd guest, only during a short control.
set -euo pipefail
cd "$(dirname "$0")"
source ./case.conf
tag=$1 op=$2
[[ $tag =~ ^(smoke|parent|target)$ && $op =~ ^(start|stop)$ ]]
p=/sys/kernel/tracing/instances/smb-series-$tag-$order
if [[ $op = start ]]; then
    mkdir "$p"
    echo 0 > "$p/tracing_on"
    echo 'smb2_allocate_rsp_buf smb2_read ksmbd_vfs_zero_data ksmbd_vfs_zero_holes smb2_get_ea' > "$p/set_ftrace_filter"
    echo function > "$p/current_tracer"
    echo 'bytes_req >= 440' > "$p/events/kmem/kmalloc/filter"
    echo 1 > "$p/events/kmem/kmalloc/enable"
    echo 1 > "$p/tracing_on"
else
    echo 0 > "$p/tracing_on"
    trap 'rmdir "$p"' EXIT
    awk '
    /kmalloc: call_site=(smb2_allocate_rsp_buf|smb2_alloc_read_buf|ksmbd_vfs_|smb2_read|smb2_get_ea|smb2_get_info_file|smb2_encode_query_name|smb2_query_info)/ {
        for (i=1; i<=NF; i++) {
            if ($i ~ /^call_site=/) {split($i, a, /[=+]/); site=a[2]}
            if ($i ~ /^bytes_req=/) req=$i
            if ($i ~ /^bytes_alloc=/) print site, req, $i
        }
        next
    }
    /: (smb2_allocate_rsp_buf|smb2_read|ksmbd_vfs_zero_data|ksmbd_vfs_zero_holes|smb2_get_ea)( |$|\+|<)/ {
        for (i=1; i<=NF; i++)
            if ($i ~ /^(smb2_|ksmbd_vfs_)/) {
                split($i,a,"[+<]"); print a[1]; break
            }
    }' "$p/trace" | sort | uniq -c | tee "results/$tag.trace"
fi
