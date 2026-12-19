#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
export LC_ALL=C
# x86_64 smb_version_values places create_rsp_size in its last size_t.
for file in "$1"/server-{base,suffix}.ko; do
    addr=$(objdump -t "$file" | awk '$NF == "smb311_server_values" {print $1}')
    len=$(objdump -t "$file" | awk '$NF == "smb311_server_values" {print $(NF-1)}')
    ofs=$(objdump -h "$file" | awk '$2 == ".data" {print $6}')
    test "$((16#$len))" = 160
    val=$(od -t u8 -A n -j $((16#$addr+16#$ofs+16#$len-8)) -N 8 "$file" | tr -d ' ')
    test "$val" = 572
    printf '%s create_rsp_size=%d\n' "$file" "$val"
    query=$((72 + 65536))
    printf 'query=%d, compound create+query+close=%d\n' $((4+query)) \
          $((4+((val-4+7)&~7)+query+((448-4+7)&~7)))
done
