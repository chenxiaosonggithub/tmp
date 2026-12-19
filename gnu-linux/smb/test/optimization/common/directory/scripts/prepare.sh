#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Run in the local kernel root with stage (build.sh output) and libsmb2 usr.
set -euo pipefail
d=$(cd "$(dirname "$0")/.." && pwd)
s=$1
lib=$2
[[ -f $s/client-resume.ko && -f $s/server-suffix.ko && ! -f $s/query ]]
echo "407d312b19bbab7fd250d2b14d02649aa80c09672cb7a309f648f8763c8b0c47  $lib/lib/x86_64-linux-gnu/libsmb2.a" | sha256sum -c -
gcc -Wall -Wextra -Werror -O2 "$d/scripts/getdents.c" -o "$s/getdents"
gcc -Wall -Wextra -Werror -O2 -I"$lib/include" "$d/scripts/query.c" \
    "$lib/lib/x86_64-linux-gnu/libsmb2.a" -l:libgssapi_krb5.so.2 -l:libkrb5.so.3 -o "$s/query"
cp "$d"/scripts/{client,server,common,ext4,trace-ls}.sh "$d"/scripts/{fixture,verify,ls,change}.py "$s/"
gcc --version | head -n 1
sha256sum "$s"/{getdents,query,*.sh,*.py}
