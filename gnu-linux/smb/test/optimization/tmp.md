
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
server_ip=192.168.53.210
# client
mount -t cifs //$server_ip/test /mnt -o vers=3.1.1,nounix,nohandlecache,username=root
mount -t cifs //$server_ip/test /mnt -o vers=3.1.1,posix,nohandlecache,username=root

# server
# d=$(mktemp -d ./ksmbd.XXXXXX)
d=/tmp/s_test/dir-bench
cd $d
echo "$d"
mkdir "$d"/{small,large}
# 2000 个小目录，每个目录包含一个文件
mkdir "$d"/small/d{0001..2000}
touch "$d"/small/d{0001..2000}/file
# 一个大目录，包含 10000 个文件
touch "$d"/large/f{00001..10000}

# client
d=/mnt/dir-bench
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
noposix
find small  median 5.260 s  average 5.206 s
find large  median 0.140 s  average 0.146 s
find small  median 3.920 s  average 3.936 s
find large  median 0.170 s  average 0.174 s

posix
find small  median 5.490 s  average 5.568 s
find large  median 0.180 s  average 0.220 s
find small  median 3.820 s  average 3.858 s
find large  median 0.200 s  average 0.198 s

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
server_ip=192.168.53.210
mount -t cifs //$server_ip/test /mnt -o vers=3.1.1,nounix,nohandlecache,username=root

cd /mnt/acl-bench
getfattr --only-values -n system.smb3_acl small | wc -c # 96
getfattr --only-values -n system.smb3_acl large | wc -c # 660

exec 8<small
exec 9<large
out=/tmp
hyperfine --shell=none --warmup 1 --runs 5 \
    --export-json "$out/time.json" \
    -n small "getfattr --only-values -n system.smb3_acl -- $(printf 'small %.0s' {1..10000})" \
    -n large "getfattr --only-values -n system.smb3_acl -- $(printf 'large %.0s' {1..10000})"
jq '.results[] | {command, median, mean}' "$out/time.json"
exec 8<&-
exec 9<&-


noposix:
{
  "command": "small",
  "median": 9.970444962,
  "mean": 10.099864080400001
}
{
  "command": "large",
  "median": 10.414994587,
  "mean": 10.2909363696
}
{
  "command": "small",
  "median": 11.807153194,
  "mean": 11.940933347799998
}
{
  "command": "large",
  "median": 12.342453816,
  "mean": 12.556945094400001
}

posix:
{
  "command": "small",
  "median": 9.907835375,
  "mean": 9.947575323399999
}
{
  "command": "large",
  "median": 10.470405478,
  "mean": 10.499173503
}
{
  "command": "small",
  "median": 12.427055615,
  "mean": 12.291477369199999
}
{
  "command": "large",
  "median": 12.83578108,
  "mean": 12.960107453200001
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

jq '.results[] | {command, median, mean}' "/tmp/time.json"

noposix:
{
  "command": "copy_file_range",
  "median": 10.0632566002,
  "mean": 10.234479245200001
}
{
  "command": "copy_file_range",
  "median": 12.343900040660001,
  "mean": 12.190568066260003
}

posix:
{
  "command": "copy_file_range",
  "median": 10.27487295024,
  "mean": 10.35125357284
}
{
  "command": "copy_file_range",
  "median": 12.60651033608,
  "mean": 12.65051099948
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

noposix:
plain  median 6.273 s  mean 6.239 s
named  median 6.441 s  mean 6.548 s
plain  median 9.039 s  mean 9.042 s
named  median 9.047 s  mean 9.059 s

posix:
plain  median 6.164 s  mean 6.168 s
named  median 6.468 s  mean 6.471 s
plain  median 9.432 s  mean 9.378 s
named  median 9.115 s  mean 9.154 s
```

# ksmbd: bound compound reply space for short reads

```sh
# client
dnf install -y cifs-utils python3 hyperfine jq

# server
(
    set -e
    export LC_ALL=C
    d=/tmp/s_test/mf-bench
    mkdir "$d"
    cd "$d"

    target=target
    touch "$target"
    md5=$(printf '%s' "$target" | md5sum)

    # 生成 1067 字节的 mfsymlink 内容
    printf -v mf 'XSym\n%04d\n%s\n%-1024s' \
        "${#target}" "${md5%% *}" "$target"$'\n'

    for f in l{0001..5000}; do
        printf '%s' "$mf" > "$f"
    done
)

# client
dnf install -y cifs-utils hyperfine jq

mount -t cifs //192.168.53.210/test /mnt \
    -o username=root,vers=3.1.1,nounix,mfsymlinks,nohandlecache,actimeo=0

cd /mnt/mf-bench

hyperfine --shell=none --warmup 1 --runs 5 \
    --export-json /tmp/time.json \
    -n readlink \
    "readlink -- $(printf 'l%04d ' {1..5000})"

jq '.results[] | {command, median, mean}' /tmp/time.json

    # 清理
    cd /
    rm -- "$d"/l{0001..5000}
    rmdir "$d"
    umount /mnt

noposix:
{
  "command": "readlink",
  "median": 7.495270473,
  "mean": 7.4920280074
}
{
  "command": "readlink",
  "median": 9.15131347,
  "mean": 9.1764069378
}

posix:
{
  "command": "readlink",
  "median": 7.477412783,
  "mean": 7.3852901614
}
{
  "command": "readlink",
  "median": 9.210687434,
  "mean": 9.246633936399999
}
```

# ksmbd: use the small WRITE reservation in compound replies

```sh

```