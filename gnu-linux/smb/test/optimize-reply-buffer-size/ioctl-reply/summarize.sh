#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run in the results directory. "collect" merges the individual TSV and JSON files.
set -euo pipefail
export LC_ALL=C
if [[ ${1-} == collect ]]; then
    (
        printf 'version\tmode\toperation\trun\tcommands\tseconds\tioctls\tqueryinfos\tfailed\tflushes\n'
        for v in target parent; do
            for m in nounix posix; do
                for op in seek fiemap; do
                    awk -v prefix="$v\t$m\t$op" 'NR>1 {print prefix "\t" $0}' "$v-$m-$op.tsv"
                done
            done
        done
    ) > samples.tsv
    jq -n 'reduce inputs as $s ({}; .[input_filename | rtrimstr(".json")] = $s.results[0])' \
        {target,parent}-{nounix,posix}-{seek,fiemap}-{0..5}.json > hyperfine.json
fi
jq -enr --rawfile rows samples.tsv --slurpfile times hyperfine.json '
    ($rows | split("\n") | .[1:] | map(select(length>0) | split("\t"))) as $s |
    if ($s|length)!=48 or ($times[0]|length)!=48 then error("incomplete results") else . end |
    def durations($v; $m; $o):
        [range(0;6) as $i |
            [$v,$m,$o,($i|tostring)] as $id |
            ($id|join("-")) as $key |
            ($times[0][$key]) as $t |
            [$s[]|select(.[:4]==$id)] as $r |
            ($r[0][4:]|map(tonumber)) as $a |
            (if $o=="seek" then [37500,75000] else [135000,135000] end) as $n |
            if ($r|length)==1 and ($a|length)==6 and [$a[0],$a[2]]==$n
                and $a[1]>10 and $a[4:]==[0,0] and $t.times==[$a[1]] and $t.exit_codes==[0]
            then $a[1] else error("invalid sample: "+$key) end][1:];
    ["mode","operation","metric","parent_s","target_s","saved_s","saved_pct"],
    (("nounix","posix") as $m | ("seek","fiemap") as $o |
     durations("parent";$m;$o) as $p | durations("target";$m;$o) as $t |
     ("median","mean") as $metric |
     def value: if $metric=="median" then sort|.[2] else add/length end;
     ($p|value) as $a | ($t|value) as $b |
     [$m,$o,$metric,$a,$b,($a-$b),(100*($a-$b)/$a)]) | @tsv
' | tee summary.tsv
awk 'NR>1 && $4!=0 {if (!n++ || $6<min) min=$6; if ($6>max) max=$6}
     END {printf "%d measured runs, %.9f to %.9f s\n", n,min,max}' samples.tsv
