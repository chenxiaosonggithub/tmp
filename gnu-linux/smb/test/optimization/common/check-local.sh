#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run from the kernel repository. All generated sources and binaries are temporary.
set -euo pipefail

usage() {
    echo "Usage: bash $0 [sizing|names|zero|compress|stream]" >&2
    exit 2
}
(( $# <= 1 )) || usage
case ${1-all} in
    all) suites=(sizing names zero compress stream) ;;
    sizing|names|zero|compress|stream) suites=("$1") ;;
    *) usage ;;
esac

common=$(dirname "$(realpath "$0")")
extra=$(realpath "$common/../../tmp-optimization")
cd "$(git rev-parse --show-toplevel)"
out=$(mktemp -d)
trap 'rm -rf -- "$out"' EXIT

# Each suite reads only the current patch and parent from the new case files.
case_commit() {
    local sha
    sha=$(sed -n "s/^$2=//p" "$1/case.conf")
    if [[ ! $sha =~ ^[[:xdigit:]]{40}$ ]]; then
        echo "Missing or invalid $2 in $1/case.conf" >&2
        return 1
    fi
    git rev-parse --verify "$sha^{commit}"
}

check_sizing() {
    local base tip
    base=$(case_commit "$common/../short-name-reply" parent)
    tip=$(case_commit "$extra/zero-holes" target)
    # Generate headers out of tree. No existing kernel build is needed.
    make -s ARCH=x86_64 O="$out/headers" x86_64_defconfig
    make -s -j4 ARCH=x86_64 O="$out/headers" prepare
    local args=(--base "$base" --target "$tip" --build "$out/headers")
    python3 "$common/sizing/test.py" "${args[@]}" --check
    python3 "$common/sizing/test.py" "${args[@]}" --chains
}

check_names() {
    local tip
    tip=$(case_commit "$extra/zero-holes" target)
    cp -R "$common/names" "$out/"
    CHECK_ZERO_PAD=1 python3 "$out/names/run.py" "$tip"
}

run_test() (
    cd "$out/$1"
    if [[ -f gen.py ]]; then
        python3 gen.py
    fi
    gcc -O1 -g -fno-strict-aliasing -no-pie -fno-omit-frame-pointer \
        -fsanitize=address,undefined -o test test.c
    ASAN_OPTIONS=detect_leaks=1:abort_on_error=1 UBSAN_OPTIONS=halt_on_error=1 ./test
)

check_zero() {
    local operation parent target
    cp -R "$common/checks/zero" "$out/"
    for operation in data holes; do
        parent=$(case_commit "$extra/zero-$operation" parent)
        target=$(case_commit "$extra/zero-$operation" target)
        git show "$parent:fs/smb/server/vfs.c" |
            sed -n "/^int ksmbd_vfs_zero_$operation(/,/^}/p" |
            sed 's/^int ksmbd_vfs_zero_/int old_ksmbd_vfs_zero_/' >> "$out/zero/zero.h"
        git show "$target:fs/smb/server/vfs.c" |
            sed -n "/^int ksmbd_vfs_zero_$operation(/,/^}/p" >> "$out/zero/zero.h"
    done
    run_test zero
}

check_compress() {
    local dir="$extra/compression-sample" parent target
    parent=$(case_commit "$dir" parent)
    target=$(case_commit "$dir" target)
    cp -R "$dir/checks/compress" "$out/"
    git show "$parent:fs/smb/client/compress.c" > "$out/compress/old.c"
    git show "$target:fs/smb/client/compress.c" > "$out/compress/new.c"
    run_test compress
}

check_stream() {
    local dir="$extra/stream-read" parent target name
    parent=$(case_commit "$dir" parent)
    target=$(case_commit "$dir" target)
    cp -R "$dir/checks/stream" "$out/"
    for name in vfs smb2pdu ksmbd_work; do
        git show "$parent:fs/smb/server/$name.c" > "$out/stream/old-$name.c"
        git show "$target:fs/smb/server/$name.c" > "$out/stream/new-$name.c"
    done
    run_test stream
}

for suite in "${suites[@]}"; do
    echo "== $suite =="
    "check_$suite"
done
