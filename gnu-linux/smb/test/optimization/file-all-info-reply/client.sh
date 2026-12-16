#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
export LC_ALL=C
share=//${1:?server IP}/test
phase=${2:-bench}
: "${PASSWD:?export PASSWD for mount.cifs}"
[[ $phase == bench || $phase == control || $phase == trace ]]
count=200000
last=3
if [[ ${3:-} == single && $phase == bench ]]; then last=0; fi
mapfile -t files < names
lengths=(64 134 135 200)
[[ ${#files[@]} == 4 ]]
for i in "${!files[@]}"; do
    name=${files[i]}
    [[ $name =~ ^cbe784-[0-9]+[a-zA-Z0-9]{6}$ && ${#name} == "${lengths[i]}" ]]
done
tmp=$(mktemp -d /tmp/file-all-info.XXXXXX)
mounted=0
close_files() {
    exec 9<&- 8<&- 7<&- 6<&-
}
cleanup() {
    close_files
    if ((mounted)); then umount /mnt; fi
    rm -rf -- "$tmp"
}
trap cleanup EXIT
trap 'exit 130' INT TERM

stats() {
    grep -E '^(Creates:|Closes:|QueryInfos:|[0-9]+ session )' /proc/fs/cifs/Stats
}

check_stats() {
    awk -v len="$len" -v phase="$phase" -v m="$mode" -v i="$1" -v n="$2" -v t="$3" '
        {sign=(NR==FNR ? -1 : 1)}
        /reconnects$/ {r++; reconnects+=sign*($1+$3); next}
        {num[$1]++; delta[$1]+=sign*$2; failed+=sign*$4}
        END {
            q=delta["QueryInfos:"]; c=delta["Creates:"]; x=delta["Closes:"]
            if (phase=="trace") print phase,m,i,n,t,q,c,x,failed+0,reconnects+0
            else print phase,m,len,i,n,t,q,c,x,failed+0,reconnects+0
            for (key in num) if (num[key]!=2) exit 1
            exit (r!=2 || reconnects || length(num)!=3 || failed ||
                  q!=n || c || x || (phase=="bench" && t<=10))
        }' before after
}

run_queries() (
    cd "$tmp"
    case $phase in
        bench)
            for ((i=0; i<=last; i++)); do
                stats > before
                env -u PASSWD taskset -c 1 hyperfine --shell=none --runs 1 --style none \
                    --output ./out --export-json run.json "./query $count"
                stats > after
                cat out
                t=$(jq -er '.results | select(length==1) | .[0] |
                    select(.exit_codes==[0] and (.times|length)==1) | .times[0]' run.json)
                jq -c '.results[0]' run.json
                check_stats "$i" "$count" "$t"
            done
            ;;
        control)
            stats > before
            env -u PASSWD taskset -c 1 ./query 1
            stats > after
            check_stats 0 1 -
            ;;
        trace)
            echo "READY $mode"
            read -r -t 240
            stats > before
            for fd in 9 8 7 6; do
                echo "length ${lengths[9-fd]}"
                env -u PASSWD taskset -c 1 ./query 10 9<&"$fd"
            done
            stats > after
            check_stats 0 40 -
            echo "DONE $mode"
            read -r -t 240
            ;;
    esac
)

uname -r
cat /proc/sys/kernel/random/boot_id
cat /sys/devices/system/clocksource/clocksource0/current_clocksource
sha256sum /sys/kernel/notes
ip -4 -br addr show dev ens2
hyperfine -V
gcc --version | head -1
env -u PASSWD gcc -std=gnu11 -O2 -Wall -Wextra -Werror -o "$tmp/query" query.c
sha256sum "$(modinfo -n cifs)" client.sh query.c server.sh names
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
    if [[ $phase == trace ]]; then
        len=all
        exec 9<"/mnt/${files[0]}" 8<"/mnt/${files[1]}" 7<"/mnt/${files[2]}" 6<"/mnt/${files[3]}"
        run_queries
        close_files
    else
        for idx in 0 3; do
            len=${lengths[idx]}
            exec 9<"/mnt/${files[idx]}"
            run_queries
            close_files
        done
    fi
    umount /mnt
    mounted=0
    echo "unmounted $mode"
done
echo "complete $phase"
