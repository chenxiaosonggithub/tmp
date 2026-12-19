#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
export LC_ALL=C
root=/tmp/s_test
cfg=/usr/local/etc/ksmbd/ksmbd.conf
findmnt -rn -M "$root" -t ext4 -o SOURCE,TARGET,FSTYPE,UUID
systemctl is-active ksmbd
grep -E '^clients:[[:space:]]+0$' /proc/fs/ksmbd/server
uname -r
cat /proc/sys/kernel/random/boot_id
cat /sys/devices/system/clocksource/clocksource0/current_clocksource
sha256sum /sys/kernel/notes "$cfg" "$(modinfo -n ksmbd)"
ip -4 -br addr show dev ens2
sed -n '/^\[test\]$/,/^$/p' "$cfg"
printf 'ksmbd ID '
od -An -tx1 -j16 /sys/module/ksmbd/notes/.note.gnu.build-id | tr -d ' \n'
echo
case ${1:-} in
    create)
        [[ ! -e name && ! -L name ]]
        f=$(mktemp "$root/qi-c8bb12.XXXXXX")
        basename "$f" > name
        sync -f "$root"
        ;;
    reuse|cleanup) ;;
    *) echo 'usage: bash server.sh create|reuse|cleanup' >&2; exit 2 ;;
esac
name=$(<name)
[[ $name =~ ^qi-c8bb12\.[a-zA-Z0-9]{6}$ ]]
f=$root/$name
[[ -f $f && ! -L $f && ! -s $f ]]
stat -c 'file %n inode %i bytes %s mode %a atime %x mtime %y ctime %z' "$f"
stat -f -c 'fullsize %b %a %f 1 %s' "$f"
if [[ $1 == cleanup ]]; then
    rm -- "$f" name
    echo "removed $f"
fi
