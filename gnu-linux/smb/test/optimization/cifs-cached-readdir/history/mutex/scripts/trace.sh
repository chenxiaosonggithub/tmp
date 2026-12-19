#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
source ./common.sh
inst=/sys/kernel/tracing/instances/cifs-resume-$$
mkdir "$inst"
mounted=0
clean() {
    echo 0 > "$inst/tracing_on"
    echo 0 > "$inst/events/syscalls/sys_enter_getdents64/enable"
    rmdir "$inst"
    if ((mounted)); then unmount_test; fi
}
trap clean EXIT
echo 0 > "$inst/tracing_on"
echo 1 > "$inst/events/syscalls/sys_enter_getdents64/enable"
for tag in client-resume client-base; do
    load_variant "$tag"
    mount_test
    stat -c 'blksize=%o' /mnt/mf-bench
    ls -U /mnt/mf-bench >/dev/null
    grep 'QueryDirectories:' /proc/fs/cifs/Stats
    for flag in ls lsU; do
        echo "$flag"
        echo > "$inst/trace"
        echo 1 > "$inst/tracing_on"
        if [[ $flag == lsU ]]; then /usr/bin/ls -U /mnt/mf-bench >/dev/null; else /usr/bin/ls /mnt/mf-bench >/dev/null; fi
        echo 0 > "$inst/tracing_on"
        grep 'ls-.*getdents64' "$inst/trace" | sed -E 's/dirent: [^,]+/dirent: .../'
    done
    grep 'QueryDirectories:' /proc/fs/cifs/Stats
    unmount_test
    sleep .3
done
