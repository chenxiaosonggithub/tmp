#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
export LC_ALL=C
d=$(cd "$(dirname "$0")/.." && pwd)
test "$(git rev-parse HEAD)" = "$(cat "$d/results/base.txt")"
git diff --cached --quiet
git diff -- fs/smb/client/{cached_dir.h,readdir.c} | cmp - "$d/client.patch"
scripts/checkpatch.pl --no-tree --no-signoff --strict "$d/client.patch"
stage=$(mktemp -d "$PWD/x86_64-build/smb-dir.XXXXXXXX")
echo "STAGE=$stage"
git rev-parse HEAD
cat x86_64-build/include/config/kernel.release
sha256sum x86_64-build/{.config,arch/x86/boot/bzImage,fs/smb/client/cifs.ko} "$d/client.patch"
mkdir "$stage/logs"
cp x86_64-build/fs/smb/server/ksmbd.ko "$stage/server-fixed.ko"
sha256sum "$stage/server-fixed.ko"
for tag in client-resume client-base; do
    src=$(mktemp -d "$stage/src.XXXXXXXX")
    git archive HEAD fs/smb fs/nls | tar -C "$src" -xf -
    side=$src/fs/smb/client
    if [[ $tag == client-resume ]]; then
        patch -d "$src" -p1 --fuzz=0 < "$d/client.patch"
        for f in cached_dir.h readdir.c; do cmp "$side/$f" "fs/smb/client/$f"; done
    fi
    make -C x86_64-build LLVM=1 M="$side" -j"$(nproc)" modules
    cp "$side/cifs.ko" "$stage/$tag.ko"
    sha256sum "$stage/$tag.ko"
    if [[ $tag == client-resume ]]; then
        for part in readdir cached_dir; do
            for file in x86_64-build/fs/smb/client/"$part.o" "$side/$part.o"; do
                objcopy -O binary --only-section=.text "$file" "$src/$part.text"
                sha256sum "$src/$part.text"
            done
        done
    fi
    sed -n '1,/#include "cached_dir.h"/p' "$side/cached_dir.c" > "$side/layout.c"
    for name in cached_fid cached_dirents cached_dirent; do
        echo "char measured_$name[sizeof(struct $name)];" >> "$side/layout.c"
    done
    make -C x86_64-build LLVM=1 M="$side" layout.o
    echo "layout $tag"
    nm -S -t d "$side/layout.o" | grep measured_
    rm -r -- "$src"
done
echo "STAGE=$stage"
