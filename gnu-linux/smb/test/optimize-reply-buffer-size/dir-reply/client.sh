#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run on a dedicated client. Supply the target CSV as $2 on the baseline.
set -euo pipefail
export LC_ALL=C
share="//${1:?server IP required}/test"
reference=${2:-}
d=/mnt/dir-bench
if mountpoint -q /mnt || findmnt -rn -t cifs,smb3 >/dev/null; then
    echo "Need /mnt free and no SMB mounts" >&2
    exit 1
fi
query_counts() {
    awk '$1 == "QueryDirectories:" {n++; q+=$2; f+=$4}
         END {if (!n) exit 1; print q, f}' /proc/fs/cifs/Stats
}
batch() {
    local tree=$1 run=$2 n=$3 j=0 us=0 start stop q0 q1 f0 f1 stamp
    if [[ -n $reference ]]; then
        n=$(awk -F, -v m="$mode" -v t="$tree" -v r="$run" \
            '$1==m && $2==t && $3==r {print $4; k++} END {if (k!=1) exit 1}' "$reference")
        [[ $n =~ ^[1-9][0-9]*$ ]]
    fi
    read -r q0 f0 < <(query_counts)
    read -r stamp _ </proc/uptime
    start=$EPOCHREALTIME
    while :; do
        find "$d/$tree" >/dev/null
        j=$((j+1))
        if (( j >= n )); then
            stop=$EPOCHREALTIME
            us=$(( ${stop/./} - ${start/./} ))
            if [[ -n $reference ]] || (( us >= 10000000 )); then
                break
            fi
        fi
    done
    read -r q1 f1 < <(query_counts)
    printf '%s,%s,%d,%d,%d,%d,%d,%s\n' "$mode" "$tree" "$run" "$j" "$us" \
        "$((q1-q0))" "$((f1-f0))" "$stamp"
    (( us > 0 && q1 > q0 && f1 == f0 && (q1-q0) % j == 0 ))
}
printf 'mode,tree,batch,finds,elapsed_us,queries,failed,uptime_s\n'
for mode in nounix posix; do
    mount -t cifs "$share" /mnt -o "vers=3.1.1,$mode,nohandlecache,username=root"
    trap 'umount /mnt' EXIT
    opts=$(findmnt -rn -M /mnt -t cifs -o OPTIONS)
    findmnt -rn -M /mnt -t cifs -o SOURCE,TARGET,FSTYPE >&2
    cat /sys/module/cifs/srcversion >&2
    for item in vers=3.1.1 "$mode" nohandlecache; do
        [[ ,$opts, == *,"$item",* ]] || { echo "missing $item" >&2; exit 1; }
    done
    echo "mounted 3.1.1 $mode nohandlecache" >&2
    small=$(find "$d/small" | wc -l)
    large=$(find "$d/large" | wc -l)
    echo "warmup $mode $small $large" >&2
    [[ $small -eq 4001 && $large -eq 10001 ]]
    for i in {1..5}; do
        batch small "$i" 20
        batch large "$i" 300
    done
    umount /mnt
    trap - EXIT
done
