#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run from kernel-for-ai after the build returns.
set -euo pipefail
export LC_ALL=C
tag=$1
log=$2
rc=$3
work=$(dirname "$(realpath "$0")")
out=$work/results/$tag-build.log
[[ ! -e $out && ! -e $work/modules/$tag.ko ]]
[[ $rc == 0 ]]
if grep -Ei 'fail!|error:|\*\*\*' "$log"; then exit 1; fi
for mark in 'configuration written|No change to' 'bzImage is ready' 'MODPOST|LD .*cifs.ko' 'DEPMOD'; do
    grep -Eq "$mark" "$log"
done
dir=x86_64-build
cifs=("$dir"/mod/lib/modules/*/kernel/fs/smb/client/cifs.ko)
ksmbd=("$dir"/mod/lib/modules/*/kernel/fs/smb/server/ksmbd.ko)
[[ ${#cifs[@]} == 1 && ${#ksmbd[@]} == 1 ]]
mkdir -p "$work/modules"
note=$(mktemp)
trap 'rm -f -- "$note"' EXIT
{
    git rev-parse HEAD
    git --no-pager diff --stat HEAD^1 HEAD
    echo "build_rc=$rc"
    grep -Ei 'warning:|^Kernel:|cifs\.ko|ksmbd\.ko|DEPMOD|configuration written|No change to|^real|MODPOST' "$log"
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
