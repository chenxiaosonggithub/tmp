#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Called by client.sh from the root of the test tree, only after timing.
set -euo pipefail
p=/sys/kernel/tracing/instances/ea-client-$$
mkdir "$p"
trap 'rmdir "$p"' EXIT
trap 'exit 130' INT TERM
echo 0 > "$p/tracing_on"
printf 'CIFSMaxBufSize '
cat /sys/module/cifs/parameters/CIFSMaxBufSize
for op in listxattr llistxattr getxattr lgetxattr; do
    echo 1 > "$p/events/syscalls/sys_enter_$op/enable"
done
for tree in plain attr; do
    echo "tree $tree"
    grep -E '^(Creates|Closes|QueryInfos):' /proc/fs/cifs/Stats
    : > "$p/trace"
    echo 1 > "$p/tracing_on"
    getfattr -d "$tree"/f000{1..4}
    echo 0 > "$p/tracing_on"
    grep -E '^(Creates|Closes|QueryInfos):' /proc/fs/cifs/Stats
    grep 'getfattr-' "$p/trace" | grep -oE 'sys_(l?get|l?list)xattr\(' | sort | uniq -c
done
