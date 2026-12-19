#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
source ./common.sh
label=$1
rounds=$2
seconds=$3
size=$4
[[ $label =~ ^[a-z0-9-]+$ && $rounds =~ ^[1-9][0-9]*$ ]]
l=logs/$label
mkdir "$l"
exec >"$l/client.log" 2>&1
mounted=0
cleanup_client() {
    local rc=$?
    set +e
    if ((mounted)); then umount /mnt; fi
    echo "exit=$rc"
}
trap cleanup_client EXIT
guest_log client
queries() { awk '/QueryDirectories:/ { print $2 "," $4 }' /proc/fs/cifs/Stats; }
for ((n=1;n<=rounds;n++)); do
    if ((n%2)); then order=(client-resume client-base); else order=(client-base client-resume); fi
    for tag in "${order[@]}"; do
        echo "$n $tag"
        load_variant "$tag"
        mount_test
        test "$(ls -U /mnt/cached | wc -l)" -eq 32768
        grep -E 'valid dirents, dirents: 32768 entries' /proc/fs/cifs/open_dirs | sed 's/.*valid dirents/valid dirents/'
        before=$(queries)
        [[ $before =~ ^[1-9][0-9]*,0$ ]]
        out="$l/$n-$tag.json"
        if [[ $size == ls ]]; then
            timeout 120 python3 -B ls.py "$seconds" > "$out"
        else
            timeout 120 ./getdents "$size" "$seconds" > "$out"
        fi
        after=$(queries)
        cat "$out"
        echo "QueryDirectories $before -> $after"
        [[ $before == "$after" ]]
        if [[ $size == ls ]]; then python3 -B change.py; fi
        unmount_test
        sleep .25
    done
done
