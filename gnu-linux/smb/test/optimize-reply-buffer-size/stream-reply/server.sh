#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run on the ksmbd guest with the test share's ext4 volume already mounted.
set -euo pipefail
export LC_ALL=C
root=/tmp/s_test
dir=$root/stream-bench
cfg=/usr/local/etc/ksmbd/ksmbd.conf
one='user.DosStream.one:$DATA'
two='user.DosStream.two:$DATA'
findmnt -rn -M "$root" -t ext4 -o SOURCE,TARGET,FSTYPE
check_data() {
    [[ -d "$dir" && ! -L "$dir" ]]
    for f in plain named; do
        [[ -f "$dir/$f" && ! -L "$dir/$f" && ! -s "$dir/$f" ]]
    done
    [[ $(getfattr --only-values -n "$one" "$dir/named" 2>/dev/null) == abc ]]
    [[ $(getfattr --only-values -n "$two" "$dir/named" 2>/dev/null) == def ]]
    getfattr -d -m '^user\.DosStream\.' "$dir"/{plain,named}
}
case ${1:-} in
    create)
        mkdir "$dir"
        touch "$dir"/{plain,named}
        setfattr -n "$one" -v abc "$dir/named"
        setfattr -n "$two" -v def "$dir/named"
        check_data ;;
    reuse) check_data ;;
    *) echo "Usage: $0 create|reuse" >&2; exit 2 ;;
esac
uname -r
cat /proc/sys/kernel/random/boot_id
sha256sum "$cfg" "$(modinfo -n ksmbd)"
sed -n '/^\[test\]$/,/^$/p' "$cfg"
systemctl start ksmbd
systemctl is-active ksmbd
printf 'ksmbd build ID '
od -An -tx1 -j16 /sys/module/ksmbd/notes/.note.gnu.build-id | tr -d ' \n'
echo
ip -4 -br addr show dev ens2
