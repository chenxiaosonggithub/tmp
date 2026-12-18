# SPDX-License-Identifier: GPL-2.0-only
import csv, json, statistics as st, sys, collections, re, math
from pathlib import Path
def load(tag):
    stats = collections.defaultdict(list)
    paths = [Path(tag+'-'+str(i)) for i in (1,2,3)]
    traces = json.loads((paths[0]/'folios.json').read_text())
    for p in paths:
        assert traces == json.loads((p/'folios.json').read_text()), p
        assert 'PASS, restored' in (p/(p.name+'.log')).read_text()
        for row in csv.reader((p/'times.csv').open()):
            if row[0]=='ra_kib': continue
            ra,size,bs,i,wall,cpu = map(int,row)
            if i>=0: stats[ra,size,bs].append((wall/1000,cpu/1000))
    out={}
    for t in traces:
        key=t['ra'],t['size'],t['bs']
        assert sum(int(k)*1024*v for k,v in t['hist'].items()) == math.ceil(t['size']/4096)*4096
        for p in paths:
            raw=(p/('%s-%s-%s.trace'%key)).read_text()
            counts=re.search('entries-in-buffer/entries-written: ([0-9]+)/([0-9]+)',raw)
            assert counts[1]==counts[2]
        if key not in stats: continue
        wall,cpu=zip(*stats[key])
        assert len(wall)==3*(41 if t['size']==4*1024**2 else 17)
        out[key]=dict(folios=t['count'],large_pct=t['large_pct'],wall_us=st.median(wall),
            cpu_us=st.median(cpu),MiB_s=key[1]*1e6/(2**20*st.median(wall)),
            p25_us=st.quantiles(wall,n=4)[0],p75_us=st.quantiles(wall,n=4)[2])
    assert len(out)==14
    return out
base, opt = map(load,sys.argv[1:3])
rows=[]
for key in base:
    a,b=base[key],opt[key]
    x=dict(ra_kib=key[0],file_mib=key[1]//2**20,bs_kib=key[2]//1024)
    for k in a:
        x['base_'+k]=round(a[k],4)
        x['opt_'+k]=round(b[k],4)
        x['delta_'+k]=round(b[k]-a[k],4)
        x['change_pct_'+k]=round(100*(b[k]/a[k]-1),3) if a[k] else None
    print('%4d %2d %4d f %4d -> %3d | us %6.1f -> %6.1f (%+.1f%%) | CPU %6.1f -> %6.1f (%+.1f%%) | MiB/s %4.0f -> %4.0f (%+.1f%%)'%(
        *list(x.values())[:3],a['folios'],b['folios'],a['wall_us'],b['wall_us'],x['change_pct_wall_us'],
        a['cpu_us'],b['cpu_us'],x['change_pct_cpu_us'],a['MiB_s'],b['MiB_s'],x['change_pct_MiB_s']))
    rows.append(x)
with open(sys.argv[3],'w') as f:
    w=csv.DictWriter(f,rows[0].keys())
    w.writeheader()
    w.writerows(rows)
