#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run only after timing. The client synchronizes via the shared results directory.
set -euo pipefail
export LC_ALL=C
v=${1:?target or parent}
[[ $v == target || $v == parent ]]
p=/sys/kernel/tracing/instances/mf-alloc-$$
mkdir "$p"
trap 'rmdir "$p"' EXIT
trap 'exit 130' INT TERM
event=$p/events/kmem/kmalloc
echo 'bytes_req >= 1000' > "$event/filter"
. ./alloc-sync.sh
signal_step start
for mode in nounix posix; do
    for op in stat readlink; do
        tag=$v-$mode-$op
        await_step "$tag.ready"
        echo > "$p/trace"
        echo 1 > "$event/enable"
        signal_step "$tag.go"
        await_step "$tag.done"
        echo 0 > "$event/enable"
        echo "$tag"
        # Keep requested sizes only, including requests that fall back to vmalloc.
        awk '/kmalloc: call_site=smb2_allocate_rsp_buf/ {
                 for (j=1; j<=NF; ++j) if ($j ~ /^bytes_req=/) print $j
             }' "$p/trace" | tee "$tag.sizes" | sort | uniq -c
        signal_step "$tag.stop"
    done
done
await_step end
rm -- "$signal_file"
echo complete
