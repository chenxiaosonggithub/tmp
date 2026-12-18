# SPDX-License-Identifier: GPL-2.0-only
"""Summarize run.py outputs in ref/ and v2/ under the working directory."""
import csv
import gzip
import json
import math
import re
from pathlib import Path
from statistics import median, mean


def load(tag):
    p = Path(tag)
    assert (p / (tag + '.log')).read_text().strip().endswith('PASS')
    rows = [json.loads(line) for line in (p / 'samples.jsonl').read_text().splitlines()]
    assert len(rows) == 3 * 3 * 4 * 47
    assert not any(row['oom_kill'] for row in rows)
    for row in rows:
        if row['trial'] is not None:
            continue
        name = '{order}-{batch}-{bs}.trace.gz'.format(**row)
        with gzip.open(p / name, 'rt') as f:
            raw = f.read()
        counts = re.search(r'entries-in-buffer/entries-written: (\d+)/(\d+)', raw)
        assert counts and counts[1] == counts[2]
        assert row['folios'] == raw.count('mm_filemap_add_to_page_cache:')
        assert row['fallback'] == raw.count('page_cache_ra_unbounded:')
        assert row['fail_orders'] == re.findall(r'mm_page_alloc: .*?pfn=0x0 order=(\d+)', raw)
        assert row['reclaim_orders'] == re.findall(r'mm_vmscan_direct_reclaim_begin: .*?order=(\d+)', raw)
    return rows


def metrics(rows, order, bs, batches):
    selected = [r for r in rows if r['order'] == order and r['bs'] == bs and r['batch'] in batches]
    ts = [r for r in selected if r['trial'] is not None and r['trial'] >= 0]
    tr = [r for r in selected if r['trial'] is None]
    assert len(ts) == 41 * len(batches) and len(tr) == len(batches)
    wall = sorted(r['wall_us'] for r in ts)
    m = dict(p50_us=median(wall), p95_us=wall[math.ceil(.95 * len(wall)) - 1],
             p99_us=wall[math.ceil(.99 * len(wall)) - 1], max_us=max(wall),
             cpu_us=median(r['cpu_us'] for r in ts), MiB_s=4e6 / median(wall),
             stall_pct=100 * mean(r['allocstall'] > 0 for r in ts),
             extra_io_pct=100 * mean(r['sectors'] > 8192 for r in ts),
             incomplete_pct=100 * mean(r['resident'] < 1024 for r in ts),
             missing_pages=mean(1024 - r['resident'] for r in ts),
             free_min_mib=min(r['ge0_kib'] for r in ts)/1024,
             held_mib=median(r['held'] for r in ts)/256,
             insertions=median(t['folios'] for t in tr),
             trace_fallback=mean(t['fallback'] for t in tr),
             trace_failures=mean(len(t['fail_orders']) for t in tr),
             trace_reclaims=mean(len(t['reclaim_orders']) for t in tr),
             trace_reinserted_pages=mean(t['reinserted_pages'] for t in tr))
    for n in (2, 3, 5):
        key = f'ge{n}_kib'
        m[key] = median(r[key] for r in ts)
        m[f'zero{n}_pct'] = 100 * mean(r[key] == 0 for r in ts)
    for key in ('allocstall', 'pgscan_direct', 'pgsteal_direct', 'pgsteal_kswapd',
                'compact_stall', 'compact_fail', 'compact_success', 'compact_daemon_wake',
                'compact_daemon_migrate_scanned', 'pswpout', 'sectors'):
        m[key] = mean(r[key] for r in ts)
    return m


def main():
    base, opt = load('ref'), load('v2')
    with open('comparison.csv', 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['order', 'bs_kib', 'batches', 'metric', 'ref', 'v2', 'delta', 'pct'])
        for order in (0, 5, 3):
            for bs in (4, 64, 1024, 4096):
                for batches in ((1, 2, 3), (1,), (2,), (3,), (2, 3)):
                    a, b = [metrics(data, order, bs, batches) for data in (base, opt)]
                    for k, ref in a.items():
                        delta = b[k] - ref
                        writer.writerow([order, bs, ''.join(map(str, batches)), k, round(ref, 5),
                                         round(b[k], 5), round(delta, 5),
                                         round(100 * delta / ref, 3) if ref else ''])
                    if len(batches) == 3:
                        print(order, bs, *(f"{a[k]:.1f}/{b[k]:.1f}" for k in
                                          ('p50_us','p95_us','cpu_us','allocstall','insertions')))


if __name__ == '__main__':
    main()
