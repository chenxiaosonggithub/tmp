#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
source ./common.sh
load_variant client-resume
mount_test
inst=/sys/kernel/tracing/instances/smb-ls-$$
mkdir "$inst"
cleanup_trace() {
    echo 0 > "$inst/tracing_on"
    echo 0 > "$inst/events/syscalls/sys_enter_getdents64/enable"
    rmdir "$inst"
    unmount_test
}
trap cleanup_trace EXIT
ls --version | head -n 1
stat -c 'blksize=%o' /mnt/cached
ls -U1 /mnt/cached >/dev/null
echo 1 > "$inst/events/syscalls/sys_enter_getdents64/enable"
echo 1 > "$inst/tracing_on"
ls -U1 --color=never /mnt/cached >/dev/null
echo 0 > "$inst/tracing_on"
grep 'ls-.*getdents64' "$inst/trace" | sed -E 's/dirent: [^,]+/dirent: .../'
