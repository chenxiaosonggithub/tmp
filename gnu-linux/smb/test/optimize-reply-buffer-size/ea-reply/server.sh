#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run on the ksmbd guest with the existing test volume mounted.
set -euo pipefail
export LC_ALL=C
root=/tmp/s_test
cfg=/usr/local/etc/ksmbd/ksmbd.conf
findmnt -rn -M "$root" -t ext4 -o SOURCE,TARGET,FSTYPE,UUID
systemctl is-active ksmbd
uname -r
cat /proc/sys/kernel/random/boot_id
cat /sys/devices/system/clocksource/clocksource0/current_clocksource
sha256sum /sys/kernel/notes
ip -4 -br addr show dev ens2
sha256sum "$cfg" "$(modinfo -n ksmbd)"
sed -n '/^\[test\]$/,/^$/p' "$cfg"
printf 'ksmbd ID '
od -An -tx1 -j16 /sys/module/ksmbd/notes/.note.gnu.build-id | tr -d ' \n'
echo
case ${1:-} in
    create)
        [[ ! -e name ]]
        d=$(mktemp -d "$root/ea-12a89e.XXXXXX")
        basename "$d" > name
        mkdir "$d"/{plain,attr}
        touch "$d"/{plain,attr}/f{0001..1999}
        setfattr -n user.bench -v abc "$d"/attr "$d"/attr/f{0001..1999}
        ;;
    reuse|cleanup) ;;
    *) echo 'usage: bash server.sh create|reuse|cleanup' >&2; exit 2 ;;
esac
name=$(<name)
[[ $name =~ ^ea-12a89e\.[a-zA-Z0-9]{6}$ && ! -L $root/$name ]]
cd "$root/$name"
for tree in plain attr; do
    [[ ! -L $tree && -d $tree ]]
    [[ $(find "$tree" -type f -size 0c | wc -l) == 1999 ]]
    [[ $(find "$tree" | wc -l) == 2000 ]]
    # Include inode numbers in the digest to verify reuse after reboot.
    find "$tree" -printf '%p %i\n' | sort | sha256sum
    if [[ $tree == plain ]]; then
        plain_out=$(getfattr -R -d plain)
        [[ -z $plain_out ]]
    else
        getfattr -R -d attr | awk '/^user\./ { n++; if ($0!="user.bench=\"abc\"") exit 1 } END { if (n!=2000) exit 1 }'
    fi
    echo "verified $name/$tree"
done
if [[ $1 == cleanup ]]; then
    grep -Eq '^clients:[[:space:]]+0$' /proc/fs/ksmbd/server
    rm -- {plain,attr}/f{0001..1999}
    rmdir plain attr
    cd "$root"
    rmdir -- "$name"
    echo "removed $name"
fi
