# SPDX-License-Identifier: GPL-2.0-only
"""Recompute wall-time and thread CPU medians for each batch and for batches 2+3."""
import csv
from statistics import median
from collections import defaultdict

samples = defaultdict(list)
for tag in ('ref','v2'):
    for i in range(1,4):
        with open(f'{tag}-{i}/times.csv') as stream:
            rows=csv.reader(stream)
            next(rows)
            for row in rows:
                ra,size,bs,trial,wall,cpu=map(int,row)
                if trial < 0:
                    continue
                key=ra,size//2**20,bs//1024
                samples[tag,i,key].append((wall/1000,cpu/1000))

with open('batches.csv','w') as f:
    w=csv.writer(f)
    w.writerow(['ra_kib','file_mib','bs_kib','batches','n_per_kernel','base_wall_us','opt_wall_us','wall_change_pct','throughput_change_pct','base_cpu_us','opt_cpu_us','cpu_change_pct'])
    keys=sorted({key for tag,i,key in samples},key=lambda k:(-k[0],k[1],k[2]))
    for key in keys:
        for batches in [(1,),(2,),(3,),(2,3),(1,2,3)]:
            def summarize(tag):
                d=[x for i in batches for x in samples[tag,i,key]]
                return len(d),*map(median,zip(*d))
            n,a,c=summarize('ref')
            m,b,d=summarize('v2')
            assert m==n
            w.writerow([*key,'+'.join(map(str,batches)),n,
                *[round(x,3) for x in [a,b,100*(b/a-1),100*(a/b-1),c,d,100*(d/c-1)]]])
