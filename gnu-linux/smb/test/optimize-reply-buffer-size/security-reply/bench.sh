#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run once per VM pair and kernel version. The client mount is temporary.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
usage() {
    cat >&2 <<'USAGE'
Server, after starting ksmbd:
    bash bench.sh server
Client, with an unused /mnt and a fresh results root:
    bash bench.sh client {nounix|posix} {target|parent} RESULTS_ROOT [SERVER_IP]
After all four runs:
    bash bench.sh compare RESULTS_ROOT >summary.json 2>counts.txt
USAGE
    exit 2
}
case ${1-} in
    server) exec bash "$here/server.sh" ;;
    compare) shift; exec bash "$here/compare.sh" "$@" ;;
    client) shift ;;
    *) usage ;;
esac

(( $# == 3 || $# == 4 )) || usage
mode=$1
version=$2
case $mode in nounix|posix) ;; *) usage ;; esac
case $version in parent|target) ;; *) usage ;; esac
root=$(realpath -m "$3")
server_ip=${4:-192.168.53.107}
out=$root/$mode/$version
if [[ -e $out || $root = /mnt || $root = /mnt/* ]] || mountpoint -q /mnt; then
    echo "Choose a new output directory outside /mnt and an unused /mnt" >&2
    exit 1
fi
mkdir -p -- "$root/$mode"
work=$(mktemp -d)
mounted=0
cleanup() {
    local rc=$?
    if (( mounted )); then umount /mnt || rc=1; fi
    if (( rc == 0 )); then
        rmdir -- "$work"
    else
        echo "See $work for partial logs" >&2
    fi
    exit "$rc"
}
trap cleanup EXIT
# mount.cifs prompts for the password. No password is written to the logs.
mount -t cifs "//$server_ip/test" /mnt -o "vers=3.1.1,$mode,nohandlecache,username=root"
mounted=1
opts=$(findmnt -M /mnt -t cifs -n -o OPTIONS)
for option in vers=3.1.1 "$mode" nohandlecache; do
    [[ ,$opts, == *,"$option",* ]] || { echo "Missing $option" >&2; exit 1; }
done
bash "$here/pilot.sh" >"$work/pilot.log" 2>&1
bash "$here/client.sh" "$mode" "$work/data" /mnt >"$work/run.log" 2>&1
mv -- "$work/pilot.log" "$work/data/pilot.log"
mv -- "$work/run.log" "$work/data/run.log"
mv -T -- "$work/data" "$out"
jq '.results[] | {command, median, mean, times}' "$out/time.json"
