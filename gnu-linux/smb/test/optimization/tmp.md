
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

# ksmbd: size directory replies by the requested output length

```sh
# client
mount -t cifs //192.168.53.210/test /mnt -o username=root,vers=3.1.1,nounix,nohandlecache
mount -t cifs //192.168.53.210/test /mnt -o username=root,vers=3.1.1,posix,nohandlecache

# server
# d=$(mktemp -d ./ksmbd.XXXXXX)
d=/tmp/s_test
cd $d
echo "$d"
mkdir "$d"/{small,large}
# 2000 个小目录，每个目录包含一个文件
mkdir "$d"/small/d{0001..2000}
touch "$d"/small/d{0001..2000}/file
# 一个大目录，包含 10000 个文件
touch "$d"/large/f{00001..10000}

# client
d=/mnt
cd "$d" || exit 1
(
    set -e
    export LC_ALL=C
    tmp=$(mktemp)
    trap 'rm -- "$tmp"' EXIT

    # Test small directories
    for i in {1..5}; do
        /usr/bin/time -f 'find small %e s' -a -o "$tmp" \
            find "$d/small" > /dev/null
        tail -n 1 "$tmp"
    done

    # Test large directory
    for i in {1..5}; do
        /usr/bin/time -f 'find large %e s' -a -o "$tmp" \
            find "$d/large" > /dev/null
        tail -n 1 "$tmp"
    done

    # Print median and average
    echo
    for name in small large; do
        awk -v name="$name" '$2 == name {print $3}' "$tmp" |
            sort -n | awk -v name="$name" '
                { sum += $1 }
                NR == 3 { median = $1 }
                END {
                    printf "find %-5s  median %.3f s  average %.3f s\n",
                           name, median, sum / NR
                }'
    done
)
```

```
find small  median 5.180 s  average 5.106 s
find large  median 0.150 s  average 0.152 s

find small  median 4.030 s  average 3.972 s
find large  median 0.170 s  average 0.170 s
```

# ksmbd: use a small reply buffer for standalone security queries

```sh
# server
(
    set -e
    d=/tmp/s_test/acl-bench
    mkdir -m 700 "$d"
    touch "$d"/{small,large}
    setfacl -b "$d"/{small,large}

    # 添加 17 个用户 ACL
    printf 'u:%s:---\n' {30001..30017} |
        setfacl -M - "$d/large"

    getfacl -cn "$d/large"
)
getfacl -cn small
getfacl -cn large

# client
dnf install -y attr hyperfine jq
mount -t cifs //192.168.53.210/test /mnt \
    -o username=root,vers=3.1.1,nounix,nohandlecache

cd /mnt/acl-bench
getfattr --only-values -n system.smb3_acl small | wc -c
getfattr --only-values -n system.smb3_acl large | wc -c

exec 8<small
exec 9<large
out=/tmp
hyperfine --shell=none --warmup 1 --runs 5 \
    --export-json "$out/time.json" \
    -n small "getfattr --only-values -n system.smb3_acl -- $(printf 'small %.0s' {1..10000})" \
    -n large "getfattr --only-values -n system.smb3_acl -- $(printf 'large %.0s' {1..10000})"
jq '.results[] | {command, times, median, mean}' "$out/time.json"
exec 8<&-
exec 9<&-


{
  "command": "small",
  "times": [
    12.687588814,
    11.415903861,
    11.782764528,
    11.835791861,
    12.382734568
  ],
  "median": 11.835791861,
  "mean": 12.020956726400001
}
{
  "command": "large",
  "times": [
    12.578623797,
    12.620595758,
    12.807613575,
    12.476428471,
    12.045621622
  ],
  "median": 12.578623797,
  "mean": 12.5057766446
}


{
  "command": "small",
  "times": [
    9.708756981,
    9.840769983,
    9.540408852,
    10.361938371,
    10.164559246
  ],
  "median": 9.840769983,
  "mean": 9.9232866866
}
{
  "command": "large",
  "times": [
    10.038107011,
    10.333001023,
    10.041475431,
    10.815604102,
    10.336627087
  ],
  "median": 10.333001023,
  "mean": 10.312962930800001
}

```

# ksmbd: use small reply buffers for fixed-size FSCTLs

```sh
# client
mount -t cifs //192.168.53.210/test /mnt \
    -o username=root,vers=3.1.1,nounix,nohandlecache

d=$(mktemp -d /mnt/copy.XXXXXX)
cd "$d"

dd if=/dev/urandom of=src bs=4096 count=1000 conv=fsync status=none

args=$(awk 'BEGIN {
    for (i = 0; i < 1000; i++)
        printf " -c \"copy_range -s %d -d %d -l 4096 src\"", i*4096, i*4096
}')

grep 'IOCTLs:' /proc/fs/cifs/Stats

hyperfine --shell=bash --warmup 1 --runs 5 \
    --prepare 'dd if=/dev/zero of=dst bs=4096 count=1000 conv=fsync status=none' \
    --export-json /tmp/time.json \
    -n copy_file_range \
    "for i in {1..10}; do xfs_io $args dst || exit 1; done"

grep 'IOCTLs:' /proc/fs/cifs/Stats

cmp src dst && echo PASS

cd /
rm -r "$d"
umount /mnt

jq '.results[] | {command, median, mean}' "tmp/time.json"

{
  "command": "copy_file_range",
  "median": 13.13435339334,
  "mean": 13.06635516194
}

{
  "command": "copy_file_range",
  "median": 9.98061307356,
  "mean": 9.98022963816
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

# ksmbd: limit stream information replies to the requested length

```sh
# server
dnf install -y attr

d=/tmp/s_test/stream-bench
mkdir -p "$d"
touch "$d"/{plain,named}

# 添加两个命名流
setfattr -n 'user.DosStream.one:$DATA' -v abc "$d/named"
setfattr -n 'user.DosStream.two:$DATA' -v def "$d/named"

# client
mount -t cifs //192.168.53.210/test /mnt \
    -o username=root,vers=3.1.1,nounix,nohandlecache

cd /mnt/stream-bench

python3 - <<'PY'
import fcntl, statistics, struct, time

CIFS_QUERY_INFO = 0xc018cf07
hdr = struct.pack("=6I", 1, 22, 0, 0, 16384, 0)
buf = bytearray(len(hdr) + 16384)

def batch(fd):
    start = time.perf_counter()
    for _ in range(10000):
        buf[:len(hdr)] = hdr
        fcntl.ioctl(fd, CIFS_QUERY_INFO, buf, True)
    return time.perf_counter() - start

for name in ("plain", "named"):
    with open(name, "rb") as f:
        fd = f.fileno()
        batch(fd)  # warmup
        times = [batch(fd) for _ in range(5)]
    print(f"{name}  median {statistics.median(times):.3f} s  "
          f"mean {statistics.mean(times):.3f} s")
PY

cd /
umount /mnt

plain  median 9.063 s  mean 9.190 s
named  median 9.148 s  mean 9.140 s

plain  median 6.045 s  mean 6.075 s
named  median 5.972 s  mean 5.974 s
```

# ksmbd: bound compound reply space for short reads

```sh
# client
dnf install -y cifs-utils python3 hyperfine jq

(
    set -e
    export LC_ALL=C

    mount -t cifs //192.168.53.210/test /mnt \
        -o username=root,vers=3.1.1,nounix,mfsymlinks,nohandlecache,actimeo=0

    d=$(mktemp -d /mnt/mfsymlinks.XXXXXX)
    cd "$d"

    # 创建 2388 个符号链接
    python3 - <<'PY'
import os
for i in range(1, 2389):
    os.symlink("target", f"l{i:04d}")
PY

    # 测试 readlink 耗时
    hyperfine --shell=none --warmup 1 --runs 5 \
        --export-json /tmp/time.json \
        -n readlink \
        "readlink -- $(printf 'l%04d ' {1..2388})"

    # 打印每次耗时、中位数和平均值，单位为秒
    jq '.results[] | {command, times, median, mean}' /tmp/time.json

    # 清理
    cd /
    rm -- "$d"/l{0001..2388}
    rmdir "$d"
    umount /mnt
)

{
  "command": "readlink",
  "times": [
    4.828874246,
    4.935909786,
    5.035406062,
    4.978707533,
    4.839604309
  ],
  "median": 4.935909786,
  "mean": 4.9237003872
}

{
  "command": "readlink",
  "times": [
    3.934353888,
    3.934420715,
    3.890339944,
    3.887741935,
    4.120612075
  ],
  "median": 3.934353888,
  "mean": 3.9534937114
}

```

# ksmbd: use the small WRITE reservation in compound replies

```sh

```