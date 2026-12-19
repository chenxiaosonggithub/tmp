#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Fresh sparse image in guest RAM. Never use a pre-existing disk.
source ./common.sh
label=$1
[[ $label =~ ^[a-z0-9-]+$ ]]
dir=/tmp/s_test/mf-bench
findmnt -T "$dir" -t tmpfs >/dev/null
findmnt -T /tmp -t tmpfs >/dev/null
[[ -d $dir && ! -L $dir ]] && ! mountpoint -q "$dir" || exit 1
command -v mkfs.ext4
stage=$PWD
tmp=$(mktemp -d /tmp/ksmbd-ext4.XXXXXXXX)
exec >"logs/$label-fs.log" 2>&1
bound=0
mounted=0
cleanup_ext4() {
    local rc=$?
    systemctl stop ksmbd
    if ((bound)); then umount "$dir"; fi
    if ((mounted)); then umount "$tmp/fs"; fi
    rmdir "$tmp/fs"
    rm "$tmp/image"
    rmdir "$tmp"
    findmnt -T "$dir" -t tmpfs
    echo "exit=$rc"
}
mkdir "$tmp/fs"
trap cleanup_ext4 EXIT
truncate -s 192M "$tmp/image"
test -f "$tmp/image"
mkfs.ext4 -N 32768 -E lazy_itable_init=0,lazy_journal_init=0 "$tmp/image"
mount -t ext4 -o loop,nosuid,nodev "$tmp/image" "$tmp/fs"
mounted=1
python3 -B -X utf8 - "$tmp/fs/mf-bench" <<'PY'
from pathlib import Path
import sys
from fixture import names
d = Path(sys.argv[1])
d.mkdir()
for name in names("mf-bench"):
    (d / name).touch(exist_ok=False)
assert {p.name for p in d.iterdir()} == set(names("mf-bench"))
print("ext4 mf-bench", len(list(d.iterdir())))
PY
sync -f "$tmp/fs"
systemctl stop ksmbd
mount --bind "$tmp/fs/mf-bench" "$dir"
bound=1
findmnt -T "$dir" -t ext4
bash "$stage/run.sh" server "$label"
