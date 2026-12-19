#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Fedora x86_64. Link one private negotiation object ahead of libsmb2.a.
set -euo pipefail
lib=deps/usr/lib/x86_64-linux-gnu/libsmb2.a
echo "407d312b19bbab7fd250d2b14d02649aa80c09672cb7a309f648f8763c8b0c47  $lib" | sha256sum -c -
src=libsrc/lib/smb2-cmd-negotiate.c
echo "becb4b320266b0e13972b56beb4386aeef3f7fe0e25e8b7e512fec8da8f5ba87  $src" | sha256sum -c -
tmp=$(mktemp -d)
trap 'rm -f "$tmp/negotiate.c" "$tmp/negotiate.o"; rmdir "$tmp"' EXIT
patch -s -o "$tmp/negotiate.c" "$src" < negotiate.patch
gcc -O2 -DHAVE_LIBKRB5 -DHAVE_STDINT_H -DHAVE_STDLIB_H -DHAVE_STRING_H \
    -DSTDC_HEADERS -DHAVE_SYS_TIME_H -DHAVE_TIME_H -Ilibsrc/lib \
    -Ilibsrc/include -Ilibsrc/include/smb2 \
    -c "$tmp/negotiate.c" -o "$tmp/negotiate.o"
gcc -O2 -Wall -Wextra -Werror -Ideps/usr/include client.c \
    "$tmp/negotiate.o" "$lib" -lgssapi_krb5 -lkrb5 -o client
sha256sum client.c negotiate.patch "$lib" client
