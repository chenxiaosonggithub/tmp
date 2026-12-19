#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Usage: export PASSWD, then run as root on the client with SERVER_IP COUNT [ROUNDS].
set -euo pipefail
export LC_ALL=C
server=${1:?server IP}
count=${2:?queries per batch}
rounds=${3:-5}
: "${PASSWD:?set PASSWD for mount.cifs}"
[[ $count =~ ^[1-9][0-9]*$ && $rounds =~ ^[1-9][0-9]*$ ]]
mnt=/mnt
share=//$server/test
mounted=0
cleanup() {
    if ((mounted)); then
        umount "$mnt"
    fi
}
trap cleanup EXIT
trap 'exit 130' INT TERM
uname -r
cat /proc/sys/kernel/random/boot_id
sha256sum "$(modinfo -n cifs)"
echo "count=$count rounds=$rounds warmup=1 buffer=16384"
for mode in nounix posix; do
    if mountpoint -q "$mnt"; then echo "$mnt in use" >&2; exit 1; fi
    mount -t cifs "$share" "$mnt" -o "username=root,vers=3.1.1,$mode,nohandlecache"
    mounted=1
    findmnt -rn -M "$mnt" -t cifs -o SOURCE,TARGET,OPTIONS
    [[ $(findmnt -rn -M "$mnt" -t cifs -o SOURCE) == "$share" ]]
    opts=$(findmnt -rn -M "$mnt" -t cifs -o OPTIONS)
    for required in vers=3.1.1 "$mode" nohandlecache; do
        [[ ,$opts, == *,"$required",* ]] || { echo "Missing $required" >&2; exit 1; }
    done
    printf 'cifs build ID '
    od -An -tx1 -j16 /sys/module/cifs/notes/.note.gnu.build-id | tr -d ' \n'
    echo
    for name in plain named; do
        # Python handles the binary ioctl and timing on one open descriptor.
        env -u PASSWD python3 -u - "$mnt/stream-bench" "$mode" "$name" "$count" "$rounds" <<'PY'
import fcntl, struct, sys, time

directory, mode, name, count, rounds = sys.argv[1:]
hdr = struct.pack("=6I", 1, 22, 0, 0, 16384, 0)
buf = bytearray(len(hdr) + 16384)
CIFS_QUERY_INFO = 0xc018cf07

def verify():
    length = struct.unpack_from("=I", buf, 16)[0]
    end = len(hdr) + length
    off = len(hdr)
    streams = []
    while True:
        step, n, size, alloc = struct.unpack_from("<IIQQ", buf, off)
        if off + 24 + n > end or (step and (step < 24 + n or step % 8)):
            raise ValueError("Invalid stream entry")
        stream = buf[off+24:off+24+n].decode("utf-16-le")
        streams.append((stream, size))
        if not step:
            break
        off += step
    expected = [("::$DATA", 0)]
    if name == "named":
        expected += [(":one:$DATA", 3), (":two:$DATA", 3)]
    if sorted(streams) != expected or length != (38 if name == "plain" else 134):
        raise ValueError((length, streams))
    return length, streams

def batch(fd, n):
    start = time.perf_counter_ns()
    for _ in range(n):
        buf[:len(hdr)] = hdr
        fcntl.ioctl(fd, CIFS_QUERY_INFO, buf, True)
    elapsed = time.perf_counter_ns() - start
    verify()
    return elapsed / 1e9

with open(directory + "/" + name, "rb") as f:
    fd = f.fileno()
    batch(fd, 1)
    print("verified", mode, name, *verify())
    batch(fd, int(count))
    print("warmup-done", mode, name)
    for i in range(1, int(rounds)+1):
        print("sample", mode, name, i, count, "%.9f" % batch(fd, int(count)))
PY
    done
    grep -E '^(Creates|Closes|QueryInfos|Queries|QueryInfo|Opens|SMBs):' /proc/fs/cifs/Stats || :
    umount "$mnt"
    mounted=0
    echo "unmounted $mode"
done
echo "complete"
