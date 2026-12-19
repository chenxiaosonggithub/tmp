#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Control run after timing. No benchmark file access.
set -euo pipefail
export LC_ALL=C
: "${PASSWD:?set PASSWD for mount.cifs}"
for mode in nounix posix; do
    if mountpoint -q /mnt; then echo "/mnt in use" >&2; exit 1; fi
    mount -t cifs "//${1:?server IP}/test" /mnt -o "username=root,vers=3.1.1,$mode,nohandlecache"
    trap 'umount /mnt' EXIT
    findmnt -rn -M /mnt -t cifs -o SOURCE,TARGET,OPTIONS
    grep 'failed' /proc/fs/cifs/Stats
    umount /mnt
    trap - EXIT
done
