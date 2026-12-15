#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
prefix=${1:-/usr}
# Use the static archive. Some packages omit smb2_cmd_write_async from the DSO.
lib=$(find "$prefix/lib" "$prefix/lib64" -name libsmb2.a -print -quit 2>/dev/null || true)
test -n "$lib" || { echo "Missing libsmb2.a under $prefix" >&2; exit 1; }
gcc -O2 -Wall -Wextra -Werror -I"$prefix/include" client.c "$lib" -lgssapi_krb5 -lkrb5 -o client
sha256sum client.c "$lib" client
