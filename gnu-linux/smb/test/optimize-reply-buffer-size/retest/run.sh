#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Dedicated CIFS guest only. Load the private test module for selected cases.
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")"
ip=${1:?server IPv4} tag=${2:?target or parent} op=${3:?init, pilot, test, switch, restore}
[[ $tag == target || $tag == parent ]]
[[ $EUID = 0 && -d results ]]
if mountpoint -q /mnt || findmnt -rn -t cifs,smb3; then exit 1; fi
case $op in
    init)
        modprobe cifs
        mkdir /tmp/series
        for p in query compound fixed extra; do
            env -u PASSWD gcc -O2 -Wall -Wextra -Werror -o "/tmp/series/$p" "$p.c"
        done
        sha256sum /tmp/series/{compound,extra,fixed,query} | tee "results/$tag-bin.sha256"
        ;;
    switch|restore)
        for i in {1..50}; do
            [[ $(cat /sys/module/cifs/refcnt) == 0 ]] && break
            sleep .1
        done
        rmmod cifs
        if [[ $op == switch ]]; then
            insmod modules/compound.ko
        else
            modprobe cifs
            sha256sum --check "results/$tag-bin.sha256"
            rm -- /tmp/series/{compound,extra,fixed,query}
            rmdir /tmp/series
        fi
        ;;
    test|pilot)
        : "${PASSWD:?export PASSWD for mount.cifs}"
        n=${4:?pair 1..16}
        [[ $n =~ ^([1-9]|1[0-6])$ ]]
        if [[ $n == 6 ]]; then
            [[ $op == test ]]
            python3 -Bu direct.py "$ip" "$tag"
        else
            python3 -Bu client.py "$ip" "$tag" "$op" "$n"
        fi ;;
    *) exit 2 ;;
esac
