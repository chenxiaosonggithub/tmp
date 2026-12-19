#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
source ./common.sh
mounted=0
cleanup_func() {
    local rc=$?
    if ((mounted)); then unmount_test; fi
    echo "exit=$rc"
}
trap cleanup_func EXIT
guest_log client
for tag in client-resume client-base; do
    load_variant "$tag"
    mount_test
    python3 -B verify.py
    timeout 40 ./interleave
    timeout 120 python3 -B changes_parallel.py
    python3 -B verify.py
    python3 -B change.py
    unmount_test
    sleep .3
done
