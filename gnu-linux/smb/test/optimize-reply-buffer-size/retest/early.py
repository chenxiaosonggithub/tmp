# SPDX-License-Identifier: GPL-2.0-only
"""Workloads for the first eight ksmbd changes, except compound WRITE.

The driver owns the mounts, Stats snapshots, warm-up, and sample order.
run() returns the elapsed nanoseconds, excluding setup and output checks.
"""

from collections import Counter
import fcntl
import hashlib
import os
from pathlib import Path
import struct
import subprocess
import tempfile
from time import perf_counter_ns


CASES = {
    "dir-small": "遍历 2,000 个子目录，每个含 1 个文件",
    "dir-large": "遍历含 10,000 个文件的目录",
    "acl-small": "读取 1 次 96 B 安全描述符（2 次查询）",
    "acl-large": "读取 1 次 660 B 安全描述符（2 次查询）",
    "copy": "复制 1 个 4 KiB 块（2 次 IOCTL）",
    "stream-plain": "查询 1 次默认流信息",
    "stream-named": "查询 1 次默认流及两个命名流的信息",
    "read": "读取 1 个 1,067 B 的 MF 符号链接",
    "seek": "在稀疏文件中查找 1 对数据和空洞",
    "fiemap": "查询 1 次 3 MiB 文件的完整区间",
    "ea-plain": "扫描 2,000 个无用户扩展属性的对象",
    "ea-attr": "扫描 2,000 个各含 1 个用户扩展属性的对象",
}

BASE = Path("/mnt/smb-series")
MIB = 1 << 20
BLOCK = 4096
BLOCKS = 1000
CIFS_QUERY_INFO = 0xc018cf07


def _check(ok, message):
    if not ok:
        raise ValueError(message)


def _exec(args, **kwargs):
    env = {k: v for k, v in os.environ.items() if k != "PASSWD"}
    return subprocess.run(args, env=dict(env, LC_ALL="C"), check=True, **kwargs)


def prepare(root: Path):
    """Create the exclusive test tree once on the server's ext4 volume."""
    d = root / "smb-series"
    d.mkdir()
    for name in ("dir-small", "dir-large", "acl", "copy", "stream", "read",
                 "plain", "attr"):
        (d / name).mkdir()
    for i in range(1, 2001):
        sub = d / "dir-small" / f"d{i:04d}"
        sub.mkdir()
        (sub / "file").touch()
    for i in range(1, 10001):
        (d / "dir-large" / f"f{i:05d}").touch()

    acl = d / "acl"
    for path in (acl / "small", acl / "large"):
        path.touch()
        path.chmod(0o644)
    _exec(["setfacl", "-b", acl / "small", acl / "large"])
    rules = "".join(f"u:{uid}:---\n" for uid in range(30001, 30018))
    _exec(["setfacl", "-M", "-", acl / "large"], input=rules.encode())

    (d / "copy/src").write_bytes(os.urandom(BLOCK * BLOCKS))
    (d / "copy/dst").write_bytes(bytes(BLOCK * BLOCKS))
    for name in ("plain", "named"):
        (d / "stream" / name).touch()
    for key, value in (("one", b"abc"), ("two", b"def")):
        os.setxattr(d / "stream/named", f"user.DosStream.{key}:$DATA", value)

    digest = hashlib.md5(b"target", usedforsecurity=False).hexdigest().encode()
    mf = b"XSym\n0006\n" + digest + b"\n" + b"target\n".ljust(1024)
    _check(len(mf) == 1067, "invalid MF link")
    (d / "read/target").touch()
    for i in range(1, 5001):
        (d / "read" / f"l{i:04d}").write_bytes(mf)

    with (d / "ranges").open("xb") as fp:
        fp.seek(MIB)
        fp.write(b"A" * MIB)
        fp.truncate(3 * MIB)

    os.setxattr(d / "attr", "user.bench", b"abc")
    for i in range(1, 2000):
        name = f"f{i:04d}"
        (d / "plain" / name).touch()
        path = d / "attr" / name
        path.touch()
        os.setxattr(path, "user.bench", b"abc")
    _exec(["sync", "-f", d])


def setup_ranges():
    """Run over CIFS before collecting Stats, so SMB sees the sparse flag."""
    path = BASE / "ranges"
    data = bytes(MIB) + b"A" * MIB + bytes(MIB)
    _check(not path.is_symlink() and path.read_bytes() == data, path)
    for offset in (0, 2 * MIB):
        _exec(["fallocate", "-p", "-o", str(offset), "-l", str(MIB), path])
    _check(path.read_bytes() == data, "sparse data changed")
    with path.open("rb") as fp:
        _check(os.lseek(fp.fileno(), 0, os.SEEK_DATA) == MIB, "SEEK_DATA")
        _check(os.lseek(fp.fileno(), MIB, os.SEEK_HOLE) == 2 * MIB, "SEEK_HOLE")


def _timed(args, cwd=BASE, stdin=None):
    # Keep the input and output off the SMB share, as in the shell tests.
    with tempfile.TemporaryFile(dir="/dev/shm") as out:
        start = perf_counter_ns()
        _exec(args, cwd=cwd, stdin=stdin, stdout=out)
        ns = perf_counter_ns() - start
        out.seek(0)
        return ns, out.read()


def _find(path, count, paths):
    # Validate the first walk of every batch. The others send output to /dev/null.
    cmd = ["find", path]
    start = perf_counter_ns()
    first = _exec(cmd, stdout=subprocess.PIPE).stdout
    for _ in range(count - 1):
        _exec(cmd, stdout=subprocess.DEVNULL)
    ns = perf_counter_ns() - start
    _check(first.count(b"\n") == paths, f"unexpected path count under {path}")
    return ns


def _acl(name, count):
    length = 96 if name == "small" else 660
    elapsed = 0
    # Keep a readable handle so the client issues standalone QUERY_INFO.
    with (BASE / "acl" / name).open("rb"):
        while count:
            n = min(count, 65536)  # Keep argv below ARG_MAX.
            args = ["getfattr", "--only-values", "-n", "system.smb3_acl", "--"]
            ns, out = _timed(args + [name] * n, BASE / "acl")
            elapsed += ns
            desc = out[:length]
            _check(len(out) == length * n and desc[0] == 1 and out == desc * n,
                   f"bad ACL for {name}: {len(out)} bytes")
            count -= n
    return elapsed


def _copy(count):
    d = BASE / "copy"
    size = min(count, BLOCKS) * BLOCK
    zeros = bytes(size)
    with (d / "src").open("rb") as fp:
        expected = fp.read(size)
    _check(len(expected) == size and expected != zeros, "copy source")
    cmd = ["xfs_io"]
    for offset in range(0, size, BLOCK):
        cmd += ["-c", f"copy_range -s {offset} -d {offset} -l {BLOCK} src"]

    def clear():
        with (d / "dst").open("r+b") as fp:
            fp.write(zeros)
            fp.flush()
            os.fsync(fp.fileno())

    clear()
    try:
        start = perf_counter_ns()
        while count:
            n = min(count, BLOCKS)
            _exec(cmd[:1 + 2 * n] + ["dst"], cwd=d, stdout=subprocess.DEVNULL)
            count -= n
        ns = perf_counter_ns() - start
        with (d / "dst").open("rb") as fp:
            _check(fp.read(size) == expected, "copy_range data mismatch")
        return ns
    finally:
        clear()


def _stream(name, count):
    hdr = struct.pack("=6I", 1, 22, 0, 0, 16384, 0)
    buf = bytearray(len(hdr) + 16384)
    with (BASE / "stream" / name).open("rb") as fp:
        fd = fp.fileno()
        start = perf_counter_ns()
        for _ in range(count):
            buf[:len(hdr)] = hdr
            fcntl.ioctl(fd, CIFS_QUERY_INFO, buf, True)
        ns = perf_counter_ns() - start
    length = struct.unpack_from("=I", buf, 16)[0]
    _check(length == (38 if name == "plain" else 134), f"stream length {length}")
    off = len(hdr)
    end = off + length
    streams = []
    while True:
        step, n, size, _ = struct.unpack_from("<IIQQ", buf, off)
        _check(off + 24 + n <= end and (not step or (step >= 24 + n and step % 8 == 0)),
               "bad stream entry")
        streams.append((buf[off + 24:off + 24 + n].decode("utf-16-le"), size))
        if not step:
            break
        off += step
    expected = [("::$DATA", 0)]
    if name == "named":
        expected += [(":one:$DATA", 3), (":two:$DATA", 3)]
    _check(sorted(streams) == expected, streams)
    return ns


def _read(count):
    names = b"".join(f"l{i:04d}\n".encode() for i in range(1, 5001))
    with tempfile.TemporaryFile(dir="/dev/shm") as items:
        items.write((names * ((count + 4999) // 5000))[:6 * count])
        items.seek(0)
        ns, out = _timed(["xargs", "-n", "5000", "readlink", "--"],
                         BASE / "read", items)
    _check(out == b"target\n" * count, "MF readlink")
    return ns


def _ranges(name, count):
    path = BASE / "ranges"
    if name == "seek":
        command = b"seek -d 0\n"
        expected = b"Whence\tResult\nDATA\t1048576\n"
    else:
        command = b"fiemap -n 8 0 3m\n"
        expected = (f"{path}:\n\t0: [0..2047]: hole\n"
                    "\t1: [2048..4095]: 2048..4095\n"
                    "\t2: [4096..6143]: hole\n").encode()
    with tempfile.TemporaryFile(dir="/dev/shm") as commands:
        commands.write(command * count)
        commands.seek(0)
        ns, out = _timed(["xfs_io", "-r", path], stdin=commands)
    _check(out == expected * count, f"{name} output differs: {out[:256]!r}")
    return ns


def _ea(tree, count, short=False):
    files = [f"{tree}/f{i:04d}" for i in range(1, 5 if short else 2000)]
    if short:
        cmd = ["getfattr", "-d"] + files
    else:
        cmd = ["getfattr", "-R", "-d"] + [tree] * count
        files.append(tree)
    ns, out = _timed(cmd)
    if tree == "plain":
        _check(not out, "unexpected extended attributes")
    else:
        expected = {f'# file: {p}\nuser.bench="abc"'.encode(): count for p in files}
        _check(out.endswith(b"\n\n") and Counter(out[:-2].split(b"\n\n")) == expected,
               "unexpected getfattr list")
    return ns


def run(name: str, count: int) -> int:
    _check(name in CASES and count > 0, (name, count))
    kind, _, item = name.partition("-")
    if kind == "dir":
        return _find(BASE / name, count, 4001 if item == "small" else 10001)
    if kind == "acl":
        return _acl(item, count)
    if kind == "copy":
        return _copy(count)
    if kind == "stream":
        return _stream(item, count)
    if kind == "read":
        return _read(count)
    if kind == "ea":
        return _ea(item, count)
    return _ranges(name, count)


def probe(name: str):
    """Short functional checks for separate server allocation traces."""
    if name == "dir-small":
        _find(BASE / name / "d0001", 4, 2)
    elif name == "dir-large":
        _find(BASE / name, 1, 10001)
    elif name in ("ea-plain", "ea-attr"):
        _ea(name.split("-")[1], 1, short=True)
    else:
        run(name, 4)
