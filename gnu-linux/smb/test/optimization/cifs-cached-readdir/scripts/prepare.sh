#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
export LC_ALL=C
s=$1
d=$(cd "$(dirname "$0")/.." && pwd)
test -f "$s/client-resume.ko"
test -f "$s/client-base.ko"
test -f "$s/server-fixed.ko"
for cmd in scan interleave; do
    gcc -O2 -Wall -Wextra -Werror "$d/scripts/$cmd.c" -o "$s/$cmd"
done
cp "$d"/scripts/{run,common,trace,functional}.sh "$d"/scripts/{verify,fixture,change,changes_parallel}.py "$s/"
gcc --version | head -n 1
(cd "$s"; python3 -B "$d/scripts/plan.py"; sha256sum *.plan scan interleave *.sh *.py)
