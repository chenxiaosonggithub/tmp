#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run from the kernel source root after the build returns.
set -euo pipefail
export LC_ALL=C
tag=${1:?usage: record-build.sh smoke | target|parent LOG RC}
work=$(cd "$(dirname "$0")" && pwd -P)
source "$work/case.conf"
out=$work/results/$tag-build.log
case $tag in
    smoke)
        [[ $# == 1 ]] ;;
    target|parent)
        [[ $# == 3 ]]
        log=$2 rc=$3
        [[ $rc == 0 && $(git rev-parse HEAD) == "${!tag}" ]]
        [[ $(git rev-parse --verify "$target^1") == "$parent" ]]
        if grep -Ei 'fail!|error:|\*\*\*' "$log"; then exit 1; fi
        for mark in 'configuration written|No change to' 'bzImage is ready' 'MODPOST|LD .*cifs.ko' 'DEPMOD'; do
            grep -Eq "$mark" "$log" || { echo "missing $mark" >&2; exit 1; }
        done ;;
    *) echo 'expected smoke, target or parent' >&2; exit 2 ;;
esac
[[ ! -e $out && ! -e $work/modules/$tag.ko ]] || { echo "$tag already recorded" >&2; exit 1; }
dir=x86_64-build
cifs=("$dir"/mod/lib/modules/*/kernel/fs/smb/client/cifs.ko)
ksmbd=("$dir"/mod/lib/modules/*/kernel/fs/smb/server/ksmbd.ko)
[[ ${#cifs[@]} == 1 && ${#ksmbd[@]} == 1 ]]
grep -qx 'CONFIG_CIFS_STATS2=y' "$dir/.config" || { echo 'need CONFIG_CIFS_STATS2=y' >&2; exit 1; }
mkdir -p "$work/results" "$work/modules"
note=$(mktemp)
trap 'rm -f -- "$note"' EXIT
{
    if [[ $tag == smoke ]]; then
        echo "Existing artifacts for smoke only"
    else
        git rev-parse HEAD
        git --no-pager diff --stat HEAD^1 HEAD
        echo "build_rc=$rc"
        grep -Ei 'warning:|^Kernel:|cifs\.ko|ksmbd\.ko|DEPMOD|configuration written|No change to|^real|MODPOST' "$log"
    fi
    grep -E 'CONFIG_(CIFS_STATS2|KASAN|CIFS=)' "$dir/.config"
    sha256sum "$dir"/{.config,arch/x86/boot/bzImage} "$cifs" "$ksmbd"
    for mod in "$dir/vmlinux" "$cifs" "$ksmbd"; do
        printf '%s ' "$(basename "$mod")"
        readelf -n "$mod" | grep 'Build ID'
    done
    objcopy -O binary -j .notes "$dir/vmlinux" "$note"
    sha256sum < "$note" | sed 's/  -$/  vmlinux.notes/'
} | tee "$out"
cp -- "$cifs" "$work/modules/$tag.ko"
