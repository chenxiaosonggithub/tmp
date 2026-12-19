#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Untimed setup and workload calibration, excluded from hyperfine JSON.
set -euo pipefail
findmnt -M /mnt -t cifs -n -o SOURCE
cd /mnt/acl-bench
exec 8<small 9<large
for f in small large; do
    getfattr --only-values -n system.smb3_acl "$f" | wc -c
    getfattr --only-values -n system.smb3_acl "$f" | sha256sum
done
grep -E 'Creates|Closes|QueryInfos' /proc/fs/cifs/Stats
for f in small large; do
    time getfattr --only-values -n system.smb3_acl -- $(printf "$f %.0s" {1..4000}) >/dev/null
    grep -E 'Creates|Closes|QueryInfos' /proc/fs/cifs/Stats
done
