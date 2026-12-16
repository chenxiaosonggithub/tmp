#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run inside the log directory. Validate all groups before publishing tables.
set -euo pipefail
export LC_ALL=C
tmp=$(mktemp -d)
trap 'rm -f "$tmp"/{samples,summary}; rmdir "$tmp"' EXIT
echo 'mode,version,run,compounds,elapsed_s' > "$tmp/samples"
echo 'mode,metric,parent_s,target_s,delta_s,change_pct' > "$tmp/summary"
for m in nounix posix; do
    for v in parent target; do
        p=$v-bench-$m
        expected=absent
        if [[ $m == posix ]]; then expected=verified; fi
        awk -v mode="$m" -v version="$v" -v expected="$expected" '
            NR==1 {if ($0!="mode=" mode) exit 1; next}
            NR==2 {if ($0!="posix_negotiate=" expected) exit 1; next}
            NR==3 {if ($0!="dialect=0x311 path=cw-libsmb2-a385001c1ee8.dat bytes=1024") exit 1; next}
            NR==15 {
                if ($0!="verified 1980001 CREATE+WRITE(1024)+CLOSE including setup posix_create=" expected) exit 1
                next
            }
            {
                if (NF!=4 || $1!=(NR==4?"warmup":"sample") || $2!=NR-4 ||
                    $3!=180000 || $4!~/^[0-9]+$/ || $4+0<10000000000) exit 1
                if (NR!=4) printf "%s,%s,%d,%d,%.9f\n",mode,version,$2,$3,$4/1e9
            }
            END {if (NR!=15) exit 1}
        ' "$p.log" >> "$tmp/samples"
    done
done
[[ $(wc -l < "$tmp/samples") == 41 ]]
awk -F, '
    NR>1 {
        k=$1 SUBSEP $2
        sum[k]+=$5
        i=++n[k]
        while (i>1 && t[k,i-1]>$5) {t[k,i]=t[k,i-1]; i--}
        t[k,i]=$5+0
    }
    function result(mode,metric,p,t) {
        printf "%s,%s,%.10f,%.10f,%+.10f,%+.6f\n", mode,metric,p,t,t-p,100*(t-p)/p
    }
    END {
        split("nounix posix",m," ")
        for (i=1;i<=2;i++) {
            p=m[i] SUBSEP "parent"; tkey=m[i] SUBSEP "target"
            if (n[p]!=10 || n[tkey]!=10) exit 1
            result(m[i],"median",(t[p,5]+t[p,6])/2,(t[tkey,5]+t[tkey,6])/2)
            result(m[i],"mean",sum[p]/10,sum[tkey]/10)
        }
    }
' "$tmp/samples" >> "$tmp/summary"
mv "$tmp/samples" samples.csv
mv "$tmp/summary" summary.csv
cat summary.csv
awk -F, 'NR>1 {if(NR==2 || $5<min) min=$5; if($5>max) max=$5}
         END {printf "%d samples, min %.6f s, max %.6f s\n",NR-1,min,max}' samples.csv
