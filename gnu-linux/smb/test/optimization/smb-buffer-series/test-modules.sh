#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
d=$(dirname "$(realpath "$0")")
out=$(realpath x86_64-build)
mkdir -p "$d/modules"
for kind in "$@"; do
    case $kind in
        compound) rev=b624dc8dfa9f ;;
        stream) rev=a1f046b82dea ;;
        *) exit 2 ;;
    esac
    tmp=$(mktemp -d)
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
    rm -rf -- "$tmp"
done
