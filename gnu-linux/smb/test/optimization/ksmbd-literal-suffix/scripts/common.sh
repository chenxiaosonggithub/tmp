#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Only for the dedicated, idle test guests.
set -euo pipefail
export LC_ALL=C
test "$(id -un)@$(hostname)" = root@gnu
findmnt -M /tmp/9p -t 9p >/dev/null
[[ $PWD == /tmp/9p/smb-dir.* ]]
server=${SMB_SERVER:-192.168.53.107}
load_variant() {
    local tag=$1 mod dep v
    if [[ $tag == server-* ]]; then
        mod=ksmbd
        findmnt -T /tmp/s_test -t tmpfs >/dev/null
        systemctl stop ksmbd
    else
        mod=cifs
        if grep -Eq "^[^ ]+ [^ ]+ (cifs|smb3) " /proc/self/mounts; then return 1; fi
    fi
    [[ ! -d /sys/module/$mod ]] || rmmod "$mod"
    for dep in $(modinfo -F depends "./$tag.ko" | tr ',' ' '); do modprobe "$dep"; done
    insmod "./$tag.ko"
    if [[ $mod == ksmbd ]]; then
        systemctl start ksmbd
        for ((i=0;i<100;i++)); do
            if ss -lntH 'sport = :445' | grep -q .; then break; fi
            sleep .05
        done
        systemctl is-active --quiet ksmbd
        ss -lntH 'sport = :445' | grep -q .
    fi
    v=$(cat /sys/module/$mod/srcversion)
    [[ -n $v && $v == "$(modinfo -F srcversion "./$tag.ko")" ]]
    printf '%s %s %s ' "$(date -Is)" "$tag" "$v"
    sha256sum "$tag.ko"
}
mount_test() {
    : "${PASSWD:?Set PASSWD for the test share}"
    if mountpoint -q /mnt; then return 1; fi
    mount -t cifs "//$server/test" /mnt -o vers=3.1.1,username=root,nosharesock,cache=none
    mounted=1
    findmnt -M /mnt -t cifs -n -o SOURCE,FSTYPE,OPTIONS
    ls /mnt >/dev/null
}
unmount_test() {
    umount /mnt
    mounted=0
}
guest_log() {
    printf '%s %s %s CPUs\n' "$(date -Is)" "$(uname -r)" "$(nproc)"
    ip -br a show ens2
    if [[ $1 == server ]]; then
        findmnt -T /tmp/s_test -t tmpfs
        sha256sum /usr/local/etc/ksmbd/ksmbd.conf
    fi
}
