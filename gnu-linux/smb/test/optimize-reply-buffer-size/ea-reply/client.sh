#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run from the same directory as server.sh, outside the CIFS mount.
set -euo pipefail
export LC_ALL=C
share=//${1:?server IP}/test
phase=${2:-bench}
: "${PASSWD:?export PASSWD for mount.cifs}"
[[ $phase == bench || $phase == trace || $phase == control ]]
name=$(<name)
[[ $name =~ ^ea-12a89e\.[a-zA-Z0-9]{6}$ ]]
tmp=$(mktemp -d /dev/shm/ea.XXXXXX)
mounted=0
cleanup() {
    if ((mounted)); then umount /mnt; fi
    rm -rf -- "$tmp"
}
trap cleanup EXIT
trap 'exit 130' INT TERM

stats() {
    grep -E '^(Creates:|Closes:|QueryInfos:|QueryDirectories:|[0-9]+ session )' /proc/fs/cifs/Stats
}

check_output() {
    if [[ $1 == plain ]]; then
        [[ ! -s $tmp/out ]]
    else
        awk -v count="$2" '
            NR%3==1 { if ($0 !~ /^# file: attr(\/f[0-9]{4})?$/) exit 1; seen[$3]++ }
            NR%3==2 && $0!="user.bench=\"abc\"" { exit 1 }
            NR%3==0 && NF { exit 1 }
            END {
                if (NR!=6000*count || seen["attr"]!=count) exit 1
                for (i=1;i<2000;i++) if (seen[sprintf("attr/f%04d",i)]!=count) exit 1
            }' "$tmp/out"
    fi
}

bench() (
    cd "/mnt/$name"
    tree=$1
    scans=$2
    cmd=
    for ((j=0; j<scans; j++)); do cmd+=" $tree"; done
    for i in {0..5}; do
        stats > "$tmp/before"
        env -u PASSWD hyperfine --shell=none --runs 1 --style none \
            --output "$tmp/out" --export-json "$tmp/run.json" "getfattr -R -d$cmd"
        stats > "$tmp/after"
        check_output "$tree" "$scans"
        t=$(jq -er '.results | select(length==1) | .[0] |
            select(.exit_codes==[0] and (.times|length)==1) | .times[0]' "$tmp/run.json")
        awk -v mode="$mode" -v tree="$tree" -v i="$i" -v n="$scans" -v t="$t" '
            {sign=(NR==FNR ? -1 : 1)}
            /reconnects$/ {r++; reconnects+=sign*($1+$3); next}
            {num[$1]++; delta[$1]+=sign*$2; failed+=sign*$4}
            END {
                q=delta["QueryInfos:"]; c=delta["Creates:"]; x=delta["Closes:"]
                d=delta["QueryDirectories:"]
                print "sample",mode,tree,i,n,t,q,c,x,d,failed+0,reconnects+0
                for (key in num) if (num[key]!=2) exit 1
                exit (r!=2 || reconnects || length(num)!=4 || failed ||
                      q<112000 || c!=q+n || x!=c || d<n || t<=10)
            }' "$tmp/before" "$tmp/after"
        jq -c '.results[0]' "$tmp/run.json"
    done
)

uname -r
cat /proc/sys/kernel/random/boot_id
cat /sys/devices/system/clocksource/clocksource0/current_clocksource
sha256sum /sys/kernel/notes
ip -4 -br addr show dev ens2
getfattr --version
hyperfine -V
sha256sum "$(modinfo -n cifs)" client.sh server.sh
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
    case $phase in
        bench)
            bench plain 56
            bench attr 14
            ;;
        trace)
            echo "READY $mode"
            read -r -t 180
            (cd "/mnt/$name"; bash "$OLDPWD/trace-client.sh")
            echo "DONE $mode"
            read -r -t 180
            ;;
    esac
    umount /mnt
    mounted=0
    echo "unmounted $mode"
done
echo "complete $phase"
