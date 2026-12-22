#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
source ./common.sh
group=$1
[[ $group =~ ^(ls|direct|single|confirm|dir4)-(resume|base)$ ]]
label=${2:-$group}
[[ $label =~ ^[a-z0-9-]+$ ]]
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
queries() { awk '/QueryDirectories:/ { print $2 "," $4 }' /proc/fs/cifs/Stats; }
cached() {
    grep -E 'valid dirents, dirents: 32768 entries' /proc/fs/cifs/open_dirs |
        sed 's/.*valid dirents/valid dirents/'
}
guest_log client
/usr/bin/ls --version | head -n 1
sha256sum "$group.plan" /usr/bin/ls scan interleave
while read -r n tag modes; do
    echo "start $n $tag $modes"
    load_variant "$tag"
    mount_test
    test "$(ls -U /mnt/mf-bench | wc -l)" -eq 32768
    cached
    before=$(queries)
    [[ $before =~ ^[1-9][0-9]*,0$ ]]
    python3 -B verify.py
    if ((n == 1)); then timeout 40 ./interleave; fi
    for m in $modes; do
        test "$before" = "$(queries)"
        out="$l/$n-$tag-$m.json"
        echo "run $n $tag $m $(date -Is)"
        timeout 90 ./scan "${m%-*}" "${m#*-}" 11 > "$out"
        cat "$out"
        after=$(queries)
        echo "QueryDirectories $before -> $after"
        test "$before" = "$after"
        cached
    done
    python3 -B verify.py
    test "$before" = "$(queries)"
    python3 -B change.py
    unmount_test
    sleep .3
done <"$group.plan"
