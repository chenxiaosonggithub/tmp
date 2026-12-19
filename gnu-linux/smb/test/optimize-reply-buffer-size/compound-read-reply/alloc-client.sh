#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
export LC_ALL=C
server=${1:?server address}
v=${2:?target or parent}
[[ $v == target || $v == parent ]]
: "${PASSWD:?set PASSWD}"
out=$PWD
. ./alloc-sync.sh
await_step start
mounted=0
cleanup() {
    cd /
    if (( mounted )); then umount /mnt; fi
}
trap cleanup EXIT
trap 'exit 130' INT TERM
for mode in nounix posix; do
    if mountpoint -q /mnt; then echo "/mnt in use" >&2; exit 1; fi
    mount -t cifs "//$server/test" /mnt -o "username=root,vers=3.1.1,$mode,mfsymlinks,nohandlecache,actimeo=0"
    mounted=1
    opts=$(findmnt -rn -M /mnt -t cifs -o OPTIONS)
    echo "$opts"
    [[ ,$opts, == *,"$mode",* ]]
    cd /mnt/mf-bench-26b186ebf6d4
    for op in stat readlink; do
        tag=$v-$mode-$op
        echo "$mode $op"
        grep '^Reads:' /proc/fs/cifs/Stats
        signal_step "$tag.ready"
        await_step "$tag.go"
        if [[ $op == stat ]]; then
            for ((j=0; j<10; ++j)); do stat --printf='' -- target; done
        else
            readlink -- l{0001..0010} | awk '$0!="target"{bad++} END {exit (bad || NR!=10)}'
        fi
        signal_step "$tag.done"
        await_step "$tag.stop"
        grep '^Reads:' /proc/fs/cifs/Stats
    done
    cd "$out"
    umount /mnt
    mounted=0
done
signal_step end
echo complete
