#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run on the ksmbd server after starting the test share.
set -euo pipefail
d=${1:-/tmp/s_test/acl-bench}
mkdir -m 700 -- "$d"
umask 022
touch "$d"/{small,large}
setfacl -b "$d"/{small,large}
printf 'u:%s:---\n' {30001..30017} | setfacl -M - "$d/large"
getfacl -cn "$d"/{small,large}
test "$(getfacl -cn "$d/large" | grep -c '^user:[0-9]')" = 17
