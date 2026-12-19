#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
cd "$(dirname "$0")"
sha256sum -c workload.sha256 >&2
cmp <(sed -n '2,5p' parent-artifacts.txt) <(sed -n '2,5p' target-artifacts.txt)
cmp <(sed '2d' parent-client.txt) <(sed '2d' target-client.txt)
cmp <(sed '2d;4d;5d' parent-server.txt) <(sed '2d;4d;5d' target-server.txt)
for v in parent target; do
    for kind in client server; do
        modhash=$(awk 'NR==4 {print $1}' "$v-$kind.txt")
        grep -q "^$modhash " "$v-artifacts.txt"
    done
    buildid=$(awk '/^Module Build ID/ {print $4}' "$v-server.txt")
    grep -q "Build ID: $buildid$" "$v-artifacts.txt"
done
[[ $(sed -n '5p' parent-server.txt) != "$(sed -n '5p' target-server.txt)" ]]
for v in parent target; do
    for m in nounix posix; do
        d=$v-$m
        grep -qx 'cmp PASS' "$d.log"
        grep -qx 'UNMOUNTED' "$d.log"
        grep -qx 'loops=60 calls_per_run=60000 ioctl_delta=720000 expected=720000 failed_delta=0' "$d/ioctls.txt"
        [[ $(grep -cx PASS "$d/checks") -eq 6 ]]
        [[ $(cut -d' ' -f1 "$d/source.sha256") == $(sha256sum input.bin | cut -d' ' -f1) ]]
        grep -qx '0 session 0 share reconnects' "$d/after.stats"
        jq -e '.results[0] | (.times | length == 5) and all(.exit_codes[]; . == 0) and (.min > 10)' "$d/time.json" >/dev/null
    done
done
for m in nounix posix; do
    cmp "parent-$m/mount.txt" "target-$m/mount.txt"
    jq -s --arg mode "$m" '
        def delta($p;$t): {parent_s:$p, target_s:$t, difference_s:($t-$p), change_pct:(100*($t-$p)/$p)};
        .[0].results[0] as $p | .[1].results[0] as $t |
        {mode:$mode, copies_per_run:60000, median:delta($p.median;$t.median),
         mean:delta($p.mean;$t.mean), parent:$p, target:$t}' \
        "parent-$m/time.json" "target-$m/time.json"
done | jq -s '.' > comparison.json
jq -r '(["mode","metric","parent_s","target_s","difference_s","change_pct"],
    (.[] as $r | ("median","mean") as $m | $r[$m] |
        [$r.mode,$m,.parent_s,.target_s,.difference_s,.change_pct])) | @tsv' comparison.json

# SMB2_IOCTL is 0x0b. Include the warmup in both snapshots.
{
    printf 'mode\tparent_s\ttarget_s\tdifference_s\tchange_pct\n'
    for m in nounix posix; do
        awk -v name="$m" '
          /Time units are jiffies/ && !/1000 per second/ {exit 1}
          $1 == "11" {n[++i]=$2; t[i]=$3}
          END {
              if (i != 4 || n[2]-n[1] != 720000 || n[4]-n[3] != 720000) exit 1
              p=(t[2]-t[1])/1000; q=(t[4]-t[3])/1000
              printf "%s\t%.3f\t%.3f\t%.3f\t%.2f\n", name,p,q,q-p,100*(q-p)/p
          }' "parent-$m/"{before,after}.stats "target-$m/"{before,after}.stats
    done
} > ioctl.tsv
