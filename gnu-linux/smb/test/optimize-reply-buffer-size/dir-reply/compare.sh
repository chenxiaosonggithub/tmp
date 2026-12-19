#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Usage: bash compare.sh parent.csv target.csv > summary.csv
set -euo pipefail
export LC_ALL=C
[[ $# == 2 ]] || { echo "Usage: $0 parent.csv target.csv" >&2; exit 2; }
awk -F, '
function bad(reason) {
    print FILENAME, FNR, reason > "/dev/stderr"
    failed=1
    exit 1
}
function median(a, id,   i,j,tmp,v) {
    for (i=1; i<=5; i++) {
        tmp=a[id,i]
        for (j=i-1; j>0 && v[j]>tmp; --j)
            v[j+1]=v[j]
        v[j+1]=tmp
    }
    return v[3]
}
FNR==1 {
    ++side
    if ($0 != "mode,tree,batch,finds,elapsed_us,queries,failed,uptime_s")
        bad("bad CSV header")
    next
}
{
    if (NF!=8 || $1!~/^(nounix|posix)$/ || $2!~/^(small|large)$/ ||
        $3!~/^[1-5]$/ || $4!~/^[1-9][0-9]*$/ || $5!~/^[1-9][0-9]*$/ ||
        $6!~/^[1-9][0-9]*$/ || $7!="0" || $8!~/^[0-9]+[.][0-9]+$/)
        bad("malformed row or failed query")
    if ($5<10000000)
        bad("batch shorter than 10 s")
    k=$1 "," $2
    id=k SUBSEP side
    if (++batches[id]!=$3 || $6%$4)
        bad("unexpected batch or query count")
    if (side==1)
        count[k,$3]=$4
    if ($4!=count[k,$3])
        bad("unequal number of traversals")
    if (!(k in queries))
        queries[k]=$6/$4
    if (queries[k]*$4!=$6)
        bad("queries per traversal changed")
    per_find[id,$3]=$5/$4
    seconds[id,$3]=$5/1000000
    duration[id]+=$5
    n[id]+=$4
}
END {
    if (failed) exit 1
    split("nounix,small nounix,large posix,small posix,large",keys," ")
    print "mode,tree,batches,finds_per_version,queries_per_find,parent_batch_median_s,target_batch_median_s,parent_median_ms,target_median_ms,delta_ms,delta_pct,parent_mean_ms,target_mean_ms,mean_delta_pct"
    for (i=1;i<=4;++i) {
        k=keys[i]
        b=k SUBSEP 1
        a=k SUBSEP 2
        if (batches[b]!=5 || batches[a]!=5)
            bad("missing rows")
        mb=median(per_find,b)/1000
        ma=median(per_find,a)/1000
        ab=duration[b]/n[b]/1000
        aa=duration[a]/n[a]/1000
        printf "%s,5,%d,%d,%.6f,%.6f,%.6f,%.6f,%+.6f,%+.2f,%.6f,%.6f,%+.2f\n", \
            k,n[a],queries[k],median(seconds,b),median(seconds,a), \
            mb,ma,ma-mb,100*(ma-mb)/mb,ab,aa,100*(aa-ab)/ab
    }
}' "$1" "$2"
