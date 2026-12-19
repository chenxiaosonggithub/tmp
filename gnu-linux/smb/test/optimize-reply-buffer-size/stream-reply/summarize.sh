#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Print the comparison as CSV, and write per-batch timings to samples.csv.
set -euo pipefail
export LC_ALL=C
base=${1:-parent-client.log}
test=${2:-target-client.log}
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
echo 'version,mount,file,round,queries,seconds' > "$tmp"
for version in parent target; do
    log=$base
    if [[ $version == target ]]; then log=$test; fi
    awk -v version="$version" '
        /^sample / {
            if (NF != 6 || $4 !~ /^[1-5]$/ || $5 !~ /^[1-9][0-9]*$/ || $6 !~ /^[0-9]+[.][0-9]+$/ || $6 <= 0) exit 1
            print version "," $2 "," $3 "," $4 "," $5 "," $6
            ++n
        }
        /^verified / { ++verified }
        /^warmup-done / { ++warm }
        /^QueryInfos:/ && $4 == "0" && $5 == "failed" { ++ok }
        /^unmounted / { ++unmounted }
        /^complete$/ { done = 1 }
        END {
            if (n != 20 || verified != 4 || warm != 4 || ok != 2 || unmounted != 2 || !done) {
                print "Incomplete run or failed queries in " FILENAME > "/dev/stderr"
                exit 1
            }
        }
    ' "$log" >> "$tmp"
done
awk -F, '
    NR == 2 { count = $5 }
    NR > 1 && ($5 != count || ++seen[$1,$2,$3,$4] > 1) { exit 1 }
    END {
        for (i=1; i<=5; i++) {
            for (v=1; v<=2; v++) for (m=1; m<=2; m++) for (f=1; f<=2; f++)
                if (!seen[(v==1?"parent":"target"),(m==1?"nounix":"posix"),(f==1?"plain":"named"),i]) exit 1
        }
    }
' "$tmp"
cp "$tmp" samples.csv
echo 'mount,file,parent_median_s,target_median_s,delta_s,change_pct,parent_mean_s,target_mean_s,mean_delta_s,mean_change_pct,parent_min_s,parent_max_s,target_min_s,target_max_s'
for mode in nounix posix; do
    for name in plain named; do
        awk -F, -v m="$mode" -v n="$name" '$2==m && $3==n {print $1,$6}' "$tmp" |
        sort -k1,1 -k2,2n |
        awk -v m="$mode" -v n="$name" '
            { t[NR]=$2; sum[$1]+=$2 }
            END {
                b=t[3]; a=t[8]; bm=sum["parent"]/5; am=sum["target"]/5
                printf "%s,%s,%.9f,%.9f,%+.9f,%+.4f,%.9f,%.9f,%+.9f,%+.4f,%.9f,%.9f,%.9f,%.9f\n", \
                       m,n,b,a,a-b,100*(a-b)/b,bm,am,am-bm,100*(am-bm)/bm,t[1],t[5],t[6],t[10]
            }
        '
    done
done
