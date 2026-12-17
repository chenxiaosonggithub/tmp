#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
export LC_ALL=C
tag=$1
op=$2
root=/tmp/s_test
uuid=159fd87e-6ac3-4d44-b803-3345f43a6f15
cfg=/usr/local/etc/ksmbd/ksmbd.conf
build=results/$tag-build.log
uname -r
cat /proc/sys/kernel/random/boot_id
ip -br -4 addr show dev ens2
sha256sum /sys/kernel/notes "$cfg"
[[ $(sha256sum < /sys/kernel/notes|cut -d' ' -f1) = "$(awk '/ vmlinux.notes$/{print $1}' "$build")" ]]
case $op in
    create|reuse)
        if systemctl -q is-active ksmbd; then exit 1; fi
        mkdir -p "$root" /tmp/s_test3
        if ! mountpoint -q "$root"; then mount -t ext4 -U "$uuid" "$root"; fi
        [[ $(findmnt -rn -M "$root" -t ext4 -o UUID) == "$uuid" ]]
        if ! mountpoint -q /tmp/s_test3; then mount --bind "$root" /tmp/s_test3; fi
        [[ /tmp/s_test3 -ef $root ]] ;;
    stop|cleanup)
        [[ $(findmnt -rn -M "$root" -t ext4 -o UUID) == "$uuid" ]]
        if systemctl -q is-active ksmbd; then
            grep -E '^(clients|open_files|SMB2_[A-Z_]+):' /proc/fs/ksmbd/server
            grep -Eq '^clients:[[:space:]]+0$' /proc/fs/ksmbd/server
            systemctl stop ksmbd
        fi ;;
    *) exit 2 ;;
esac
python3 - "$op" <<'PY'
from pathlib import Path
import os, sys, hashlib
op=sys.argv[1]
root=Path('/tmp/s_test')
files={'sba':b'A'*4096,'smb-compound-bench':b'A'*4096,'smb-ads':b'',
       'smb-ea':b'A'*4096, 'smb-zero':bytes(4096)+b'Z'*4096,
       'smb-noholes':b'Z'*8192,'smb-comp':bytes(range(256))*16384}
attrs={'smb-ads':('user.DosStream.bench:$DATA',b'S'*1024),'smb-ea':('user.bench',b'E'*3072)}
if op=='create':
    for name,data in files.items():
        with (root/name).open('xb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if name in attrs: os.setxattr(root/name,*attrs[name])
    Path('inodes').open('x').write(' '.join(str((root/name).stat().st_ino) for name in files))
assert not (root/'smb-ads:bench').exists()
for (name,data),ino in zip(files.items(), Path('inodes').read_text().split(),strict=True):
    p=root/name
    assert not p.is_symlink() and p.stat().st_ino==int(ino) and p.read_bytes()==data, name
    if name in attrs: assert os.getxattr(p,attrs[name][0])==attrs[name][1]
    if name=='smb-noholes':
        with p.open('rb') as f: assert os.lseek(f.fileno(),0,os.SEEK_HOLE)==8192
    print(name,ino,len(data),hashlib.sha256(data).hexdigest())
if op=='cleanup':
    for name in files: (root/name).unlink()
PY
if [[ $op = cleanup || $op = stop ]]; then
    umount /tmp/s_test3
    umount "$root"
    exit 0
fi
systemctl start ksmbd
systemctl is-active ksmbd
id=$(od -An -tx1 -j16 /sys/module/ksmbd/notes/.note.gnu.build-id|tr -d ' \n')
echo "ksmbd $id"
[[ -n $id && $id = "$(awk '/^ksmbd.ko +Build ID:/{print $4}' "$build")" ]]
grep -E '^(clients|open_files):' /proc/fs/ksmbd/server
