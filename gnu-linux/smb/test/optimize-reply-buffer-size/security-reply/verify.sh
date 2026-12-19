#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Check the build logs, running modules and measurements in this archive.
set -euo pipefail
cd "$(dirname "$0")"
export LC_ALL=C
declare -A seen=()
for mode in nounix posix; do
    for version in target parent; do
        dir=$mode/$version
        case $version in
            target) commit=39e8d2de5930c68f095d41eeb68045447399d6e9 ;;
            parent) commit=4cc13d33ef90859953785768be251717dcbc8cb6 ;;
        esac
        grep -Fxq "$commit" "$dir/build-id.txt"
        grep -Fq "HEAD is now at ${commit:0:12}" "$dir/build.log"
        for marker in 'No change to .config' 'bzImage is ready' 'LD .*fs/smb/server/ksmbd.ko' \
                      'INSTALL .*fs/smb/server/ksmbd.ko' 'DEPMOD' '^build_rc=0$'; do
            grep -q "$marker" "$dir/build.log"
        done
        if grep -E ' fail!|[Ee]rror:|\*\*\*|^make.*Error [0-9]' "$dir/build.log"; then exit 1; fi
        for mod in cifs ksmbd; do
            vm=$dir/$mod-vm.txt
            boot=$(sed -n '2p' "$vm")
            [[ -n $boot && ! ${seen[$boot]+found} ]]
            seen[$boot]=1
            grep -Fxq '7.4.0-rc6+' "$vm"
            grep -Fxq 'kvm-clock' "$vm"
            kernel=$(awk '/Build ID:/ {print $NF; exit}' "$dir/build-id.txt")
            src=$(awk -v m="/$mod.ko" 'index($0,m){getline; print; exit}' "$dir/build-id.txt")
            bid=$(awk -v m="/$mod.ko" 'index($0,m){getline; getline; print $NF; exit}' "$dir/build-id.txt")
            [[ -n $kernel && -n $src && -n $bid ]]
            grep -Fxq "474e5500$kernel" "$vm"
            grep -Fxq "$src" "$vm"
            grep -Fq "474e5500$bid" "$vm"
        done
        for opt in "$mode" nohandlecache vers=3.1.1 cache=strict '0 session 0 share reconnects'; do
            grep -Fxq "$opt" "$dir/cifs-vm.txt"
        done
        diff -u <(head -10 nounix/target/acl-39e8-target.log) <(head -10 "$dir/acl-39e8-$version.log")
        diff -u <(sed -n '/ksmbd.conf/,/^open_files/p' nounix/target/ksmbd-vm.txt) \
                <(sed -n '/ksmbd.conf/,/^open_files/p' "$dir/ksmbd-vm.txt")
        diff -u "nounix/$version/build-id.txt" "$dir/build-id.txt"
        if [[ $mode == posix ]]; then
            diff -u <(grep '^error:' "$dir/ksmbd-before.txt") <(grep '^error:' "$dir/ksmbd-vm.txt")
        fi
        echo "$dir OK"
    done
done
diff -u <(sed -n '2,5p;9,11p' nounix/parent/build-id.txt) <(sed -n '2,5p;9,11p' nounix/target/build-id.txt)
[[ $(sed -n '8p' nounix/parent/build-id.txt) != $(sed -n '8p' nounix/target/build-id.txt) ]]
check=$(mktemp -d)
trap 'unlink "$check/summary.json"; unlink "$check/counts.txt"; rmdir "$check"' EXIT
bash compare.sh >"$check/summary.json" 2>"$check/counts.txt"
diff -u counts.txt "$check/counts.txt"
jq -se '.[0] == .[1]' summary.json "$check/summary.json" >/dev/null
echo 'Verified all four runs.'
