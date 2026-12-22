#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Run from the kernel root after each full build, in resume, base order.
set -euo pipefail
export LC_ALL=C
d=$(cd "$(dirname "$0")/.." && pwd)
s=$1
tag=$2
base=$(cat "$d/results/base.txt")
b=x86_64-build
git diff --quiet && git diff --cached --quiet || exit 1
case "$tag" in
    resume)
        test "$(git rev-parse HEAD^)" = "$base"
        git diff HEAD^ HEAD | cmp - "$d/client.patch"
        mkdir "$s/logs"
        for name in scan interleave; do
            gcc -O2 -Wall -Wextra -Werror "$d/scripts/$name.c" -o "$s/$name"
        done
        cp "$d"/scripts/{common.sh,fixture.py,verify.py,change.py} "$s/"
        sed 's/^\[\[ $group == ls || $group == direct \]\]$/[[ $group == dir4-resume || $group == dir4-base ]]/' \
            "$d/scripts/run.sh" > "$s/run.sh"
        grep -q 'dir4-resume' "$s/run.sh"
        cp "$b/fs/smb/server/ksmbd.ko" "$s/server-fixed.ko"
        cp "$b/.config" "$s/kernel.config"
        ;;
    base)
        test "$(git rev-parse HEAD)" = "$base"
        cmp "$b/.config" "$s/kernel.config"
        cmp "$b/fs/smb/server/ksmbd.ko" "$s/server-fixed.ko"
        ;;
    *) exit 2 ;;
esac
test ! -e "$s/client-$tag.ko"
cp "$b/fs/smb/client/cifs.ko" "$s/client-$tag.ko"
printf 'commit %s\ntree %s\n' "$(git rev-parse HEAD)" "$(git rev-parse HEAD^{tree})"
sha256sum "$b/arch/x86/boot/bzImage"
cd "$s"
for n in {1..6}; do
    cases='dir4-1 dir4-4'
    if ((n%2 == 0)); then cases='dir4-4 dir4-1'; fi
    echo "$n client-$tag $cases"
done > "dir4-$tag.plan"
sha256sum kernel.config server-fixed.ko "client-$tag.ko" "dir4-$tag.plan" scan interleave *.sh *.py
for mod in server-fixed "client-$tag"; do
    printf '%s srcversion %s\n' "$mod" "$(modinfo -F srcversion "./$mod.ko")"
done
