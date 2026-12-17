#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run through the per-case link. Copy inputs only, never old results.
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd -P)
common=$(dirname "$(realpath "$0")")
source "$src/case.conf"
if (( $# != 1 )); then
    echo "usage: bash prepare.sh NEW_WORK_DIRECTORY" >&2
    exit 2
fi
dest=$(realpath -m -- "$1")
cd "$src"
mkdir -- "$dest"
mkdir -- "$dest/results"
files=(case.conf "$common/cases.tsv" client.sh server.sh measure.py summarize.py "$program.c"
       "$common/record-build.sh" "$common/trace.sh" "$common/report.py")
if [[ $kind != cifs ]]; then
    files+=("$common/test-modules.sh" "$kind-client.diff")
fi
if [[ $kind == stream ]]; then files+=(stream-probe.sh); fi
cp -L -- "${files[@]}" "$dest/"
echo "case $order, $target, work directory $dest"
