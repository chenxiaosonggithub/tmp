#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
export LC_ALL=C
tag=${1:?usage: record-build.sh smoke | target|parent LOG RC}
d=$(cd "$(dirname "$0")" && pwd -P)
source "$d/case.conf"
mkdir -p "$d/results"
dir=x86_64-build
case $tag in
    smoke)
        # Inspect existing artifacts. No checkout, build or timing.
        log=/dev/null ;;
    target|parent)
        log=$2 rc=$3
        [[ $rc = 0 && $(git rev-parse HEAD) = "${!tag}" ]]
        if grep -Ei 'fail!|error:|\*\*\*' "$log"; then exit 1; fi
        for key in 'configuration written|No change to' 'bzImage is ready' 'MODPOST|LD .*\.ko' DEPMOD; do
            grep -Eq "$key" "$log" || { echo "Missing $key"; exit 1; }
        done ;;
    *) exit 2 ;;
esac
note=$(mktemp)
trap 'rm -f "$note"' EXIT
mods=("$dir"/mod/lib/modules/*/kernel/fs/smb/{client/cifs,server/ksmbd}.ko)
[[ ${#mods[@]} = 2 ]]
{
    if [[ $tag == smoke ]]; then
        echo "Existing artifacts for smoke checks only"
    else
        git rev-parse HEAD HEAD^1
        git --no-pager diff --stat HEAD^1 HEAD
        echo "build_rc=$rc"
        grep -Ei 'warning:|^Kernel:|cifs\.ko|ksmbd\.ko|DEPMOD|configuration written|No change to|^real|MODPOST' "$log"
    fi
    grep -E 'CONFIG_(CIFS_STATS2|KASAN|CIFS=|SMB_SERVER=|CIFS_COMPRESSION)' "$dir/.config"
    sha256sum "$dir"/{.config,arch/x86/boot/bzImage} "${mods[@]}"
    for m in "$dir/vmlinux" "${mods[@]}"; do
        printf '%s ' "$(basename "$m")"
        readelf -n "$m" | grep 'Build ID'
    done
    objcopy -O binary -j .notes "$dir/vmlinux" "$note"
    sha256sum < "$note" | sed 's/  -$/  vmlinux.notes/'
} | tee "$d/results/$tag-build.log"
