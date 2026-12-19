#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Usage: bash compare.sh [RESULTS_ROOT] >summary.json 2>counts.txt
set -euo pipefail
export LC_ALL=C
cd "${1:-$(dirname "$0")}"

for mode in nounix posix; do
    for version in parent target; do
        dir="$mode/$version"
        if [[ -f $dir/mode.txt ]]; then
            grep -Fxq "$mode" "$dir/mode.txt"
        else
            grep -Fxq "$mode" "$dir/cifs-vm.txt"
        fi
        for name in small large; do
            awk -v title="$dir/$name" '
                NR == FNR {before[$1]=$2; err[$1]=$4; next}
                {diff[$1]=$2-before[$1]; failures+=$4-err[$1]}
                END {
                    printf "%s  QueryInfos=%d  Creates=%d  Closes=%d  failed=%d\n",
                        title, diff["QueryInfos:"], diff["Creates:"], diff["Closes:"], failures
                    if (NR != 6 || failures || diff["QueryInfos:"] < 65536*2*6 ||
                        diff["Creates:"] != diff["Closes:"]) exit 1
                }' "$dir/$name."{before,after}.stats >&2
        done
        jq -se '
            .[0].results == (.[1].results + .[2].results) and
            (.[0].results | map(.command)) == ["small","large"] and
            all(.[0].results[];
                (.times | length) == 5 and (.exit_codes | length) == 5 and
                all(.exit_codes[]; . == 0) and all(.times[]; . > 0) and
                .median == (.times | sort | .[2]) and
                ((.mean - ((.times | add)/5)) | fabs) < 1e-7)
        ' "$dir"/{time,small,large}.json >/dev/null
    done
done

jq -s '
    def change($p;$t): {
        parent_s:$p, target_s:$t, delta_s:($t-$p), delta_pct:(100*($t-$p)/$p)
    };
    def compare($mode;$before;$after):
        $before.results[] as $p | $after.results[] as $t |
        select($p.command == $t.command) |
        {mount:$mode, command:$p.command, bytes:(if $p.command=="small" then 96 else 660 end),
         median:change($p.median;$t.median), mean:change($p.mean;$t.mean),
         parent_times_s:$p.times, target_times_s:$t.times,
         minimum_s:([$p.times[], $t.times[]] | min)};
    [compare("nounix";.[0];.[1]), compare("posix";.[2];.[3])]
' nounix/{parent,target}/time.json posix/{parent,target}/time.json
