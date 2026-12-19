#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")"
source ./case.conf
[[ $op == set || $op == query ]]
root=/tmp/s_test
cfg=/usr/local/etc/ksmbd/ksmbd.conf
stats=/proc/fs/ksmbd/server
findmnt -rn -M "$root" -t ext4 -o SOURCE,UUID
systemctl is-active ksmbd
grep -Eq '^clients:[[:space:]]+0$' "$stats"
grep -Eq '^open_files:[[:space:]]+0$' "$stats"
uname -r
ip -br -4 addr show dev ens2
cat /proc/sys/kernel/random/boot_id /sys/devices/system/clocksource/clocksource0/current_clocksource
sha256sum /sys/kernel/notes "$cfg" "$(modinfo -n ksmbd)"
printf 'ksmbd ID '
od -An -tx1 -j16 /sys/module/ksmbd/notes/.note.gnu.build-id | tr -d ' \n'
echo
case ${1:-} in
    create)
        (set -C; : > name)
        path=$(mktemp "$root/cifs-$op.XXXXXXXX")
        basename "$path" > name
        printf hello > "$path"
        sync -f "$path"
        ;;
    check|cleanup) ;;
    *) echo 'usage: bash server.sh create|check|cleanup' >&2; exit 2 ;;
esac
file=$(<name)
[[ $file =~ ^cifs-$op\.[a-zA-Z0-9]{8}$ ]]
path=$root/$file
[[ -f $path && ! -L $path && $(stat -c %s "$path") == 5 && $(<"$path") == hello ]]
stat -c 'file %n inode %i size %s mode %a' "$path"
grep -E '^(clients|open_files|SMB2_[A-Z_]+|success|warning|error|other):' "$stats"
if [[ $1 == cleanup ]]; then
    rm -- "$path" name
    echo "removed test file and name"
fi
