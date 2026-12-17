#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run in the kernel repository with the prepared x86_64-build tree.
set -euo pipefail
d=$(dirname "$(realpath "$0")")
out=$(mktemp -d)
trap 'rm -rf -- "$out"' EXIT
python3 "$d/sizing/test.py" --target e9220870f956 --check > "$d/results/sizes.txt"
python3 "$d/sizing/test.py" --target e9220870f956 --chains > "$d/results/chains.txt"
cp -R "$d/names" "$d/checks"/* "$out/"
CHECK_ZERO_PAD=1 python3 "$out/names/run.py"
for mode in old new; do
    if [[ $mode = old ]]; then
        stream=a1f046b82dea compress=989b650576ee zero=0b6cf5acae8f
    else
        stream=9bddc66e0a79 compress=a1f046b82dea zero=989b650576ee
    fi
    git show "$compress:fs/smb/client/compress.c" > "$out/compress/$mode.c"
    for name in vfs smb2pdu ksmbd_work; do
        git show "$stream:fs/smb/server/$name.c" > "$out/stream/$mode-$name.c"
    done
    git show "$zero:fs/smb/server/vfs.c" | sed -n '/^int ksmbd_vfs_zero_data(/,/^}/p; /^int ksmbd_vfs_zero_holes(/,/^}/p' > "$out/zero/$mode.h"
done
sed 's/^int ksmbd_vfs_zero_/int old_ksmbd_vfs_zero_/' "$out/zero/old.h" > "$out/zero/zero.h"
cat "$out/zero/new.h" >> "$out/zero/zero.h"
for suite in zero compress stream; do
    cd "$out/$suite"
    if [[ -f gen.py ]]; then python3 gen.py; fi
    echo "$suite"
    gcc -O1 -g -fno-strict-aliasing -no-pie -fno-omit-frame-pointer -fsanitize=address,undefined -o test test.c
    ASAN_OPTIONS=detect_leaks=1:abort_on_error=1 UBSAN_OPTIONS=halt_on_error=1 ./test
done
