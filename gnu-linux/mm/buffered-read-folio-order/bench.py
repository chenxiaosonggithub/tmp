# SPDX-License-Identifier: GPL-2.0-only
"""Run in the guest as root on the mounted, dedicated ext4 test disk."""
import collections, ctypes as c, csv, hashlib, json, mmap, os, random, re
import statistics as st, subprocess, sys, time
from pathlib import Path

k = 1024
M = k * k
disk = Path('/mnt/ra-ext4-1216')
queue = Path('/sys/block/sda/queue/read_ahead_kb')
original = queue.read_text().strip()
info = subprocess.check_output(['findmnt','-M',str(disk),'-n','-o','SOURCE,FSTYPE,OPTIONS'],text=True)
assert info.split()[:2] == ['/dev/sda','ext4'] and os.sysconf('SC_PAGE_SIZE') == 4096
assert os.stat(disk).st_dev == os.makedev(8,0) and int(original)==8192
out = Path(sys.argv[1])
out.mkdir()
os.sched_setaffinity(0, {2})
lib = c.CDLL('./read.so')
lib.read_test.argtypes = [c.c_int, c.c_void_p, c.c_size_t, c.c_size_t, c.POINTER(c.c_uint64)]
libc = c.CDLL(None, use_errno=True)
libc.mincore.argtypes = [c.c_void_p,c.c_size_t,c.c_void_p]
print(info.strip(),os.uname(),flush=True)
data = {}
for size in (4*M, 64*M, 119*k + 37):
    path = disk / ('cold-%d.dat'%size)
    expected = random.Random(size).randbytes(size)
    if not path.exists():
        with path.open('xb') as f:
            assert f.write(expected) == size
            f.flush()
            os.fsync(f.fileno())
    assert path.read_bytes() == expected
    digest=hashlib.sha256(expected).hexdigest()
    print(path, path.stat().st_ino, digest,flush=True)
    data[size] = (path,digest)
    del expected
buf = bytearray(68*M)
addr = c.addressof(c.c_byte.from_buffer(buf))
elapsed = (c.c_uint64*2)()
def drop(fd,size):
    # Never touch this mapping. mincore checks actual pre-read residency.
    with mmap.mmap(fd,size,access=mmap.ACCESS_COPY) as m:
        vec=(c.c_ubyte*((size+4095)//4096))()
        for _ in range(20):
            os.posix_fadvise(fd,0,0,os.POSIX_FADV_DONTNEED)
            if libc.mincore(c.addressof(c.c_byte.from_buffer(m)),size,vec):
                raise OSError(c.get_errno())
            if not any(vec):
                return
            time.sleep(.01)
    raise RuntimeError('still resident',sum(vec))
def readrun(size,bs,tr=None):
    path,digest=data[size]
    with path.open('rb',buffering=0) as f:
        fd=f.fileno()
        drop(fd,size)
        if tr:
            (tr/'trace').write_text('\n')
            (tr/'tracing_on').write_text('1')
        rc=lib.read_test(fd,addr,size,bs,elapsed)
        if tr: (tr/'tracing_on').write_text('0')
        assert rc==0 and f.tell()==size and f.read(1)==b'', (rc, f.tell())
        assert hashlib.sha256(memoryview(buf)[:size]).hexdigest()==digest
        return tuple(elapsed)
def trace(size,bs,ra):
    tr=Path('/sys/kernel/tracing/instances/ra1216-%d'%os.getpid())
    path,_=data[size]
    tr.mkdir()
    try:
        (tr/'tracing_on').write_text('0')
        (tr/'buffer_size_kb').write_text('4096')
        for name in ('filemap/mm_filemap_add_to_page_cache','readahead/page_cache_ra_order','readahead/page_cache_async_ra','readahead/page_cache_ra_unbounded'):
            event=tr/'events'/name
            (event/'filter').write_text('i_ino == %d && s_dev == %d'%(path.stat().st_ino,8<<20))
            (event/'enable').write_text('1')
        readrun(size,bs,tr)
        raw=(tr/'trace').read_text()
        (out/('%s-%s-%s.trace'%(ra,size,bs))).write_text(raw)
    finally:
        (tr/'tracing_on').write_text('0')
        (tr/'events/enable').write_text('0')
        tr.rmdir()
    spans=sorted((int(off),4096<<int(order)) for off,order in re.findall(r'mm_filemap_add_to_page_cache: .*?ofs=(\d+) order=(\d+)',raw))
    end=0
    for off,n in spans:
        assert off==end and off%n==0, (off,end)
        end+=n
    assert end==((size+4095)//4096)*4096, (end,size,raw[:440])
    hist=collections.Counter(n//1024 for _,n in spans)
    windows=re.findall(r'page_cache_ra_order: .*?index=(\d+) order=(\d+) size=(\d+) async_size=(\d+) ra_pages=(\d+)',raw)
    assert windows and int(windows[0][-1])*4==ra
    triggers=[int(x) for x in re.findall(r'page_cache_async_ra: .*?index=(\d+)',raw)]
    first=list(map(int,windows[0]))
    if first[2]*4096 < size:
        assert triggers and triggers[0]==first[2]-first[3], (first,triggers)
    else:
        assert not triggers
    return dict(triggers=triggers,ra=ra, size=size, bs=bs, count=len(spans), hist=dict(sorted(hist.items())),
                large_pct=100-100*hist[4]*4096/end, windows=windows,
                fallback=raw.count('page_cache_ra_unbounded:'))
def correctness():
    path,_=data[4*M]
    ref=path.read_bytes()
    for off,n in [(0,1),(4095,2),(4096,M),(123,1024*k+13),(4*M-37,M),(4*M,4096)]:
        with path.open('rb',buffering=0) as f:
            fd=f.fileno()
            drop(fd,4*M)
            assert os.pread(fd,n,off)==ref[off:off+n]
            assert os.pread(fd,4*M,0)==ref
    with path.open('rb',buffering=0) as f:
        fd=f.fileno()
        drop(fd,4*M)
        os.posix_fadvise(fd,0,0,os.POSIX_FADV_RANDOM)
        assert os.pread(fd,4096,5*4096)==ref[5*4096:6*4096]
    with path.open('rb',buffering=0) as f:
        assert f.read(4*M)==ref
    with path.open('rb',buffering=0) as f:
        drop(f.fileno(),4*M)
        with mmap.mmap(f.fileno(),4*M,access=mmap.ACCESS_READ) as m:
            m.madvise(mmap.MADV_SEQUENTIAL)
            assert m[:]==ref
    print('correctness OK',flush=True)
records=[]
def bench(ra,w):
    if int(queue.read_text()) != ra:
        queue.write_text(str(ra))
    assert int(queue.read_text())==ra
    correctness()
    cases=[(4*M,bs*k) for bs in (4,64,100,1024,1028,4096)] + [(64*M,M)]
    for size,bs in cases+[(119*k+37,M)]:
        row=trace(size,bs,ra)
        records.append(row)
        print('TRACE',ra,size,bs,row['count'],row['hist'],row['fallback'],flush=True)
    (out/'folios.json').write_text(json.dumps(records,indent=2))
    # No event tracing in warmups or timed trials. New file description every time.
    rng=random.Random(6817)
    rows=collections.defaultdict(list)
    for i in range(-5,41):
        order=cases.copy()
        rng.shuffle(order)
        for size,bs in order:
            if size>4*M and i>=17: continue
            wall,cpu=readrun(size,bs)
            w.writerow([ra,size,bs,i,wall,cpu])
            if i>=0: rows[size,bs].append((wall,cpu))
    for size,bs in cases:
        wall,cpu=zip(*rows[size,bs])
        print('MEDIAN',ra,size,bs,len(wall),'wall_us',round(st.median(wall)/1000,1),'cpu_us',round(st.median(cpu)/1000,1),'MiB/s',round(size/M*1e9/st.median(wall),1),flush=True)
try:
    with (out/'times.csv').open('w') as f:
        w=csv.writer(f)
        w.writerow(['ra_kib','file_bytes','read_bytes','trial','wall_ns','cpu_ns'])
        for ra in (8192,128):
            bench(ra,w)
            f.flush()
finally:
    if queue.read_text().strip()!=original: queue.write_text(original)
print('PASS, restored read_ahead_kb',queue.read_text().strip(),flush=True)
