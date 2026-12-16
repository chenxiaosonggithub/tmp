#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Invoked by client.sh trace after the mount and file checks.
set -euo pipefail
f=$1 mode=$2
t=/sys/kernel/tracing/instances/ioctl-seek-$$
mkdir "$t"
trap 'rmdir "$t"' EXIT
trap 'exit 130' INT TERM
echo 0 > "$t/tracing_on"
for event in sys_enter_lseek sys_exit_lseek; do
    echo 1 > "$t/events/syscalls/$event/enable"
done
args=()
for i in {1..10}; do args+=(-c 'seek -d 0'); done
for i in {1..10}; do args+=(-c 'fiemap -n 8 0 3m'); done
echo "READY $mode. Wait for TRACING on server, then press Enter."
read -r -t 180
grep '^IOCTLs:' /proc/fs/cifs/Stats
echo 1 > "$t/tracing_on"
xfs_io -r "${args[@]}" "$f" > /dev/null
echo 0 > "$t/tracing_on"
grep '^IOCTLs:' /proc/fs/cifs/Stats
grep -E 'xfs_io-.*sys_lseek' "$t/trace" | sed 's/.*sys_lseek/sys_lseek/' | uniq -c
echo "DONE $mode. Stop server trace, then press Enter."
read -r -t 180
