#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Additional path check only. Never run with timed workloads.
set -euo pipefail
v=$1
p=/sys/kernel/tracing/instances/smb-series-stream-$v
case $2 in
    start)
        mkdir "$p"
        echo 0 > "$p/tracing_on"
        echo 'smb2_read smb2_alloc_read_buf' > "$p/set_ftrace_filter"
        echo function > "$p/current_tracer"
        echo 'bytes_req >= 1024' > "$p/events/kmem/kmalloc/filter"
        echo 1 > "$p/events/kmem/kmalloc/enable"
        echo 1 > "$p/tracing_on" ;;
    stop)
        echo 0 > "$p/tracing_on"
        trap 'rmdir "$p"' EXIT
        awk '
        /kmalloc: call_site=(smb2_alloc_read_buf|ksmbd_vfs_getcasexattr|smb2_read|ksmbd_vfs_read)/ {
            for (i=1; i<=NF; i++) {
                if ($i ~ /^call_site=/) {split($i, a, /[=+]/); site=a[2]}
                if ($i ~ /^bytes_req=/) req=$i
                if ($i ~ /^bytes_alloc=/) print site, req, $i
            }
            next
        }
        /: (smb2_alloc_read_buf|smb2_read)( |$|\+|<)/ {
            for (i=1; i<=NF; i++)
                if ($i ~ /^smb2_/) {split($i,a,"[+<]"); print a[1]; break}
        }' "$p/trace" | sort | uniq -c | tee "results/$v-stream-server.trace" ;;
    client)
        tmp=$(mktemp)
        trap 'rm -f "$tmp"; if [[ -d $p ]]; then rmdir "$p"; fi' EXIT
        mkdir "$p"
        export p
        sed '/^    env -u PASSWD python3/i\    echo 1 > "$p/events/cifs/smb3_read_enter/enable"; echo 1 > "$p/tracing_on"
             /^    env -u PASSWD python3/a\    echo 0 > "$p/tracing_on"' client.sh > "$tmp"
        bash "$tmp" "$3" "$v" 13 4 0 > "results/$v-stream-client.probe" 2>&1
        grep 'smb3_read_enter:' "$p/trace" | sed 's/.* offset=/offset=/' | sort | uniq -c |
            tee "results/$v-stream-client.trace" ;;
    *) exit 2 ;;
esac
