#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Read the two trace logs per mount. The test runs 10 seek pairs, then 10 FIEMAPs.
set -euo pipefail
export LC_ALL=C
(($#)) || set -- target parent
for v in "$@"; do
    [[ $v == target || $v == parent ]]
    for mode in nounix posix; do
        awk -v mode="$mode" '
            /^READY/ {active=($2==mode".")}
            /^DONE/ {active=0}
            !active {next}
            /^IOCTLs:/ {io[++a]=$2; fail+=$4}
            /sys_lseek/ {
                if ($1!=1) bad=1
                i=n++%4
                if ((i==0 && !/offset: 0, whence: 3\)/) ||
                    (i==1 && !/sys_lseek -> 0x100000$/) ||
                    (i==2 && !/offset: 0x100000, whence: 4\)/) ||
                    (i==3 && !/sys_lseek -> 0x200000$/)) bad=1
            }
            END {exit (a!=2 || io[2]-io[1]!=30 || fail || n!=40 || bad)}
        ' "$v-trace-client.log"

        awk -v label="$v $mode" '
            /^SMB2_IOCTL:/ {io[++a]=$2}
            /^error:/ {err[++b]=$2}
            /^warning:/ {warn[++c]=$2}
            $2=="smb2_allocate_rsp_buf" {state[$1]=1}
            $2~/^bytes_req=/ {
                if (state[$1]!=1) bad=1
                split($2,x,"="); size[$1]=x[2]; state[$1]=2
            }
            $2=="smb2_ioctl" {
                if (state[$1]!=2) bad=1
                state[$1]=3; calls++
            }
            $2=="fsctl_query_allocated_ranges" {
                if (state[$1]!=3) bad=1
                state[$1]=0
                group=(++n<=20 ? "seek" : "fiemap")
                if (bytes[group] && bytes[group]!=size[$1]) bad=1
                bytes[group]=size[$1]
            }
            END {
                if (bad || a!=2 || b!=2 || c!=2 || io[2]-io[1]!=30 ||
                    err[2]!=err[1] || n!=30 || calls!=30 ||
                    !bytes["seek"] || !bytes["fiemap"]) exit 1
                printf "%s  seek 20 x %d B  fiemap 10 x %d B  warning %d  error 0\n",
                    label,bytes["seek"],bytes["fiemap"],warn[2]-warn[1]
            }
        ' "$v-$mode-trace.log"
    done
done
