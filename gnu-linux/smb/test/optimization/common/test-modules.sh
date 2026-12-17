#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
d=$(cd "$(dirname "$0")" && pwd -P)
source "$d/case.conf"
out=$(realpath x86_64-build)
mkdir -p "$d/modules" "$d/results"
case $kind in
    cifs) echo "Using the installed CIFS module"; exit 0 ;;
    compound|stream) rev=$parent ;;
    *) exit 2 ;;
esac
# Use the exact same client for both versions of a ksmbd change.
git diff --quiet "$parent" "$target" -- fs/smb/client
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
git archive "$rev" fs/smb fs/nls | tar xf - -C "$tmp"
(cd "$tmp" && patch -p1 < "$d/$kind-client.diff")
mod=$tmp/fs/smb/client
make -s LLVM=1 -C "$out" M="$mod" -j12 modules
cp "$mod/cifs.ko" "$d/modules/$kind.ko"
{
    git rev-parse "$rev"
    sha256sum "$d/$kind-client.diff" "$d/modules/$kind.ko"
    readelf -n "$mod/cifs.ko" | grep 'Build ID'
} | tee "$d/results/$kind-module.log"
