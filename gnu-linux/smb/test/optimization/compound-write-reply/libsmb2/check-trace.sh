#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run inside the log directory after collecting the ten-compound samples.
set -euo pipefail
export LC_ALL=C
(($#)) || set -- parent target
for version in "$@"; do
    [[ $version == parent || $version == target ]]
    for mode in nounix posix; do
        expected=absent
        if [[ $mode == posix ]]; then expected=verified; fi
        grep -Fxq "posix_negotiate=$expected" "$version-trace-$mode.log"
        grep -Fxq "mode=$mode" "$version-trace-$mode.log"
        grep -Fxq "verified 11 CREATE+WRITE(1024)+CLOSE including setup posix_create=$expected" \
            "$version-trace-$mode.log"
        awk -v version="$version" -v mode="$mode" '
            /^(SMB2_(WRITE|CREATE|CLOSE)|written_bytes|success|error):/ {
                if (++seen[$1]==1) first[$1]=$2
                else delta[$1]=$2-first[$1]
            }
            $2=="smb2_allocate_rsp_buf" {
                if (stage[$1]) bad=1
                stage[$1]=1; calls++
            }
            $2~/^bytes_req=/ {
                split($2,a,"=")
                if (stage[$1]!=1 || (size && a[2]!=size)) bad=1
                size=a[2]; stage[$1]=2
            }
            $2=="smb2_open" {
                if (stage[$1]!=2) bad=1
                stage[$1]=3
            }
            $2=="create_posix_rsp_buf" {
                if (stage[$1]!=3) bad=1
                posix++; stage[$1]=4
            }
            $2=="smb2_write" {
                if (stage[$1]!=(mode=="posix"?4:3)) bad=1
                stage[$1]=5
            }
            $2=="smb2_close" {
                if (stage[$1]!=5) bad=1
                delete stage[$1]
            }
            END {
                if (bad || length(stage) || calls!=10 || size<=0 ||
                    posix!=(mode=="posix"?10:0) || seen["error:"]!=2 ||
                    delta["error:"] || delta["success:"]!=30 ||
                    delta["SMB2_CREATE:"]!=10 || delta["SMB2_WRITE:"]!=10 ||
                    delta["SMB2_CLOSE:"]!=10 || delta["written_bytes:"]!=10240) {
                        print "Unexpected trace, inspect " FILENAME > "/dev/stderr"
                        exit 1
                }
                printf "%s %s: %d compounds, %d POSIX responses, %d bytes requested per compound\n",
                    version,mode,calls,posix,size
            }
        ' "$version-alloc-$mode.log"
    done
done
