#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run from kernel source, after checking and saving the starting branch.
set -euo pipefail
export LC_ALL=C
d=$(cd "$(dirname "$0")" && pwd -P)
tag=$1
source "$d/case.conf"
[[ $tag == target || $tag == parent ]]
[[ $(git rev-parse --verify "$target^{commit}") == "$target" ]]
[[ $(git rev-parse --verify "$target^1") == "$parent" ]]
printf 'target=%s parent=%s\n' "$target" "$parent"
log="$d/results/$tag-compile.log"
[[ ! -e $log ]]
git diff --quiet
git diff --cached --quiet
git checkout --detach "${!tag}"
git show --format=%B -s "$target" > "$d/message.txt"
rc=0
bash ../x86_64-build.sh all > "$log" 2>&1 || rc=$?
printf 'build_rc=%s\n' "$rc"
if grep -Ei 'fail!|error:|\*\*\*' "$log"; then exit 1; fi
bash "$d/record-build.sh" "$tag" "$log" "$rc"
if [[ $tag == target && $kind == compound ]]; then
    bash "$d/test-modules.sh" |& tee "$d/results/module-build.log"
fi
