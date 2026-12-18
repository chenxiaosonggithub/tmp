# SPDX-License-Identifier: GPL-2.0-only
"""Run as root only on the dedicated qemu97 guest, once per kernel."""
import collections
import gzip
import ctypes as c
import hashlib
import json
import mmap
import os
from pathlib import Path
import random
import re
import statistics
import subprocess
import sys
import time

SIZE = 4 * 1024**2
BLOCKS = [4, 64, 1024, 4096]  # KiB
DISK = Path('/mnt/ra-ext4-1216')
FILE = DISK / 'frag-1218-4M.dat'
MOD = Path('/sys/module/ra_frag/parameters')
RA = Path('/sys/block/sda/queue/read_ahead_kb')
STATS = Path('/sys/block/sda/stat')
VM = Path('/proc/vmstat')
BUDDY = Path('/proc/buddyinfo')
TAINT = Path('/proc/sys/kernel/tainted')
TRACE = Path('/sys/kernel/tracing/instances') / f'rafrag-{os.getpid()}'
EVENTS = (
    'filemap/mm_filemap_delete_from_page_cache',
    'filemap/mm_filemap_add_to_page_cache', 'readahead/page_cache_ra_order',
    'readahead/page_cache_ra_unbounded', 'readahead/page_cache_async_ra',
    'kmem/mm_page_alloc', 'compaction/mm_compaction_try_to_compact_pages',
    'compaction/mm_compaction_begin', 'compaction/mm_compaction_end',
    'vmscan/mm_vmscan_direct_reclaim_begin', 'vmscan/mm_vmscan_direct_reclaim_end',
)
lib = c.CDLL('./read.so')
lib.read_test.argtypes = [c.c_int, c.c_void_p, c.c_size_t, c.c_size_t, c.POINTER(c.c_uint64)]
libc = c.CDLL(None, use_errno=True)
libc.mincore.argtypes = [c.c_void_p, c.c_size_t, c.c_void_p]
buf = bytearray(SIZE)
addr = c.addressof(c.c_byte.from_buffer(buf))
elapsed = (c.c_uint64 * 2)()


def check_guest():
    mount = subprocess.check_output(['findmnt', '-n', '-M', str(DISK), '-o',
                                     'SOURCE,FSTYPE,OPTIONS'], text=True).strip()
    assert mount.split()[:2] == ['/dev/sda', 'ext4'] and 'noatime' in mount
    assert os.stat(DISK).st_dev == os.makedev(8, 0)
    assert int(RA.read_text()) == 8192 and os.sysconf('SC_PAGE_SIZE') == 4096
    assert os.uname().nodename == 'gnu' and os.geteuid() == 0
    assert 3500000 < int(Path('/proc/meminfo').read_text().split()[1]) < 4200000
    assert not MOD.exists() and memstats()["oom_kill"] == 0
    os.sched_setaffinity(0, {2})
    expected = random.Random(SIZE).randbytes(SIZE)
    if not FILE.exists():
        with FILE.open('xb') as f:
            assert f.write(expected) == SIZE
            f.flush()
            os.fsync(f.fileno())
    assert FILE.read_bytes() == expected
    print(os.uname(), mount, 'inode', FILE.stat().st_ino,
          hashlib.sha256(expected).hexdigest(), 'taint', TAINT.read_text().strip())
    return hashlib.sha256(expected).digest()


def drop(fd):
    with mmap.mmap(fd, SIZE, access=mmap.ACCESS_COPY) as m:
        vec = (c.c_ubyte * (SIZE // 4096))()
        for _ in range(30):
            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
            if libc.mincore(c.addressof(c.c_byte.from_buffer(m)), SIZE, vec):
                raise OSError(c.get_errno())
            if not any(vec):
                return
            time.sleep(.01)
    raise RuntimeError('still resident', sum(vec))


def memstats():
    values = {k: int(v) for k, v in (line.split() for line in VM.read_text().splitlines())
              if k.startswith(('allocstall_', 'pgscan_', 'pgsteal_', 'compact_',
                               'pswp', 'oom_kill', 'pgmigrate_'))}
    values['allocstall'] = sum(v for k, v in values.items() if k.startswith('allocstall_'))
    return values


def setup_trace():
    (TRACE / 'tracing_on').write_text('0')
    (TRACE / 'buffer_size_kb').write_text('1024')
    for name in EVENTS:
        ev = TRACE / 'events' / name
        filt = f'common_pid == {os.getpid()}'
        if name.startswith(('filemap', 'readahead')):
            filt = f'i_ino == {FILE.stat().st_ino} && s_dev == {8 << 20}'
        if name == 'kmem/mm_page_alloc':
            filt += ' && order > 0'
        (ev / 'filter').write_text(filt)
        (ev / 'enable').write_text('1')


def parse_trace(path):
    raw = (TRACE / 'trace').read_text()
    with gzip.open(path, 'wt', compresslevel=2) as f:
        f.write(raw)
    counts = re.search(r'entries-in-buffer/entries-written: (\d+)/(\d+)', raw)
    assert counts and counts[1] == counts[2], path
    spans = sorted((int(off), 4096 << int(order)) for off, order in
                   re.findall(r'mm_filemap_add_to_page_cache: .*?ofs=(\d+) order=(\d+)', raw))
    # Reclaim can remove a page before it is consumed. Count re-insertions.
    covered = set()
    for off, n in spans:
        assert off % n == 0 and off + n <= SIZE
        covered.update(range(off, off + n, 4096))
    assert len(covered) == SIZE // 4096, (path, len(covered))
    inserted = sum(n for _, n in spans) // 4096
    deleted = sum(1 << int(order) for order in
                  re.findall(r'mm_filemap_delete_from_page_cache: .*?order=(\d+)', raw))
    return dict(folios=len(spans), hist_kib=collections.Counter(n // 1024 for _, n in spans),
                reinserted_pages=inserted - len(covered), deleted_pages=deleted,
                fallback=raw.count('page_cache_ra_unbounded:'),
                fail_orders=re.findall(r'mm_page_alloc: .*?pfn=0x0 order=(\d+)', raw),
                reclaim_orders=re.findall(r'mm_vmscan_direct_reclaim_begin: .*?order=(\d+)', raw),
                compact_orders=re.findall(r'mm_compaction_try_to_compact_pages: order=(\d+)', raw),
                scans=raw.count('mm_compaction_begin:'))


def release(order):
    if order:
        (MOD / 'sweep').write_text('0')
        assert int((MOD / 'held').read_text()) == 0
    if memstats()['oom_kill'] != 0:
        raise RuntimeError('unexpected OOM')


def read_once(order, batch, bs, trial):
    tracing = trial is None
    result = dict(order=order, batch=batch, bs=bs, trial=trial)
    with FILE.open('rb', buffering=0) as f:
        fd = f.fileno()
        drop(fd)
        if tracing:
            (TRACE / 'trace').write_text('\n')
        if order:
            (MOD / 'sweep').write_text('1')
        result['held'] = int((MOD / 'held').read_text()) if order else 0
        zones = {line.split()[3]: list(map(int, line.split()[4:]))
                 for line in BUDDY.read_text().splitlines()}
        result['zones'] = zones
        for n in (0, 2, 3, 5):
            result[f'ge{n}_kib'] = sum(count * (4 << i) for zone, z in zones.items() if zone in ('Normal', 'DMA32')
                                       for i, count in enumerate(z) if i >= n)
        assert result['ge0_kib'] > 1024**2
        before = memstats()
        sectors = int(STATS.read_text().split()[2])
        if tracing:
            (TRACE / 'tracing_on').write_text('1')
        rc = lib.read_test(fd, addr, SIZE, bs * 1024, elapsed)
        if tracing:
            (TRACE / 'tracing_on').write_text('0')
        result['sectors'] = int(STATS.read_text().split()[2]) - sectors
        after = memstats()
        with mmap.mmap(fd, SIZE, access=mmap.ACCESS_COPY) as m:
            vec = (c.c_ubyte * (SIZE // 4096))()
            if libc.mincore(c.addressof(c.c_byte.from_buffer(m)), SIZE, vec):
                raise OSError(c.get_errno())
            result['resident'] = sum(vec)
        assert rc == 0 and f.tell() == SIZE and f.read(1) == b'', (rc, f.tell())
        assert hashlib.sha256(buf).digest() == digest
    result.update({k: after[k] - v for k, v in before.items()})
    if tracing:
        release(order)
        result.update(parse_trace(out / f'{order}-{batch}-{bs}.trace.gz'))
    else:
        result.update(wall_us=elapsed[0]/1000, cpu_us=elapsed[1]/1000)
    return result


def phase(order, log):
    if order:
        (MOD / 'sweep').write_text('1')
        time.sleep(.5)
    print('order', order, 'pre-run', BUDDY.read_text().strip(), flush=True)
    for batch in (1, 2, 3):
        rng = random.Random(1218 + batch)
        rows = []
        if order:
            (MOD / 'sweep').write_text('1')
        for trial in range(-5, 41):
            for bs in rng.sample(BLOCKS, len(BLOCKS)):
                row = read_once(order, batch, bs, trial)
                print(json.dumps(row), file=log)
                if trial >= 0:
                    rows.append(row)
        log.flush()
        release(order)
        TRACE.mkdir()
        try:
            setup_trace()
            for bs in BLOCKS:
                tr = read_once(order, batch, bs, None)
                print(json.dumps(tr), file=log, flush=True)
                times = [r for r in rows if r['bs'] == bs]
                print(order, batch, bs, 'p50', round(statistics.median(r['wall_us'] for r in times)),
                      'stall', sum(r['allocstall'] for r in times), 'folios', tr['folios'],
                      'fail', tr['fail_orders'], 'reclaim', tr['reclaim_orders'],
                      'compact', tr['compact_orders'], 'scans', tr['scans'], flush=True)
        finally:
            (TRACE / 'tracing_on').write_text('0')
            (TRACE / 'events/enable').write_text('0')
            TRACE.rmdir()


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Run with assertions enabled')
    out = Path(sys.argv[1])
    out.mkdir()
    digest = check_guest()
    with (out / 'samples.jsonl').open('x') as log:
        for order in (0, 5, 3):
            if order:
                subprocess.run(['insmod', './ra_frag.ko', f'order={order}'], check=True)
            try:
                phase(order, log)
            finally:
                if order:
                    (MOD / 'sweep').write_text('0')
                    subprocess.run(['rmmod', 'ra_frag'], check=True)
                    time.sleep(.5)
                print('released', order, BUDDY.read_text().strip(), 'taint', TAINT.read_text().strip())
    assert not MOD.exists() and int(RA.read_text()) == 8192
    print('PASS')
