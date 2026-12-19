#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run in the ksmbd VM on the existing test volume.
set -euo pipefail
export LC_ALL=C
root=/tmp/s_test
d=$root/mf-bench-26b186ebf6d4
cfg=/usr/local/etc/ksmbd/ksmbd.conf
findmnt -rn -M "$root" -t ext4 -o SOURCE,TARGET,FSTYPE
target=target
md5=$(printf '%s' "$target" | md5sum)
printf -v mf 'XSym\n%04d\n%s\n%-1024s' "${#target}" "${md5%% *}" "$target"$'\n'
[[ ${#mf} == 1067 ]]
files=(l{0001..5000})
case ${1:-} in
    create)
        mkdir -- "$d"
        cd "$d"
        touch "$target"
        for f in "${files[@]}"; do
            printf '%s' "$mf" > "$f"
        done
        ;;
    reuse|cleanup)
        [[ -d $d && ! -L $d ]]
        cd "$d"
        ;;
    *) echo "Usage: $0 create|reuse|cleanup" >&2; exit 2 ;;
esac
[[ -f target && ! -s target && ! -L target ]]
[[ $(find . -mindepth 1 -maxdepth 1 -type f -size 1067c | wc -l) == 5000 ]]
digest=$(printf '%s' "$mf" | sha256sum)
printf "${digest%% *}  %s\n" "${files[@]}" | sha256sum --quiet -c -
echo "verified 5000 x 1067 bytes, sha256=${digest%% *}"
if [[ $1 == cleanup ]]; then
    if systemctl is-active --quiet ksmbd; then
        grep -Eq '^clients:[[:space:]]+0$' /proc/fs/ksmbd/server
        systemctl stop ksmbd
    fi
    rm -- "${files[@]}" "$target"
    cd "$root"
    rmdir -- "$d"
    echo "removed $d"
else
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
fi
