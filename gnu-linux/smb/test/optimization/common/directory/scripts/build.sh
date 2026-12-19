#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
export LC_ALL=C
d=$(cd "$(dirname "$0")/.." && pwd)
test "$(git rev-parse HEAD)" = fcecfcd6597b15c01e1f1c8bea6b93135b863273
git diff --quiet && git diff --cached --quiet || exit 1
stage=$(mktemp -d "$PWD/x86_64-build/smb-dir.XXXXXXXX")
echo "STAGE=$stage"
git rev-parse HEAD
cat x86_64-build/include/config/kernel.release
sha256sum x86_64-build/{.config,arch/x86/boot/bzImage} "$d"/patches/*.patch
mkdir "$stage/logs"
for tag in server-suffix server-base client-resume client-base; do
    side=${tag%-*}
    mod=ksmbd
    if [[ $side == client ]]; then mod=cifs; fi
    src=$(mktemp -d "$stage/src.XXXXXXXX")
    git archive HEAD fs/smb fs/nls | tar -C "$src" -xf -
    if [[ $tag != *-base ]]; then
        p=$d/patches/$tag.patch
        git apply --check --whitespace=error-all "$p"
        scripts/checkpatch.pl --strict --no-tree --no-signoff "$p"
        patch -d "$src" -p1 --fuzz=0 < "$p"
    fi
    make -C x86_64-build LLVM=1 M="$src/fs/smb/$side" -j"$(nproc)" modules
    cp "$src/fs/smb/$side/$mod.ko" "$stage/$tag.ko"
    sha256sum "$stage/$tag.ko"
    rm -r -- "$src"
done
echo "STAGE=$stage"
