#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Dedicated, idle CIFS test client. See the case's methods.md.
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")"
source ./case.conf
share="//${1:?usage: bash client.sh SERVER_IP [smoke|target|parent] [control|boot]}/test"
version=${2:-smoke}
phase=${3:-control}
index=0
: "${PASSWD:?export PASSWD first}"
[[ $op == set || $op == query ]]
case $version in
    smoke) [[ $# -le 2 || ( $# == 3 && $phase == smoke ) ]]; phase=control ;;
    target|parent) [[ $(head -1 "results/$version-build.log") == "${!version}" ]] ;;
    *) echo 'expected smoke, target or parent' >&2; exit 2 ;;
esac
case $phase in
    control) [[ $# -le 3 ]]; runs=(0); count=10 ;;
    boot) [[ $# == 3 ]]; runs=(0 1); count=$iterations ;;
    pair)
        [[ $# == 4 && $4 =~ ^[0-9]+$ && $4 -le $pairs ]]
        index=$4; runs=("$index"); count=$iterations ;;
    *) echo 'expected control, boot or pair' >&2; exit 2 ;;
esac
[[ $count =~ ^[1-9][0-9]*$ && $((count % 2)) == 0 ]]
file=$(<name)
[[ $file =~ ^cifs-$op\.[a-zA-Z0-9]{8}$ ]]
if mountpoint -q /mnt || findmnt -rn -t cifs,smb3; then echo 'client busy' >&2; exit 1; fi
tmp=$(mktemp -d)
mounted=0
cleanup() {
    exec 9>&-
    if ((mounted)); then umount /mnt; fi
    rm -rf -- "$tmp"
}
trap cleanup EXIT
trap 'exit 130' INT TERM
build=results/$version-build.log
mod=modules/$version.ko
[[ -s $build && -s $mod ]] || { echo "run record-build.sh $version first" >&2; exit 1; }
expected=$(awk '/^cifs.ko +Build ID:/{print $4}' "$build")
[[ $(sha256sum < "$mod" | cut -d' ' -f1) == "$(awk '/\/cifs.ko$/ && length($1)==64 {print $1}' "$build")" ]]
[[ $(sha256sum < /sys/kernel/notes | cut -d' ' -f1) == "$(awk '/ vmlinux.notes$/{print $1}' "$build")" ]]
if [[ $phase == pair ]]; then
    # Always unload, even if two adjacent blocks use the same binary.
    if [[ -d /sys/module/cifs ]]; then rmmod cifs; fi
    insmod "$mod"
else
    cmp "$mod" "$(modinfo -n cifs)"
    modprobe cifs
fi
id=$(od -An -tx1 -j16 /sys/module/cifs/notes/.note.gnu.build-id | tr -d ' \n')
echo "block $phase $op $version $index"
echo "cifs $id"
[[ -n $id && $id == "$expected" ]]
uname -r
cat /proc/sys/kernel/random/boot_id /sys/devices/system/clocksource/clocksource0/current_clocksource
ip -br -4 addr show dev ens2
sha256sum /sys/kernel/notes "$mod" info.c name
hyperfine -V
env -u PASSWD gcc -O2 -Wall -Wextra -Werror -o "$tmp/info" info.c
(cd "$tmp"; sha256sum info)

snapshot() {
    grep -E '^Total Large|reconnects$| failed$|^SMBs:' /proc/fs/cifs/Stats
}

measure() (
    cd "$tmp"
    for i in "${runs[@]}"; do
        snapshot > before
        if [[ $phase == control ]]; then
            env -u PASSWD taskset -c 1 ./info "$op" "$count"
            t=-
        else
            env -u PASSWD taskset -c 1 hyperfine --shell=none --runs 1 --style none \
                --export-json run.json "./info $op $count"
        fi
        snapshot > after
        if [[ $phase != control ]]; then
            jq -c '.results[0]' run.json
            t=$(jq -er '.results | select(length==1) | .[0] |
                select(.exit_codes==[0] and (.times|length)==1) | .times[0]' run.json)
        fi
        awk -v n="$count" -v t="$t" -v op="$op" -v mode="$mode" -v i="$i" '
            {s=NR==FNR ? -1 : 1}
            /^Total Large/ {l+=s*$3; b+=s*$5; pools++; next}
            /reconnects$/ {r+=s*($1+$3); nr++; next}
            /^SMBs:/ {sm+=s*$2; ns++; next}
            / failed$/ {d[$1]+=s*$2; f+=s*$4; hits[$1]++}
            END {
                q=d["QueryInfos:"]; a=d["SetInfos:"]
                for (k in hits) {
                    if (hits[k]!=2) exit 1
                    if (k!="SetInfos:" && k!="QueryInfos:") other+=d[k]
                }
                print "sample",mode,i,n,t,a,q,d["Creates:"],d["Closes:"],d["Flushes:"],other+0,f+0,r+0,l,b,sm
                exit (pools!=2 || nr!=2 || ns!=2 || length(hits)!=14 || r || f || other ||
                      sm!=n || (op=="set" ? a!=n || q : q!=n || a) || (t!="-" && t+0<=10))
            }' before after || { cat before after; exit 1; }
        env -u PASSWD ./info query 1
    done
)

for mode in nounix posix; do
    opts=username=root,vers=3.1.1,$mode,actimeo=3600,nohandlecache,closetimeo=0,nostrictsync
    mount -t cifs "$share" /mnt -o "$opts"
    mounted=1
    findmnt -rn -M /mnt -t cifs -o SOURCE,TARGET,OPTIONS
    [[ $(findmnt -rn -M /mnt -t cifs -o SOURCE) == "$share" ]]
    active=,$(findmnt -rn -M /mnt -t cifs -o OPTIONS),
    for arg in ${opts//,/ }; do
        [[ $active == *",$arg,"* ]] || { echo "missing $arg"; exit 1; }
    done
    [[ -f /mnt/$file && ! -L /mnt/$file ]]
    if [[ $op == set ]]; then
        exec 9<>"/mnt/$file"
    else
        exec 9<"/mnt/$file"
    fi
    env -u PASSWD "$tmp/info" query 1
    measure
    exec 9>&-
    umount /mnt
    mounted=0
    echo "unmounted $mode"
done
echo "complete $phase $op $version $index"
if [[ $version == smoke ]]; then echo "PASS smoke $op"; fi
