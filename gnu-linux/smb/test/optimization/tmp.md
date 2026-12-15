
# cifs: use small request buffers for short SMB2 QUERY_INFO

```sh
mount -t cifs //192.168.53.210/test /mnt \
    -o username=root,vers=3.1.1,nounix,actimeo=0,nohandlecache

src=~
statbin=$(command -v gnustat || command -v stat)

(
    set -e
    export LC_ALL=C

    d=$(mktemp -d /mnt/query.XXXXXX)
    cd "$d"

    # 准备测试数据
    printf hello > f
    rsync -a "$src/fs/" fs/
    rsync -a fs/ "$src/copy/"
    sleep 2

    # 测试 stat、statfs、rsync
    hyperfine --shell=none --warmup 1 --runs 5 \
        --export-json "$src/time.json" \
        -n stat "$statbin --cached=never -c %s -- $(printf 'f %.0s' {1..10000})" \
        -n statfs "$statbin -f -c %a -- $(printf '. %.0s' {1..10000})" \
        -n rsync "rsync -a $src/copy/ fs/"

    jq '.results[] | {command, median, mean}' "$src/time.json"

    cd /
    rm -r "$d"
)


{
  "command": "stat",
  "median": 7.962512081,
  "mean": 7.896035728799999
}
{
  "command": "statfs",
  "median": 10.284318868,
  "mean": 10.0545998152
}
{
  "command": "rsync",
  "median": 2.066101132,
  "mean": 2.0621616784
}

{
  "command": "stat",
  "median": 7.7988349800000005,
  "mean": 7.802405854600001
}
{
  "command": "statfs",
  "median": 10.185361508,
  "mean": 10.1316994112
}
{
  "command": "rsync",
  "median": 2.050203862,
  "mean": 2.0393436662
}
```

# ksmbd: bound variable IOCTL replies by MaxOutputResponse

```sh
mount -t cifs //192.168.53.210/test /mnt \
    -o username=root,vers=3.1.1,nounix,nohandlecache,closetimeo=0

d=$(mktemp -d /mnt/ioctl.XXXXXX)
cd "$d"

dd if=/dev/urandom of=sparse bs=1M count=3 conv=fsync status=none
fallocate -p -o 1M -l 1M sparse

python3 <<'PY'
import fcntl
import os
import statistics
import struct
import timeit

M = 1 << 20
fd = os.open("sparse", os.O_RDONLY)

# 避免未识别稀疏文件导致误测
if os.lseek(fd, M, os.SEEK_DATA) != 2*M or \
   os.lseek(fd, 0, os.SEEK_HOLE) != M:
    raise SystemExit("Sparse file not detected")

FS_IOC_FIEMAP = 0xC020660B
req = bytearray(32 + 2*56)
struct.pack_into("=QQIIII", req, 0, 0, 3*M, 0, 0, 2, 0)

for name, fn in [
    ("SEEK_DATA", lambda: os.lseek(fd, M, os.SEEK_DATA)),
    ("SEEK_HOLE", lambda: os.lseek(fd, 0, os.SEEK_HOLE)),
    ("FIEMAP",    lambda: fcntl.ioctl(fd, FS_IOC_FIEMAP, req)),
]:
    t = timeit.repeat(fn, number=10000, repeat=6)[1:]
    print(f"{name:9s}  median {statistics.median(t):.3f} s  "
          f"mean {statistics.mean(t):.3f} s", flush=True)

os.close(fd)
PY

cd
rm -rf $d

SEEK_DATA  median 8.373 s  mean 8.294 s
SEEK_HOLE  median 8.672 s  mean 8.541 s
FIEMAP     median 4.360 s  mean 4.434 s

SEEK_DATA  median 8.870 s  mean 8.836 s
SEEK_HOLE  median 8.559 s  mean 8.543 s
FIEMAP     median 4.258 s  mean 4.212 s
```

# ksmbd: use the small WRITE reservation in compound replies

```sh

```