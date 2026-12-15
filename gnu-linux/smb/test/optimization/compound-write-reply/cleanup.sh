#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Only run on the scratch share after all three client phases have succeeded.
set -euo pipefail
root=/tmp/s_test
findmnt -rn -M "$root" -t ext4 -o SOURCE,UUID,TARGET
grep -E '^clients:[[:space:]]+0$' /proc/fs/ksmbd/server
files=("$root"/cw-4b0f5654ccce-{pilot,bench,trace}.dat)
for f in "${files[@]}"; do
    [[ -f $f && ! -L $f ]]
    printf 'W%.0s' {1..1024} | cmp - "$f"
    sha256sum "$f"
done
systemctl stop ksmbd
rm -- "${files[@]}"
ls -A "$root"
umount "$root"
echo 'ksmbd stopped, files removed and test volume unmounted'
