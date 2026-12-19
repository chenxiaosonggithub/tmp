#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run in results/ after collecting the two trace windows for each version.
set -euo pipefail
export LC_ALL=C
(($#)) || set -- target parent
for v in "$@"; do
    [[ $v == target || $v == parent ]]
    for mode in nounix posix; do
        awk -v mode="$mode" '
            /^READY / {active=($2==mode)}
            /^DONE / {active=0}
            !active {next}
            /^CIFSMaxBufSize / {buf=$2}
            /^tree / {tree=$2}
            /sys_l?listxattr/ {list[tree]+=$1}
            /sys_l?getxattr/ {get[tree]+=$1}
            /^user.bench="abc"$/ {attrs++}
            END {
                if (buf!=16384 || attrs!=4 || list["plain"]!=4 || get["plain"] ||
                    list["attr"]!=8 || get["attr"]!=8) exit 1
            }
        ' "$v-trace-client.log"

        awk -v label="$v $mode" '
            /^error:/ {err[++a]=$2}
            /^other:/ {other[++b]=$2}
            /^warning:/ {warn[++c]=$2}
            $2=="smb2_allocate_rsp_buf" {state[$1]=1}
            $2~/^bytes_req=/ && state[$1]==1 {
                split($2,x,"="); size[$1]=x[2]; state[$1]=2
            }
            $2=="smb2_open" && state[$1]==2 {state[$1]=3}
            $2=="smb2_query_info" && state[$1]==3 {state[$1]=4}
            $2=="smb2_get_ea" {
                if (state[$1]!=4 || (bytes && bytes!=size[$1])) bad=1
                bytes=size[$1]; state[$1]=5; n++
            }
            $2=="smb2_close" && state[$1]==5 {state[$1]=0; closed++}
            END {
                if (bad || !bytes || n!=20 || closed!=20 || a!=2 || b!=2 || c!=2 ||
                    err[2]-err[1]!=4 || other[2]-other[1]!=4 || warn[2]!=warn[1]) exit 1
                printf "%s  plain 4 + attr 16  %d B per EA compound  error/other 4  warning 0\n", label,bytes
            }
        ' "$v-$mode-trace.log"
    done
done
