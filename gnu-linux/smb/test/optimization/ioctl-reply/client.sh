#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run in a fresh results directory on the CIFS client.
set -euo pipefail
export LC_ALL=C
share=//${1:?server IP}/test
version=${2:?target or parent}
phase=${3:?create, bench, trace or cleanup}
: "${PASSWD:?export PASSWD for mount.cifs}"
[[ $version == target || $version == parent ]]
case $phase in
    create|cleanup) modes=(nounix) ;;
    bench|trace) modes=(nounix posix) ;;
    *) exit 2 ;;
esac
tmp=$(mktemp -d /dev/shm/ioctl.XXXXXX)
mounted=0
finish() {
    if (( mounted )); then umount /mnt; fi
    rm -rf -- "$tmp"
}
trap finish EXIT
trap 'exit 130' INT TERM
digest=168e26d13592a70042d7c26b281bc38f484b80e50ba60781d6ecc73650f53d50

stats() {
    grep -E '^(IOCTLs:|QueryInfos:|Flushes:|[0-9]+ session )' /proc/fs/cifs/Stats
}

bench() {
    local op=$1 n=$2 cmd=$3 per=$4 prefix=$version-$mode-$1 i row
    local out=$prefix.tsv
    [[ ! -e $out ]]
    awk -v n="$n" -v s="$cmd" 'BEGIN {for (i=0; i<n; i++) print s}' > "$tmp/in"
    case $op in
        seek) printf 'Whence\tResult\nDATA\t1048576\n' > "$tmp/one" ;;
        fiemap) printf '%s:\n\t0: [0..2047]: hole\n\t1: [2048..4095]: 2048..4095\n\t2: [4096..6143]: hole\n' "$f" > "$tmp/one" ;;
    esac
    awk -v n="$n" '{a[NR]=$0} END {for (i=0;i<n;i++) for(j=1;j<=NR;j++) print a[j]}' \
        "$tmp/one" > "$tmp/expected"
    printf 'run\tcommands\tseconds\tioctls\tqueryinfos\tfailed\tflushes\n' > "$out"
    for i in {0..5}; do
        row=$prefix-$i
        stats > "$tmp/before"
        hyperfine --shell=none --runs 1 --style none --input "$tmp/in" \
            --output "$tmp/reply" --export-json "$row.json" "xfs_io -r $f"
        stats > "$tmp/after"
        cmp "$tmp/expected" "$tmp/reply"
        seconds=$(jq -er '.results | select(length==1) | .[0] |
            select(.exit_codes==[0] and (.times|length)==1) | .times[0]' "$row.json")
        echo "$row  $seconds s"
        awk -v i="$i" -v n="$n" -v t="$seconds" -v per="$per" '
            /reconnects$/ {r++; reconnects+=$1+$3}
            /^IOCTLs:/ {io[++a]=$2; fail+=$4}
            /^QueryInfos:/ {qi[++b]=$2; fail+=$4}
            /^Flushes:/ {fl[++c]=$2; fail+=$4}
            END {
                OFS="\t"
                print i,n,t,io[2]-io[1],qi[2]-qi[1],fail,fl[2]-fl[1]
                exit (r!=2 || reconnects || a!=2 || b!=2 || c!=2 ||
                      io[2]-io[1]!=per*n || fail || fl[2]!=fl[1] || t<=10)
            }' "$tmp/before" "$tmp/after" | tee -a "$out"
    done
}

uname -r
cat /proc/sys/kernel/random/boot_id
xfs_io -V
hyperfine -V
sha256sum "$(modinfo -n cifs)"
for mode in "${modes[@]}"; do
    if mountpoint -q /mnt; then echo '/mnt busy' >&2; exit 1; fi
    mount -t cifs "$share" /mnt -o "username=root,vers=3.1.1,$mode,nohandlecache,closetimeo=0"
    mounted=1
    findmnt -rn -M /mnt -t cifs -o SOURCE,TARGET,OPTIONS
    [[ $(findmnt -rn -M /mnt -t cifs -o SOURCE) == "$share" ]]
    opts=,$(findmnt -rn -M /mnt -t cifs -o OPTIONS),
    for opt in vers=3.1.1 "$mode" nohandlecache closetimeo=0; do
        [[ $opts == *",$opt,"* ]] || { echo "missing $opt"; exit 1; }
    done
    printf 'cifs ID '
    od -An -tx1 -j16 /sys/module/cifs/notes/.note.gnu.build-id | tr -d ' \n'
    echo
    if [[ $phase == create ]]; then
        [[ ! -e name ]]
        d=$(mktemp -d /mnt/ioctl-db3927.XXXXXX)
        basename "$d" > name
        head -c 3M /dev/zero | tr '\0' A | dd of="$d/ranges" conv=fsync,excl status=none
        fallocate -p -o 0 -l 1M "$d/ranges"
        fallocate -p -o 2M -l 1M "$d/ranges"
    fi
    name=$(<name)
    [[ $name =~ ^ioctl-db3927\.[A-Za-z0-9]{6}$ ]]
    f=/mnt/$name/ranges
    [[ ! -L /mnt/$name && -f $f && ! -L $f ]]
    echo "$digest  $f" | sha256sum -c -
    filefrag -v "$f"
    xfs_io -r -c 'seek -d 0' -c 'seek -h 1m' -c 'fiemap -n 8 0 3m' "$f" | tee "$tmp/check"
    grep -qx $'DATA\t1048576' "$tmp/check"
    grep -qx $'HOLE\t2097152' "$tmp/check"
    case $phase in
        bench)
            bench seek 37500 'seek -d 0' 2
            bench fiemap 135000 'fiemap -n 8 0 3m' 1
            ;;
        trace) bash trace-client.sh "$f" "$mode" ;;
        cleanup) rm -- "$f"; rmdir -- "/mnt/$name" ;;
    esac
    umount /mnt
    mounted=0
    echo "unmounted $mode"
done
echo "complete $version $phase"
