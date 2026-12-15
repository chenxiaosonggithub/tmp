#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run from the results directory in the client guest with PASSWD set.
set -euo pipefail
export LC_ALL=C
server=${1:?server address}
version=${2:?target or parent}
phase=${3:?pilot or bench}
passes=${4:?number of 5000-file passes per run}
: "${PASSWD:?set PASSWD for mount.cifs}"
[[ $version == target || $version == parent ]]
[[ $passes =~ ^[1-9][0-9]*$ ]]
case "$phase" in
    pilot) runs=2 ;;
    bench) runs=10 ;;
    *) exit 2 ;;
esac
out=$PWD
share=//$server/test
mnt=/mnt
dir=$mnt/mf-bench-26b186ebf6d4
mounted=0
inst=
list=$(mktemp /tmp/mf-readlink.XXXXXX)
cleanup() {
    cd /
    if [[ -n $inst ]]; then rmdir "$inst"; fi
    if (( mounted )); then umount "$mnt"; fi
    rm -f -- "$list"
}
trap cleanup EXIT
trap 'exit 130' INT TERM
for ((i=0; i<passes; i++)); do printf '%s\n' l{0001..5000}; done > "$list"
[[ $(wc -l < "$list") == $((5000 * passes)) ]]
uname -r
sha256sum "$(modinfo -n cifs)"
echo "version=$version phase=$phase passes=$passes warmup=1 runs=$runs"
stats() {
    grep -E '^(Creates|Reads|Closes|QueryInfos|SMBs):' /proc/fs/cifs/Stats
}
for mode in nounix posix; do
    prefix=$out/$version-$phase-$mode
    [[ ! -e $prefix.json ]] || { echo "$prefix.json exists" >&2; exit 1; }
    if mountpoint -q "$mnt"; then echo "$mnt in use" >&2; exit 1; fi
    mount -t cifs "$share" "$mnt" -o "username=root,vers=3.1.1,$mode,mfsymlinks,nohandlecache,actimeo=0"
    mounted=1
    findmnt -rn -M "$mnt" -t cifs -o SOURCE,TARGET,OPTIONS
    [[ $(findmnt -rn -M "$mnt" -t cifs -o SOURCE) == "$share" ]]
    opts=$(findmnt -rn -M "$mnt" -t cifs -o OPTIONS)
    for required in vers=3.1.1 "$mode" mfsymlinks nohandlecache actimeo=0; do
        [[ ,$opts, == *,"$required",* ]] || { echo "Missing $required" >&2; exit 1; }
    done
    printf 'cifs build ID '
    od -An -tx1 -j16 /sys/module/cifs/notes/.note.gnu.build-id | tr -d ' \n'
    echo
    cd "$dir"
    if [[ $phase == pilot ]]; then
        trace=/sys/kernel/tracing/instances/mf-$$
        if [[ -e /sys/kernel/tracing/events/cifs/smb3_read_done/enable ]] && mkdir "$trace"; then
            inst=$trace
            echo 1 > "$inst/events/cifs/smb3_read_done/enable"
            [[ $(readlink -- l0001) == target ]]
            echo 0 > "$inst/events/cifs/smb3_read_done/enable"
            grep 'smb3_read_done:' "$inst/trace" || echo 'no read trace'
            rmdir "$inst"
            inst=
        fi
        readlink -- l{0001..5000} | awk '$0!="target"{bad++} END {exit (bad || NR!=5000)}'
        echo "verified all 5000 links ($mode)"
    fi
    stats | tee "$prefix.before"
    # Run the same 5000-argument readlink once per pass. Prepare the list outside timing.
    env -u PASSWD hyperfine --shell=none --style basic --warmup 1 --runs "$runs" \
        --export-json "$prefix.json" -n "readlink-$mode-$passes" \
        "xargs -a $list -n 5000 readlink --"
    stats | tee "$prefix.after"
    jq -e --argjson n "$runs" '.results[0] | (.times|length)==$n and (.exit_codes|length)==$n and all(.exit_codes[]; .==0)' "$prefix.json"
    jq -c '.results[0] | {command,median,mean,times,exit_codes}' "$prefix.json"
    awk -v n="$((5000 * passes * (1 + runs)))" '
        /^Reads:/ { r[++i]=$2; f+=$4 }
        END { print "Reads delta=" r[2]-r[1], "expected=" n, "failed=" f
              exit (i!=2 || r[2]-r[1]!=n || f!=0) }
    ' "$prefix.before" "$prefix.after"
    cd "$out"
    umount "$mnt"
    mounted=0
    echo "unmounted $mode"
done
echo complete
