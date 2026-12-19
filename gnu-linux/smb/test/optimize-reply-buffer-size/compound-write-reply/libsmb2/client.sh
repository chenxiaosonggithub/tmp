#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Both modes use this one binary and talk directly to the same SMB share.
set -euo pipefail
export LC_ALL=C
server=${1:?server address}
version=${2:?target or parent}
phase=${3:?pilot, bench, trace or connect}
: "${PASSWD:?export PASSWD for libsmb2}"
[[ $version == target || $version == parent ]]
case $phase in
    pilot) count=2001 ;;
    bench)
        export SMB_ROUNDS=${SMB_ROUNDS-10}
        [[ $SMB_ROUNDS == 5 || $SMB_ROUNDS == 10 ]]
        count=$((1 + 180000 * (1 + SMB_ROUNDS))) ;;
    trace) count=11 ;;
    connect) count=0 ;;
    *) exit 2 ;;
esac
sha256sum client client.sh
for mode in nounix posix; do
    log=$version-$phase-$mode.log
    [[ ! -e $log ]] || { echo "$log exists" >&2; exit 1; }
    ./client "$server" "$mode" "$phase" 2>&1 | tee "$log"
    expected=absent
    if [[ $mode == posix ]]; then expected=verified; fi
    grep -Fxq "mode=$mode" "$log"
    grep -Fxq "posix_negotiate=$expected" "$log"
    if [[ $phase == connect ]]; then
        grep -Fxq 'connect-only verified' "$log"
    else
        grep -Fxq "verified $count CREATE+WRITE(1024)+CLOSE including setup posix_create=$expected" "$log"
    fi
    if [[ $phase == bench ]]; then
        awk -v rounds="$SMB_ROUNDS" '/^(sample|warmup) / {i++; if ($4<10000000000) bad=1}
             END {exit (bad || i!=rounds+1)}' "$log"
    fi
done
echo "complete $version $phase"
