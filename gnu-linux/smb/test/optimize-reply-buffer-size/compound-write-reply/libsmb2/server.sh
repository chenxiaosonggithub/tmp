#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Use a dedicated test volume. The same inode is retained through both boots.
set -euo pipefail
export LC_ALL=C
root=/tmp/s_test
file=$root/cw-libsmb2-a385001c1ee8.dat
findmnt -rn -M "$root" -t ext4 -o SOURCE,UUID,TARGET
check_file() {
    [[ -f $file && ! -L $file && $(stat -c %a "$file") == 670 ]]
    printf 'W%.0s' {1..1024} | cmp - "$file"
    stat -c 'inode=%i mode=%a size=%s' "$file"
    sha256sum "$file"
}
case $1 in
    create|reuse)
        if systemctl is-active --quiet ksmbd; then exit 1; fi
        if [[ $1 == create ]]; then
            (set -C; umask 077; printf 'W%.0s' {1..1024} > "$file")
            chmod 0670 "$file"
        fi
        check_file
        systemctl start ksmbd
        systemctl is-active ksmbd
        printf 'ksmbd ID '
        od -An -tx1 -j16 /sys/module/ksmbd/notes/.note.gnu.build-id | tr -d ' \n'
        echo
        ;;
    check|finish|cleanup)
        grep -E '^clients:[[:space:]]+0$' /proc/fs/ksmbd/server
        check_file
        if [[ $1 != check ]]; then
            systemctl stop ksmbd
            if [[ $1 == cleanup ]]; then rm -- "$file"; fi
            umount "$root"
            rmdir "$root"
            echo stopped-and-unmounted
        fi
        ;;
    *) exit 2 ;;
esac
