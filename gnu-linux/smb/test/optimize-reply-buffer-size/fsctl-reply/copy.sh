#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# bash copy.sh //server/test nounix|posix pilot|LOOPS NEW_RESULT_DIR INPUT_FILE
# Supply PASSWD in the environment or enter the SMB password at mount time.
set -euo pipefail
export LC_ALL=C
share=$1 mode=$2 loops=$3
[[ $mode == nounix || $mode == posix ]]
[[ $loops == pilot || $loops =~ ^[1-9][0-9]*$ ]]
mkdir "$4"
out=$(realpath "$4")
input=$(realpath "$5")
[[ $(stat -c %s "$input") == 4096000 ]]
if mountpoint -q /mnt; then echo '/mnt is busy' >&2; exit 1; fi
d=
cleanup() {
    cd /
    if [[ $d == /mnt/copy.?????? ]]; then rm -- "$d/src" "$d/dst" || :; rmdir "$d"; fi
    umount /mnt
    echo UNMOUNTED
}
mount -t cifs "$share" /mnt -o "username=root,vers=3.1.1,$mode,nohandlecache"
trap cleanup EXIT
unset PASSWD
findmnt -rn -M /mnt -t cifs -o SOURCE,TARGET,FSTYPE,OPTIONS | tee "$out/mount.txt"
[[ $(findmnt -rn -M /mnt -t cifs -o SOURCE) == "$share" ]]
opts=,$(findmnt -rn -M /mnt -t cifs -o OPTIONS),
for flag in vers=3.1.1 "$mode" nohandlecache; do
    [[ $opts == *",$flag,"* ]] || { echo "Missing $flag" >&2; exit 1; }
done
d=$(mktemp -d /mnt/copy.XXXXXX)
cd "$d"
dd if="$input" of=src bs=4096 count=1000 conv=fsync status=none
cmp "$input" src
sha256sum src | tee "$out/source.sha256"
args=$(awk 'BEGIN {
    for (i = 0; i < 1000; ++i)
        printf " -c \"copy_range -s %d -d %d -l 4096 src\"", i*4096, i*4096
}')
prepare='dd if=/dev/zero of=dst bs=4096 count=1000 conv=fsync status=none'
stats() {
    cat /proc/fs/cifs/Stats > "$out/$1.stats"
    awk '/^IOCTLs:/ {n++; print} END {exit n!=1}' "$out/$1.stats"
}
stats before
if [[ $loops == pilot ]]; then
    loops=2
    runs=1
    bash -c "$prepare"
    t0=$EPOCHREALTIME
    bash -c "for ((i=0; i<$loops; ++i)); do xfs_io $args dst || exit 1; done"
    awk -v a="$t0" -v b="$EPOCHREALTIME" 'BEGIN {printf "pilot_s=%.5f\n", b-a}'
else
    runs=6
    export out
    hyperfine --shell=bash --warmup 1 --runs 5 --style basic \
        --prepare "$prepare" \
        --conclude 'cmp src dst && echo PASS >> "$out/checks"' \
        --export-json "$out/time.json" -n copy_file_range \
        "for ((i=0; i<$loops; ++i)); do xfs_io $args dst || exit 1; done"
    jq -e '.results[0] | {command,median,mean,min,max,stddev,times,exit_codes}' "$out/time.json"
    jq -e '.results[0] | (.times | length == 5) and all(.exit_codes[]; . == 0)' "$out/time.json" >/dev/null
    [[ $(grep -cx PASS "$out/checks") -ge 5 ]]
fi
stats after
read -r before fail0 < <(awk '/^IOCTLs:/ {print $2,$4}' "$out/before.stats")
read -r after fail1 < <(awk '/^IOCTLs:/ {print $2,$4}' "$out/after.stats")
expected=$((2 * 1000 * loops * runs))
echo "loops=$loops calls_per_run=$((1000*loops)) ioctl_delta=$((after-before)) expected=$expected failed_delta=$((fail1-fail0))" | tee "$out/ioctls.txt"
cmp src dst
echo 'cmp PASS'
(( after-before == expected && fail1 == fail0 ))
