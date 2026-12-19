#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
d=$(cd "$(dirname "$0")/.." && pwd)
s=$1
lib=$2
test -f "$s/server-suffix.ko" && test -f "$s/server-base.ko" || exit 1
echo "407d312b19bbab7fd250d2b14d02649aa80c09672cb7a309f648f8763c8b0c47  $lib/lib/x86_64-linux-gnu/libsmb2.a" | sha256sum -c -
gcc -Wall -Wextra -Werror -O2 -I"$lib/include" "$d/scripts/query.c" \
    "$lib/lib/x86_64-linux-gnu/libsmb2.a" -l:libgssapi_krb5.so.2 -l:libkrb5.so.3 -o "$s/query"
gcc -DPIN_TEST -Wall -Wextra -Werror -O2 -I"$lib/include" "$d/scripts/query.c" \
    "$lib/lib/x86_64-linux-gnu/libsmb2.a" -l:libgssapi_krb5.so.2 -l:libkrb5.so.3 -o "$s/query-pin"
cp "$d"/scripts/{run,common,ext4}.sh "$d"/scripts/{fixture,verify}.py "$s/"
(cd "$s"; python3 -B "$d/scripts/plan.py"; sha256sum query query-pin *.plan *.py *.sh)
gcc --version | head -n 1
