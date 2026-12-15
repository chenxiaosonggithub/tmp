#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Use only formal runs. Fail on missing samples, failed reads or inconsistent workloads.
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")"
samples=$(mktemp ./samples.XXXXXX)
summary=$(mktemp ./summary.XXXXXX)
trap 'rm -f -- "$samples" "$summary"' EXIT
echo 'mode,version,run,readlinks,elapsed_s,exit_code' > "$samples"
echo 'mode,metric,parent_s,target_s,delta_s,change_pct' > "$summary"
for m in nounix posix; do
    for v in parent target; do
        prefix=$v-bench-$m
        jq -se --arg name "readlink-$m-12" '
            length==1 and (.[0].results | length==1 and (.[0] |
              .command==$name and (.times|length)==10 and (.exit_codes|length)==10
              and all(.exit_codes[]; .==0) and all(.times[]; type=="number" and .>0)
              and (((.times|sort|(.[4]+.[5])/2)-.median) | fabs)<1e-8
              and (((.times|add/10)-.mean) | fabs)<1e-8))
        ' "$prefix.json" >/dev/null
        awk '/^Reads:/ {r[++i]=$2; f+=$4}
             END {exit (i!=2 || r[2]-r[1]!=660000 || f!=0)}' "$prefix.before" "$prefix.after"
        jq -r --arg m "$m" --arg v "$v" '
            .results[0] as $r | range(10) as $i |
            [$m,$v,($i+1),60000,$r.times[$i],$r.exit_codes[$i]] | @csv
        ' "$prefix.json" >> "$samples"
    done
    jq -sr --arg m "$m" '
        .[0].results[0] as $p | .[1].results[0] as $t |
        ("median","mean") as $k |
        [$m,$k,$p[$k],$t[$k],($t[$k]-$p[$k]),(100*($t[$k]-$p[$k])/$p[$k])] | @csv
    ' "parent-bench-$m.json" "target-bench-$m.json" >> "$summary"
done
[[ $(wc -l < "$samples") -eq 41 ]]
mv "$samples" samples.csv
mv "$summary" summary.csv
cat summary.csv
awk -F, 'NR>1 {if (NR==2 || $5<min) min=$5; if ($5>max) max=$5}
         END {printf "%d runs, min %.6f s, max %.6f s\n", NR-1,min,max}' samples.csv
