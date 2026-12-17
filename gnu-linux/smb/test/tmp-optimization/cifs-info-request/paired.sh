#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run once per operation in the final boot on a dedicated test client.
set -euo pipefail
server=${1:?server IP}
op=${2:?set|query}
case $op in
    set) target=set; parent=query ;;
    query) target=query; parent=base ;;
    *) exit 2 ;;
esac

# Pair zero warms both versions. In pairs 1..6 each version runs first three times.
for i in {0..6}; do
    if ((i == 0 || i % 2)); then
        order=("$target" "$parent")
    else
        order=("$parent" "$target")
    fi
    for v in "${order[@]}"; do
        log=results/pair-$op-$i-$v.log
        [[ ! -e $log ]]
        for retry in {1..50}; do
            [[ ! -e /sys/module/cifs/refcnt || $(</sys/module/cifs/refcnt) == 0 ]] && break
            sleep 0.2
        done
        echo "start $op $i $v"
        bash client.sh "$server" pair "$op" "$v" "$i" > "$log" 2>&1 || { tail -25 "$log"; exit 1; }
        grep -x "complete pair $op $v $i" "$log"
        grep '^sample ' "$log"
    done
done
echo "finished $op"
