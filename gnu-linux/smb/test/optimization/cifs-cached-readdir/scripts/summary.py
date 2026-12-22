#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Verify the complete experiment before summarizing the timed runs."""
import csv
from collections import defaultdict
from hashlib import sha256
import json
from math import expm1, log
from pathlib import Path
from statistics import median, mean
import sys

from plan import plan
from stats import interval

if not __debug__:
    raise SystemExit("Run without -O")
d = Path(__file__).resolve().parents[1]
r = Path(sys.argv[1]) if len(sys.argv)>1 else d/"results"
logs = r/"logs"
ml = (r/"modules.log").read_text().splitlines()
tools = (r/"tools.log").read_text() + (r/"repeat-tools.log").read_text() + (r/"single-tools.log").read_text()
# The archived baseline and the reworded parent have identical trees.
bases = {(d / "results" / name).read_text().strip() for name in ("base.txt", "tested-base.txt")}
assert (r/"kernel.rc").read_text().strip() == "build_rc=0"
assert bases.intersection(ml)
assert any(l.startswith(sha256((d/"client.patch").read_bytes()).hexdigest()) for l in ml)
for obj in ("cached_dir", "readdir"):
    hashes = [l.split()[0] for l in ml if l.endswith("/"+obj+".text")]
    assert len(hashes) == 2 and hashes[0] == hashes[1]
versions = {}
def module(line, tag):
    date, name, ver, digest, file = line.split()
    assert tag == name and file == tag+".ko"
    assert versions.setdefault(tag, (ver,digest)) == (ver,digest)
    assert any(l.startswith(digest+"  ") and l.endswith("/"+file) for l in ml)
sl = (logs/"server.log").read_text().splitlines()
assert "7.4.0-rc6+ 4 CPUs" in sl[0] and "create /tmp/s_test/mf-bench 32768" in sl
module(next(l for l in sl if l.endswith("server-fixed.ko")), "server-fixed")
expected_hash = sha256(b"".join(b"%08d\n" % i for i in range(32768))).hexdigest()
names = set()
records = defaultdict(dict)
samples, workers, pairs, overall = [], [], [], []
mix = [4096,8192,12288,16384,24576,32768,49152,65536]

def validate_sample(folder, n, tag, order, case, content, clock, queries):
    src = folder/f"{n}-{tag}-{case}.json"
    assert src.read_text().strip() == content
    v = json.loads(content)
    mode, jobs = case.split("-")
    jobs = int(jobs)
    w = v["workers"]
    assert (v["mode"],v["jobs"],v["seconds"]) == (mode,jobs,11)
    assert len(w) == len({a["pid"] for a in w}) == jobs
    for i,a in enumerate(w):
        elapsed = a["stop_ns"]-a["start_ns"]
        size = mix[i] if mode=="mixed" else 32768 if mode=="dir32" else 1048576 if mode=="dir1m" else 0
        assert elapsed>=11_000_000_000 and a["scans"]>0 and a["cpu_us"]>0
        assert a["buf"]==size
        workers.append([folder.name,case,n,order,tag,i,a["pid"],size,elapsed/1e9,
                        a["scans"],a["scans"]*1e9/elapsed,a["cpu_us"]/1e6])
    t = max(a["stop_ns"] for a in w) - min(a["start_ns"] for a in w)
    overlap = min(a["stop_ns"] for a in w) - max(a["start_ns"] for a in w)
    assert t == v["elapsed_ns"] and t >= 11_000_000_000
    assert overlap == v["overlap_ns"] and overlap > 10_000_000_000
    assert sum(a["scans"] for a in w) == v["scans"]
    assert sum(a["cpu_us"] for a in w) == v["cpu_us"]
    assert 0 < v["p50_ns"] <= v["p95_ns"] <= v["p99_ns"] <= t
    rate = v["scans"]*1e9/t
    v["rate"] = rate
    v["cpu_ms"] = v["cpu_us"]/1000/v["scans"]
    v["first"] = order == 1
    v["worst_rate"] = min(a["scans"]*1e9/(a["stop_ns"]-a["start_ns"]) for a in w)
    assert tag not in records[folder.name,case,n]
    records[folder.name,case,n][tag] = v
    samples.append([folder.name,case,n,order,tag,clock,jobs,queries,t/1e9,overlap/1e9,
                    v["scans"],rate,1000/rate,v["p50_ns"]/1e6,v["p95_ns"]/1e6,
                    v["p99_ns"]/1e6,v["cpu_ms"],v["worst_rate"]])

def group(label):
    root = logs/label
    lines = (root/"client.log").read_text().splitlines()
    assert "7.4.0-rc6+ 4 CPUs" in lines[0] and "GNU coreutils" in lines[2]
    assert lines[-1] == "exit=0", lines[-1]
    rows = list(plan(label))
    h = sha256("".join(" ".join(map(str,row))+"\n" for row in rows).encode()).hexdigest()
    assert h in tools and f"{h}  {label}.plan" in lines
    for name in ("scan","interleave"):
        digest, = [s.split()[0] for s in lines if s.endswith("  "+name)]
        assert digest in tools
    data = iter(lines[7:])
    def cache():
        assert next(data) == "valid dirents, dirents: 32768 entries, 5799936 bytes"
    def verify():
        status, count, sorted_hash, raw_hash = next(data).split()
        assert (status, count, sorted_hash) == ("verified","32768",expected_hash)
        names.add(raw_hash)
    for pos,(n,tag,*cases) in enumerate(rows):
        assert next(data) == f"start {n} {tag} "+" ".join(cases)
        module(next(data),tag)
        mount = next(data)
        assert all(x in mount for x in ("/test cifs ","vers=3.1.1","cache=none","nosharesock","bsize=1048576"))
        cache()
        verify()
        if n == 1:
            assert json.loads(next(data)) == {"readers":8,"files":32768,"checks":"ok"}
        for case in cases:
            line = next(data)
            assert line.startswith(f"run {n} {tag} {case} ")
            content = next(data)
            kind, before, arrow, after = next(data).split()
            assert (kind,arrow) == ("QueryDirectories","->") and before == after
            num,failed = map(int,before.split(","))
            assert num>0 and failed==0
            cache()
            validate_sample(root,n,tag,pos%2+1,case,content,line.split()[-1],num)
        verify()
        assert next(data) == "empty, create, rename, unlink, reopen ok"
    assert list(data) == ["exit=0"]
    assert len(list(root.glob("*.json"))) == sum(len(row)-2 for row in rows)

def change(a,b):
    return 100*(b/a-1)

def paired(xs):
    return 100*expm1(mean(xs))

def summarize(label,case):
    items = [(g,n,record) for (g,key,n),record in records.items()
             if key == case and (g == label or label == "combined")]
    group = [record for g,n,record in items]
    n = len(group)
    assert n >= 4 and n % 2 == 0
    before, after = [], []
    ds, cpu, p50, p95, p99, worst = [], [], [], [], [], []
    orders = {"base":[], "resume":[]}
    for i,row in enumerate(group,1):
        a,b = row["client-base"],row["client-resume"]
        assert a["first"] != b["first"]
        first = "base" if a["first"] else "resume"
        orders[first].append(log(b["rate"]/a["rate"]))
        before.append(a)
        after.append(b)
        for vals,key in ((ds,"rate"),(cpu,"cpu_ms"),(p50,"p50_ns"),(p95,"p95_ns"),(p99,"p99_ns"),(worst,"worst_rate")):
            vals.append(log(b[key]/a[key]))
        if label == "combined":
            continue
        pairs.append([label,case,i,first,a["rate"],b["rate"],b["rate"]-a["rate"],
                      change(a["rate"],b["rate"]),100*(1-a["rate"]/b["rate"]),
                      change(a["cpu_ms"],b["cpu_ms"]),change(a["p95_ns"],b["p95_ns"]),
                      change(a["p99_ns"],b["p99_ns"]),change(a["worst_rate"],b["worst_rate"])])
    assert all(len(x)==n//2 for x in orders.values())
    blocks = [mean(ds[i:i+2]) for i in range(0,n,2)]
    def med(key):
        return [median(o[key] for o in vals) for vals in (before, after)]
    a,b = med("rate")
    cost = [median(1000/o["rate"] for o in vals) for vals in (before,after)]
    row = [label,case,n,a,b,change(a,b),*cost,100*(1-cost[1]/cost[0]),*interval(ds),
           *interval(blocks),sum(x>0 for x in ds),*[paired(x) for x in orders.values()],
           *med("cpu_ms"),*interval(cpu),*[x/1e6 for x in med("p50_ns")],*interval(p50),
           *[x/1e6 for x in med("p95_ns")],*interval(p95),*[x/1e6 for x in med("p99_ns")],
           *interval(p99),*interval(worst),*[x/1e9 for x in med("elapsed_ns")]]
    overall.append(row)
    print(label,case,n,"rate %.2f -> %.2f, paired %+.2f%% CI [%+.2f,%+.2f] lower %+.2f%%"
          % (a,b,*interval(ds)), "CPU %+.2f%% p95 %+.2f%% p99 %+.2f%%"%(paired(cpu),paired(p95),paired(p99)))

def save(name,fields,rows):
    with (r/(name+".csv")).open("w",newline="") as f:
        writer = csv.writer(f,lineterminator="\n")
        writer.writerow(fields.split())
        for row in rows:
            assert len(row)==len(fields.split()), (len(row), len(fields.split()))
            writer.writerow([f"{x:.9f}" if isinstance(x,float) else x for x in row])

for label in ("ls","direct","confirm","single"):
    group(label)
assert len(names)==1 and len(set(versions.values()))==3
for label in ("ls","direct","confirm","single","combined"):
    for case in sorted({case for g,case,n in records if g == label or label == "combined"}):
        summarize(label,case)
save("samples","group case pair order module clock jobs query_count elapsed_s overlap_s scans scans_s "
     "s_per_1000 p50_ms p95_ms p99_ms cpu_ms_scan slowest_worker_sps",samples)
save("workers","group case pair order module slot pid buf elapsed_s scans scans_s cpu_s",workers)
save("pairs","group case pair first base_sps opt_sps delta_sps rate_pct time_saved_pct cpu_pct p95_pct "
     "p99_pct slowest_worker_pct",pairs)
save("summary","group case pairs base_sps opt_sps rate_pct base_s_per_1000 opt_s_per_1000 reduction_pct "
     "paired_pct ci_low ci_high lower_one_sided block_pct block_low block_high block_lower_one_sided "
     "faster base_first_pct resume_first_pct base_cpu_ms opt_cpu_ms cpu_pct cpu_low cpu_high cpu_lower_one_sided "
     "base_p50_ms opt_p50_ms p50_pct p50_low p50_high p50_lower_one_sided base_p95_ms opt_p95_ms "
     "p95_pct p95_low p95_high p95_lower_one_sided base_p99_ms opt_p99_ms p99_pct p99_low p99_high "
     "p99_lower_one_sided slowest_worker_pct slowest_low slowest_high slowest_lower_one_sided base_wall_s opt_wall_s",overall)
print("samples",len(samples),"pairs",len(pairs),"worker windows",len(workers),
      "min elapsed",min(s[8] for s in samples),"min overlap",min(s[9] for s in samples))
print("full scans",sum(s[10] for s in samples),"ls",sum(s[10] for s in samples if s[0]!="direct"))
