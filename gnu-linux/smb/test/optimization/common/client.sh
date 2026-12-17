#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")"
source ./case.conf
ip=${1:?usage: bash client.sh SERVER_IP TAG [smoke|probe [COUNT]|test]}
tag=${2:-smoke}
phase=${3:-smoke}
: "${PASSWD:?export PASSWD for mount.cifs}"
[[ $tag =~ ^(smoke|target|parent)$ ]]
case $phase in
    smoke) [[ $# -le 3 ]]; count=4; runs=0 ;;
    probe) [[ $# -le 4 ]]; count=${4:-4}; runs=0 ;;
    test) [[ $tag != smoke && $# -eq 3 ]]; count=$iterations; runs=3 ;;
    *) echo "Expected smoke, probe or test" >&2; exit 2 ;;
esac
[[ $count =~ ^[1-9][0-9]*$ ]]
if [[ $tag != smoke ]]; then
    [[ $(head -n1 "results/$tag-build.log") == "${!tag}" ]]
fi
build=results/$tag-build.log
uname -r
cat /proc/sys/kernel/random/boot_id
ip -br -4 addr show dev ens2
sha256sum /sys/kernel/notes
[[ $(sha256sum < /sys/kernel/notes|cut -d' ' -f1) = "$(awk '/ vmlinux.notes$/{print $1}' "$build")" ]]
if mountpoint -q /mnt || findmnt -rn -t cifs,smb3; then exit 1; fi
tmp=$(mktemp -d)
mounted=0
cleanup() {
    if (( mounted )); then umount /mnt; fi
    rm -rf -- "$tmp"
}
trap cleanup EXIT
trap 'exit 130' INT TERM
opts=vers=3.1.1,username=root,actimeo=3600,nohandlecache,closetimeo=0,nosharesock
share=test
case $caseid in
    12) opts+=,cache=none,compress,wsize=4194304 ;;
    13) opts+=,nomapposix,noserverino,cache=none,rsize=4194304; share=test3 ;;
esac
if [[ -d /sys/module/cifs ]]; then
    for i in {1..30}; do
        [[ $(cat /sys/module/cifs/refcnt) == 0 ]] && break
        sleep .1
    done
    rmmod cifs
fi
modprobe cifs
expected=$(awk '/^cifs.ko +Build ID:/{print $4}' "$build")
if [[ $kind != cifs ]]; then
    rmmod cifs
    insmod "modules/$kind.ko"
    expected=$(awk '/Build ID:/{print $3}' "results/$kind-module.log")
fi
id=$(od -An -tx1 -j16 /sys/module/cifs/notes/.note.gnu.build-id|tr -d ' \n')
echo "cifs $id $kind"
[[ -n $id && $id == "$expected" ]]
env -u PASSWD gcc -O2 -Wall -Wextra -Werror -o "$tmp/$program" "$program.c"
sha256sum case.conf "$program.c" measure.py client.sh "$tmp/$program"
for mode in nounix posix; do
    mount -t cifs "//$ip/$share" /mnt -o "$opts,$mode"
    mounted=1
    findmnt -rn -M /mnt -t cifs -o SOURCE,TARGET,OPTIONS
    got=$(findmnt -rn -M /mnt -t cifs -o OPTIONS)
    [[ ,$got, = *,$mode,* && ,$got, = *,vers=3.1.1,* ]]
    if [[ $caseid == 12 ]]; then grep -i 'Compression: enabled' /proc/fs/cifs/DebugData; fi
    echo "MODE $mode"
    if [[ -n ${STREAM_TRACE:-} ]]; then
        [[ $phase == smoke && $kind == stream ]]
        echo 1 > "$STREAM_TRACE/events/cifs/smb3_read_enter/enable"
        echo 1 > "$STREAM_TRACE/tracing_on"
    fi
    env -u PASSWD python3 -u measure.py "$caseid" "$count" "$runs" "$tmp" "$phase"
    if [[ -n ${STREAM_TRACE:-} ]]; then echo 0 > "$STREAM_TRACE/tracing_on"; fi
    umount /mnt
    mounted=0
    sleep .3
done
echo "PASS $tag $caseid"
