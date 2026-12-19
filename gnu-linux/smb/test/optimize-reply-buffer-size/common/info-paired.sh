#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run on the dedicated client after the parent boot test.
set -euo pipefail
cd "$(dirname "$0")"
source ./case.conf
[[ $# == 1 ]] || { echo 'usage: bash paired.sh SERVER_IP' >&2; exit 2; }
server=$1
[[ $pairs =~ ^[1-9][0-9]*$ ]]
for v in target parent; do
    [[ $(head -1 "results/$v-build.log") == "${!v}" ]]
    [[ -f modules/$v.ko ]]
    grep -qx "complete boot $op $v 0" "results/$v-$op-boot.log"
done
[[ $(sed -n '4p' "results/parent-$op-boot.log") == "$(< /proc/sys/kernel/random/boot_id)" ]]
# The same kernel and ksmbd must be used with both CIFS modules.
common_hashes() {
    awk 'length($1)==64 && $2 !~ /\/cifs\.ko$/ {print $1, $2}' "$1"
}
diff -u <(common_hashes results/target-build.log) <(common_hashes results/parent-build.log)

# Pair zero warms both versions. Alternate which version runs first.
for ((i=0; i<=pairs; i++)); do
    if ((i == 0 || i % 2)); then
        order=(target parent)
    else
        order=(parent target)
    fi
    for v in "${order[@]}"; do
        log=results/pair-$op-$i-$v.log
        [[ ! -e $log ]] || { echo "$log exists" >&2; exit 1; }
        for retry in {1..50}; do
            [[ ! -e /sys/module/cifs/refcnt || $(</sys/module/cifs/refcnt) == 0 ]] && break
            sleep 0.2
        done
        echo "start $op $i $v"
        bash client.sh "$server" "$v" pair "$i" > "$log" 2>&1 || { tail -25 "$log"; exit 1; }
        grep -x "complete pair $op $v $i" "$log"
        grep '^sample ' "$log"
    done
done
echo "finished $op"
