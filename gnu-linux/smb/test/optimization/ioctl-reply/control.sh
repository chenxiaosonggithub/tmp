#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Compare server counters around mount and unmount only.
set -euo pipefail
server=${1:?server IP}
: "${PASSWD:?export PASSWD for mount.cifs}"
active=0
trap 'if ((active)); then umount /mnt; fi' EXIT
for mode in nounix posix; do
    if mountpoint -q /mnt; then exit 1; fi
    mount -t cifs "//$server/test" /mnt -o "username=root,vers=3.1.1,$mode,nohandlecache,closetimeo=0"
    active=1
    findmnt -rn -M /mnt -t cifs -o SOURCE,TARGET,OPTIONS
    umount /mnt
    active=0
done
echo control-ok
