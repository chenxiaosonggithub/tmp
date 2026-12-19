#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
source ./common.sh
role=$1
label=$2
rounds=$3
seconds=$4
profile=$5
[[ $label =~ ^[a-z0-9-]+$ && $rounds =~ ^[1-9][0-9]*$ ]]
[[ $role == server || $role == client ]]
[[ $profile == main || $profile == checks || $profile == control || $profile == full || $profile == same ]]
if [[ $role == client ]]; then
    : "${PASSWD:?test share password}"
    if mountpoint -q /mnt; then exit 1; fi
fi
l=logs/$label
mkdir -p "$l/sync"
mkdir "$l/sync/$role"
exec >"$l/$role.log" 2>&1
trap 'rc=$?; echo exit=$rc; if ((rc)); then touch "$l/sync/failed"; fi' EXIT
await_file() {
    for ((i=0;i<1800;i++)); do
        if [[ -f $l/sync/failed ]]; then return 1; fi
        if [[ -f $l/sync/$1 ]]; then return 0; fi
        sleep .05
    done
    echo "timeout $1"
    return 1
}
bench() {
    echo "$key $1 $2 $3"
    timeout 40 ./query "$server" "$2" "$3" "$seconds" 65536 >"$l/$key-$1.json"
    cat "$l/$key-$1.json"
}
guest_log "$role"
export PYTHONDONTWRITEBYTECODE=1 PYTHONUTF8=1
for ((n=1;n<=rounds;n++)); do
    if ((n%2)); then order=(server-suffix server-base); else order=(server-base server-suffix); fi
    if [[ $profile == same ]]; then
        if ((n%2)); then order=(server-repeat server-base); else order=(server-base server-repeat); fi
    fi
    for tag in "${order[@]}"; do
        key=$n-$tag
        echo "$n $tag"
        if [[ $role == server ]]; then
            load_variant "${tag/repeat/base}"
            touch "$l/sync/$key.ready"
            await_file "$key.done"
            sleep .3
        else
            await_file "$key.ready"
            if [[ $profile == checks ]]; then
                python3 verify.py "$l/$key" "$server"
            fi
            if [[ $profile == control ]]; then
                bench short short '*.pdf'
                bench wildcard docs '*.p?f'
                bench all docs '*'
                bench frequent docs '*.txt'
            elif [[ $profile == full || $profile == same ]]; then
                bench all docs '*'
            else
                bench pdf docs '*.pdf'
            fi
            touch "$l/sync/$key.done"
        fi
    done
done
