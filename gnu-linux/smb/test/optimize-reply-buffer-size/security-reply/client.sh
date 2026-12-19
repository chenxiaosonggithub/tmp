#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run inside the client VM. The share must already be mounted.
set -euo pipefail
export LC_ALL=C

# Keep the command passed to hyperfine short enough for execve().
# One run uses one getfattr process and 2^16 identical file arguments.
if [[ ${1-} == --run ]]; then
    [[ $2 == small || $2 == large ]]
    files="$2 "
    for ((i=0; i<16; ++i)); do files+="$files"; done
    set -f
    # Intentional word splitting of the space-separated file names.
    exec getfattr --only-values -n system.smb3_acl -- $files
fi

if [[ ${1:-} != nounix && ${1:-} != posix ]] || (( $# < 2 || $# > 3 )); then
    echo "Usage: bash client.sh {nounix|posix} NEW_OUTPUT_DIR [MOUNT_POINT]" >&2
    exit 2
fi
mode=$1
out=$(realpath -m "$2")
mp=${3:-/mnt}
findmnt -M "$mp" -t cifs -n -o SOURCE,TARGET,FSTYPE
opts=$(findmnt -M "$mp" -t cifs -n -o OPTIONS)
for opt in vers=3.1.1 "$mode" nohandlecache; do
    [[ ,$opts, == *,"$opt",* ]] || { echo "Missing $opt" >&2; exit 1; }
done
mkdir -- "$out"
printf '%s\n' "$mode" > "$out/mode.txt"
uname -r
cat /sys/module/cifs/srcversion
hyperfine --version
getfattr --version
getconf ARG_MAX
tmp=$(mktemp -d)
trap 'rm -f "$tmp/one.sh" "$tmp/small" "$tmp/large"; rmdir "$tmp"' EXIT
cp -- "$0" "$tmp/one.sh"
cd "$mp/acl-bench"
exec 8<small 9<large
for f in small large; do
    getfattr --only-values -n system.smb3_acl -- "$f" >"$tmp/$f"
    bytes=$(wc -c <"$tmp/$f")
    echo "$f $bytes B"
    (cd "$tmp" && sha256sum "$f")
    case "$f:$bytes" in small:96|large:660) ;; *) exit 1 ;; esac
done
snapshot() {
    grep -E '^(Creates|Closes|QueryInfos):' /proc/fs/cifs/Stats | tee "$out/$1.stats"
}
for f in small large; do
    echo "BEGIN $f $(date -Is)"
    snapshot "$f.before"
    hyperfine --shell=none --warmup 1 --runs 5 --style basic \
        --export-json "$out/$f.json" -n "$f" "bash $tmp/one.sh --run $f"
    snapshot "$f.after"
    jq -e '.results[0] | (.times|length)==5 and all(.exit_codes[]; .==0)' "$out/$f.json"
    echo "END $f $(date -Is)"
done
exec 8<&- 9<&-
jq -s '{results:map(.results[])}' "$out/small.json" "$out/large.json" > "$out/time.json"
jq '.results[] | {command,median,mean,min,max,times}' "$out/time.json"
