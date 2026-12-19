#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
export LC_ALL=C
op=$1 tag=$2 n=$3
ip=${4:-}
[[ $(id -un)@$(hostname) == root@gnu && $tag =~ ^(target|parent)$ ]]
[[ $n =~ ^([1-9]|1[0-6])$ && -d results ]]
root=/tmp/s_test
uuid=a2eafaca-8d09-4c86-8bce-7b13a088c48c
cfg=/usr/local/etc/ksmbd/ksmbd.conf
case $op in
create|reuse)
    if systemctl is-active -q ksmbd || mountpoint -q "$root"; then exit 1; fi
    [[ ! -L $root ]]
    mkdir -p "$root"
    grep -A10 '^\[test\]' "$cfg" | grep -Eq '^[[:space:]]*path[[:space:]]*=[[:space:]]*/tmp/s_test[[:space:]]*$'
    mount -t ext4 -U "$uuid" "$root"
    python3 -Bu server.py "$tag" "$op"
    systemctl start ksmbd
    systemctl is-active ksmbd
    python3 -Bu server.py "$tag" record ;;
init)
    bash run.sh "$ip" "$tag" init ;;
time)
    if [[ $n = 13 || $n = 15 ]]; then
        bash run.sh "$ip" "$tag" switch
    fi
    bash run.sh "$ip" "$tag" test "$n"
    echo "PASS $n $tag" > "results/$tag-complete" ;;
trace)
    python3 -Bu probe.py "$ip" "$tag" "$n" ;;
restore)
    bash run.sh "$ip" "$tag" restore
    if mountpoint -q /mnt || findmnt -rn -t cifs,smb3; then exit 1; fi ;;
stop|cleanup)
    for i in {1..50}; do
        grep -Eq '^clients:[[:space:]]+0$' /proc/fs/ksmbd/server && break
        sleep .2
    done
    python3 -Bu server.py "$tag" "$op" ;;
*) exit 2 ;;
esac
