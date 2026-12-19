#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
export LC_ALL=C
share=//${1:?server IP}/test
phase=${2:-bench}
: "${PASSWD:?export PASSWD for mount.cifs}"
[[ $phase == bench || $phase == control || $phase == trace ]]
name=$(<name)
[[ $name =~ ^qi-c8bb12\.[a-zA-Z0-9]{6}$ ]]
count=120000
tmp=$(mktemp -d /tmp/query.XXXXXX)
mounted=0
cleanup() {
    exec 9<&-
    if ((mounted)); then umount /mnt; fi
    rm -rf -- "$tmp"
}
trap cleanup EXIT
trap 'exit 130' INT TERM

stats() {
    grep -E '^(Creates:|Closes:|QueryInfos:|[0-9]+ session )' /proc/fs/cifs/Stats
}

bench() (
    cd "$tmp"
    for i in {0..5}; do
        stats > before
        env -u PASSWD hyperfine --shell=none --runs 1 --style none \
            --output ./out --export-json run.json "./query $1 $count"
        stats > after
        cat out
        t=$(jq -er '.results | select(length==1) | .[0] |
            select(.exit_codes==[0] and (.times|length)==1) | .times[0]' run.json)
        jq -c '.results[0]' run.json
        awk -v m="$mode" -v op="$1" -v i="$i" -v n="$count" -v t="$t" '
            {sign=(NR==FNR ? -1 : 1)}
            /reconnects$/ {r++; reconnects+=sign*($1+$3); next}
            {num[$1]++; delta[$1]+=sign*$2; failed+=sign*$4}
            END {
                q=delta["QueryInfos:"]; c=delta["Creates:"]; x=delta["Closes:"]
                print "sample",m,op,i,n,t,q,c,x,failed+0,reconnects+0
                for (key in num) if (num[key]!=2) exit 1
                exit (r!=2 || reconnects || length(num)!=3 || failed ||
                      q!=n || c!=n || x!=n || t<=10)
            }' before after
    done
)

uname -r
cat /proc/sys/kernel/random/boot_id
cat /sys/devices/system/clocksource/clocksource0/current_clocksource
sha256sum /sys/kernel/notes
ip -4 -br addr show dev ens2
hyperfine -V
gcc --version | head -1
env -u PASSWD gcc -std=gnu11 -O2 -Wall -Wextra -Werror -o "$tmp/query" query.c
sha256sum "$(modinfo -n cifs)" client.sh query.c server.sh
(cd "$tmp"; sha256sum query)
if findmnt -rn -t cifs; then echo 'other CIFS mount' >&2; exit 1; fi
for mode in nounix posix; do
    if mountpoint -q /mnt; then echo '/mnt busy' >&2; exit 1; fi
    mount -t cifs "$share" /mnt -o "username=root,vers=3.1.1,$mode,actimeo=3600,nohandlecache,closetimeo=0"
    mounted=1
    findmnt -rn -M /mnt -t cifs -o SOURCE,TARGET,OPTIONS
    [[ $(findmnt -rn -M /mnt -t cifs -o SOURCE) == "$share" ]]
    opts=,$(findmnt -rn -M /mnt -t cifs -o OPTIONS),
    for opt in vers=3.1.1 "$mode" actimeo=3600 nohandlecache closetimeo=0; do
        [[ $opts == *",$opt,"* ]] || { echo "missing $opt"; exit 1; }
    done
    printf 'cifs ID '
    od -An -tx1 -j16 /sys/module/cifs/notes/.note.gnu.build-id | tr -d ' \n'
    echo
    # Open the local descriptor only once, outside all timing and trace windows.
    exec 9<"/mnt/$name"
    case $phase in
        bench)
            bench fullsize
            bench basic
            ;;
        control)
            stats
            env -u PASSWD "$tmp/query" fullsize 1
            env -u PASSWD "$tmp/query" basic 1
            stats
            ;;
        trace)
            echo "READY $mode"
            read -r -t 240
            stats
            env -u PASSWD "$tmp/query" fullsize 10
            env -u PASSWD "$tmp/query" basic 10
            stats
            echo "DONE $mode"
            read -r -t 240
            ;;
    esac
    exec 9<&-
    umount /mnt
    mounted=0
    echo "unmounted $mode"
done
echo "complete $phase"
