#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
export LC_ALL=C
ip=$1 tag=$2 caseid=$3 count=$4 runs=$5
: "$PASSWD"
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
kind=cifs
program=query
case $caseid in
    5|6|9) kind=compound; program=compound ;;
    10|11) program=vfs ;;
    12) opts+=,cache=none,compress,wsize=4194304; program=compress ;;
    13) opts+=,nomapposix,noserverino,cache=none,rsize=4194304; share=test3; kind=stream; program=vfs ;;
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
sha256sum "$program.c" measure.py client.sh "$tmp/$program"
for mode in nounix posix; do
    mount -t cifs "//$ip/$share" /mnt -o "$opts,$mode"
    mounted=1
    findmnt -rn -M /mnt -t cifs -o SOURCE,TARGET,OPTIONS
    got=$(findmnt -rn -M /mnt -t cifs -o OPTIONS)
    [[ ,$got, = *,$mode,* && ,$got, = *,vers=3.1.1,* ]]
    if [[ $caseid == 12 ]]; then grep -i 'Compression: enabled' /proc/fs/cifs/DebugData; fi
    echo "MODE $mode"
    env -u PASSWD python3 -u measure.py "$caseid" "$count" "$runs" "$tmp"
    umount /mnt
    mounted=0
    sleep .3
done
echo "PASS $tag $caseid"
