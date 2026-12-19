#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")"
source ./case.conf
tag=$1
op=$2
[[ $tag =~ ^(smoke|parent|target)$ ]]
if [[ $tag != smoke ]]; then
    [[ $(head -n1 "results/$tag-build.log") == "${!tag}" ]]
fi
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
        mkdir -p "$root"
        if ! mountpoint -q "$root"; then mount -t ext4 -U "$uuid" "$root"; fi
        [[ $(findmnt -rn -M "$root" -t ext4 -o UUID) == "$uuid" ]]
        if [[ $kind == stream ]]; then
            mkdir -p /tmp/s_test3
            if ! mountpoint -q /tmp/s_test3; then mount --bind "$root" /tmp/s_test3; fi
            [[ /tmp/s_test3 -ef $root ]]
        fi ;;
    stop|cleanup)
        [[ $(findmnt -rn -M "$root" -t ext4 -o UUID) == "$uuid" ]]
        if systemctl -q is-active ksmbd; then
            grep -E '^(clients|open_files|SMB2_[A-Z_]+):' /proc/fs/ksmbd/server
            grep -Eq '^clients:[[:space:]]+0$' /proc/fs/ksmbd/server
            systemctl stop ksmbd
        fi ;;
    *) exit 2 ;;
esac
python3 - "$op" "$caseid" <<'PY'
from pathlib import Path
import os, sys, hashlib
op=sys.argv[1]
root=Path('/tmp/s_test')
test=int(sys.argv[2])
name={5:'smb-compound-bench',6:'smb-compound-bench',9:'smb-compound-bench',
      10:'smb-zero',11:'smb-noholes',12:'smb-comp',13:'smb-ads',14:'smb-ea'}.get(test,'sba')
data=b'A'*4096
if test==10: data=bytes(4096)+b'Z'*4096
elif test==11: data=b'Z'*8192
elif test==12: data=bytes(range(256))*16384
elif test==13:
    data=b''
    assert not os.path.lexists(root/'smb-ads:bench')
attrs={'smb-ads':('user.DosStream.bench:$DATA',b'S'*1024),'smb-ea':('user.bench',b'E'*3072)}
p=root/name
record=Path('inodes')
if op=='create':
    assert not record.exists()
    with p.open('xb') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    if name in attrs: os.setxattr(p,*attrs[name])
    with record.open('x') as f: print(name,p.stat().st_ino,file=f)
saved,ino=record.read_text().split()
assert saved==name and not p.is_symlink() and p.stat().st_ino==int(ino)
assert p.read_bytes()==data, name
if name in attrs: assert os.getxattr(p,attrs[name][0])==attrs[name][1]
if test==11:
    with p.open('rb') as f: assert os.lseek(f.fileno(),0,os.SEEK_HOLE)==8192
print(name,ino,len(data),hashlib.sha256(data).hexdigest())
if op=='cleanup':
    p.unlink()
    record.unlink()
PY
if [[ $op = cleanup || $op = stop ]]; then
    if [[ $kind == stream ]]; then umount /tmp/s_test3; fi
    umount "$root"
    exit 0
fi
systemctl start ksmbd
systemctl is-active ksmbd
id=$(od -An -tx1 -j16 /sys/module/ksmbd/notes/.note.gnu.build-id|tr -d ' \n')
echo "ksmbd $id"
[[ -n $id && $id = "$(awk '/^ksmbd.ko +Build ID:/{print $4}' "$build")" ]]
grep -E '^(clients|open_files):' /proc/fs/ksmbd/server
