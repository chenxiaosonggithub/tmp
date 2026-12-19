#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# On a dedicated test server only. Call start, client, finish for each i.
set -euo pipefail
export LC_ALL=C
order=(target parent target parent parent target parent target target parent)
i=${2:?block 0..9}
[[ $i =~ ^[0-9]$ ]]
v=${order[i]}
prefix=results/pair-$i-$v
stats=/proc/fs/ksmbd/server

idle() {
    systemctl is-active --quiet ksmbd
    grep -Eq '^clients:[[:space:]]+0$' "$stats"
    grep -Eq '^open_files:[[:space:]]+0$' "$stats"
    findmnt -rn -M /tmp/s_test -t ext4 >/dev/null
}

counts() {
    awk -v when="$1" '{n[$1]=$2}
        END {print when,n["SMB2_QUERY_INFO:"],n["SMB2_CREATE:"],n["SMB2_CLOSE:"],
             n["success:"],n["warning:"],n["error:"],n["other:"]}' "$stats"
}

case ${1:-} in
    start)
        mod=${3:?module directory}/$v.ko
        expected=$(awk '/\/ksmbd.ko$/ && length($1)==64 {print $1}' "results/$v-build.log")
        digest=$(sha256sum "$mod" | cut -d' ' -f1)
        [[ $expected == "$digest" && ! -e $prefix-server.log ]]
        idle
        systemctl stop ksmbd
        if [[ -d /sys/module/ksmbd ]]; then rmmod ksmbd; fi
        insmod "$mod"
        systemctl start ksmbd
        idle
        id=$(od -An -tx1 -j16 /sys/module/ksmbd/notes/.note.gnu.build-id | tr -d ' \n')
        [[ $id == "$(awk '/^x86_64-build\/.*\/ksmbd.ko$/{getline; print $3}' "results/$v-build.log")" ]]
        {
            echo "boot $(cat /proc/sys/kernel/random/boot_id)"
            echo "ksmbd $id"
            echo "sha256 $digest"
            echo "config $(sha256sum /usr/local/etc/ksmbd/ksmbd.conf | cut -d' ' -f1)"
            stat -c 'file %i %s' "/tmp/s_test/$(head -1 names)"
            counts before
        } | tee "$prefix-server.log"
        echo "READY $i $v"
        ;;
    client)
        [[ ! -e $prefix-client.log ]]
        bash single.sh "${3:?server IP}" bench > "$prefix-client.log" 2>&1
        grep '^bench ' "$prefix-client.log"
        echo "DONE $i $v"
        ;;
    finish)
        idle
        grep -qx 'complete bench' "$prefix-client.log"
        grep -qx 'before 0 0 0 0 0 0 0' "$prefix-server.log"
        counts after | tee -a "$prefix-server.log"
        echo "CLOSED $i $v"
        ;;
    *) echo 'usage: bash paired.sh start|client|finish INDEX [MODULE_DIR|SERVER_IP]' >&2; exit 2 ;;
esac
