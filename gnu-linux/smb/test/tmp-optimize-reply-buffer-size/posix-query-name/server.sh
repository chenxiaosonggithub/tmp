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

lengths=(64 127 128 129)
case ${1:-} in
    create)
        (set -C; : > names)
        for len in "${lengths[@]}"; do
            # 7-byte prefix, decimal padding and six random ASCII bytes.
            printf -v template 'e53b00-%0*dXXXXXX' "$((len-13))" "$len"
            f=$(mktemp "$root/$template")
            basename "$f" >> names
            printf hello > "$f"
        done
        sync -f "$root"
        ;;
    reuse|cleanup) ;;
    *) echo 'usage: bash server.sh create|reuse|cleanup' >&2; exit 2 ;;
esac
mapfile -t files < names
[[ ${#files[@]} == 4 ]]
for i in "${!files[@]}"; do
    name=${files[i]}
    [[ $name =~ ^e53b00-[0-9]+[a-zA-Z0-9]{6}$ && ${#name} == "${lengths[i]}" ]]
    f=$root/$name
    [[ -f $f && ! -L $f && $(stat -c %s "$f") == 5 && $(<"$f") == hello ]]
    stat -c 'file %n inode %i bytes %s mode %a mtime %y ctime %z' "$f"
done
if [[ $1 == cleanup ]]; then
    rm -- "${files[@]/#/$root/}"
    rm -- names
    echo "removed four files and manifest"
fi
