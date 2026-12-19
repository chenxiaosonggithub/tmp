#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
export LC_ALL=C
d=$(cd "$(dirname "$0")/.." && pwd)
test "$(git rev-parse HEAD)" = fcecfcd6597b15c01e1f1c8bea6b93135b863273
git diff --cached --quiet
git diff -- fs/smb/server/smb2pdu.c | cmp - "$d/ksmbd.patch"
stage=$(mktemp -d "$PWD/x86_64-build/smb-dir.XXXXXXXX")
echo "STAGE=$stage"
git rev-parse HEAD
cat x86_64-build/include/config/kernel.release
sha256sum x86_64-build/{.config,arch/x86/boot/bzImage} "$d/ksmbd.patch" x86_64-build/fs/smb/server/ksmbd.ko
mkdir "$stage/logs"
for tag in server-suffix server-base; do
    side=${tag%-*}
    mod=ksmbd
    if [[ $side == client ]]; then mod=cifs; fi
    src=$(mktemp -d "$stage/src.XXXXXXXX")
    git archive HEAD fs/smb fs/nls | tar -C "$src" -xf -
    if [[ $tag != *-base ]]; then
        p=$d/ksmbd.patch
        scripts/checkpatch.pl --strict --no-tree --no-signoff "$p"
        patch -d "$src" -p1 --fuzz=0 < "$p"
        cmp "$src/fs/smb/server/smb2pdu.c" fs/smb/server/smb2pdu.c
    fi
    make -C x86_64-build LLVM=1 M="$src/fs/smb/$side" -j"$(nproc)" modules
    cp "$src/fs/smb/$side/$mod.ko" "$stage/$tag.ko"
    sha256sum "$stage/$tag.ko"
    if [[ $tag == server-suffix ]]; then
        for file in x86_64-build/fs/smb/server/smb2pdu.o "$src/fs/smb/server/smb2pdu.o"; do
            objcopy -O binary --only-section=.text "$file" "$src/text"
            sha256sum "$src/text"
        done
    fi
    rm -r -- "$src"
done
echo "STAGE=$stage"
