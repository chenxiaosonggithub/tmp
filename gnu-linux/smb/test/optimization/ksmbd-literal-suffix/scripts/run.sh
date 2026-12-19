#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
source ./common.sh
role=$1
label=$2
[[ $role == server || $role == client ]]
[[ $label == tmpfs || $label == ext4 || $label == smoke || $label == pincheck || $label == pinned || $label == pinmore ]]
binary=./query
if [[ $label == pin* ]]; then binary=./query-pin; fi
if [[ $role == client ]]; then
    : "${PASSWD:?test password}"
    if mountpoint -q /mnt; then exit 1; fi
fi
l=logs/$label
mkdir -p "$l/sync"
mkdir "$l/sync/$role"
exec >"$l/$role.log" 2>&1
trap 'rc=$?; echo exit=$rc; if ((rc)); then touch "$l/sync/failed"; fi' EXIT
await_file() {
    for ((i=0;i<2400;i++)); do
        if [[ -f $l/sync/failed ]]; then return 1; fi
        if [[ -f $l/sync/$key.$1 ]]; then return 0; fi
        sleep .05
    done
    echo "timeout $key $1"
    return 1
}
cpu() {
    read -r cpu_row </proc/stat
    echo "$1 $key $cpu_row"
}
bench() {
    local -a command=("$binary" "$server" mf-bench "$2" "$3" 65536)
    if [[ $label == pin* ]]; then
        export READY="$l/sync/$key.conn" PINNED="$l/sync/$key.pinned"
        command=(taskset -c 2 "${command[@]}")
    fi
    timeout 60 "${command[@]}" >"$l/$key-$1.json"
    cat "$l/$key-$1.json"
}
guest_log "$role"
sha256sum "$label.plan" "$binary"
export PYTHONDONTWRITEBYTECODE=1 PYTHONUTF8=1
while read -r group n tag scans pdf check; do
    key=$group-$n-$tag
    echo "sample $key"
    if [[ $role == server ]]; then
        load_variant "server-${tag/repeat/base}"
        if [[ $label == ext4 ]]; then
            findmnt -T /tmp/s_test/mf-bench -t ext4
        else
            findmnt -T /tmp/s_test/mf-bench -t tmpfs
        fi
        touch "$l/sync/$key.ready"
        await_file start
        if [[ $label == pin* ]]; then
            await_file conn
            test "$(ss -Hnt state established 'sport = :445' | wc -l)" -eq 1
            pid=$(ps -e -o pid=,comm= | awk '$2 ~ /^ksmbd:/ {print $1}')
            [[ $pid =~ ^[0-9]+$ ]]
            taskset -pc 2 "$pid"
            grep -E '^Cpus_allowed_list:[[:space:]]+2$' "/proc/$pid/status"
            touch "$l/sync/$key.pinned"
        fi
        cpu before
        await_file stop
        cpu after
        await_file done
        sleep .25
    else
        await_file ready
        if ((check)); then python3 verify.py "$l/$key" "$server"; fi
        touch "$l/sync/$key.start"
        cpu before
        bench all '*' "$scans"
        cpu after
        touch "$l/sync/$key.stop"
        if ((pdf)); then bench pdf '*.pdf' "$pdf"; fi
        touch "$l/sync/$key.done"
    fi
done <"$label.plan"
