#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Run in the kernel source root after building the kernel and modules.
set -euo pipefail
export LC_ALL=C
d=$(cd "$(dirname "$0")/.." && pwd)
test "$(git rev-parse HEAD)" = fcecfcd6597b15c01e1f1c8bea6b93135b863273
git diff --quiet && git diff --cached --quiet || exit 1
git apply --check --whitespace=error-all "$d"/patches/*.patch
work=$(mktemp -d "$PWD/x86_64-build/smb-opt.XXXXXXXX")
echo "STAGE=$work"
mkdir "$work/logs"
cp "$d"/scripts/*.sh "$work/"
git rev-parse HEAD
cat x86_64-build/include/config/kernel.release
sha256sum x86_64-build/{.config,arch/x86/boot/bzImage} "$d"/patches/*.patch
for tag in base decrypt-in-place inline-aux dequeue-wake; do
    src=$(mktemp -d "$work/src.XXXXXXXX")
    git archive HEAD fs/smb/{server,common,smbdirect} fs/nls | tar -C "$src" -xf -
    if [[ $tag != base ]]; then
        patch -d "$src" -p1 --fuzz=0 < "$d/patches/$tag.patch"
    fi
    mod=$src/fs/smb/server
    make -C x86_64-build LLVM=1 M="$mod" -j"$(nproc)" modules
    cp "$mod/ksmbd.ko" "$work/$tag.ko"
    sha256sum "$work/$tag.ko"
    rm -rf -- "$src"
done
echo "STAGE=$work"
