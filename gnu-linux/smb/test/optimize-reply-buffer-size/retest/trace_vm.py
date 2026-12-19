#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Use 9p to bracket one short SMB workload at a time with ksmbd tracing."""
from contextlib import contextmanager
from pathlib import Path
import hashlib
import os
import re
import time

ROOT = Path("/sys/kernel/tracing")
SHARED = Path("results")
REQ, ACK = SHARED / "request", SHARED / "ack"
FUNCS = ("allocate_rsp_buf", "open", "query_info", "query_dir", "read", "write",
         "close", "flush", "ioctl")
EVENT = "series_alloc"


def send(path, text):
    tmp = path.with_suffix(".new")
    tmp.write_text(text)
    tmp.replace(path)


def wait(path, match, timeout):
    start = time.monotonic()
    while time.monotonic() - start < timeout:
        try:
            data = path.read_text()
            if match(data):
                return data
            if path == ACK and data.startswith("error "):
                raise RuntimeError(data)
        except FileNotFoundError:
            pass
        time.sleep(0.03)
    raise TimeoutError(f"waiting for {path}")


def request(command):
    send(REQ, command)
    wait(ACK, lambda s: s == command, 120)


@contextmanager
def record(stem):
    request("start " + stem)
    try:
        yield
    finally:
        request("stop " + stem)


def kprobe(line):
    fd = os.open(ROOT / "kprobe_events", os.O_WRONLY | os.O_APPEND)
    try:
        os.write(fd, (line + "\n").encode())
    finally:
        os.close(fd)


@contextmanager
def instance():
    # x86-64, first argument is size. The first kvmalloc after the ksmbd
    # allocator entry includes compound padding even when kmalloc falls back.
    path = ROOT / "instances" / f"series-{os.getpid()}"
    group = f"series_{os.getpid()}"
    path.mkdir()
    added = False
    try:
        (path / "tracing_on").write_text("0")
        (path / "buffer_size_kb").write_text("8192")
        (path / "set_ftrace_filter").write_text(" ".join("smb2_" + f for f in FUNCS))
        (path / "current_tracer").write_text("function")
        kprobe(f"p:{group}/{EVENT} __kvmalloc_node_noprof size=%di:u64")
        added = True
        (path / "events" / group / EVENT / "enable").write_text("1")
        kmalloc = path / "events/kmem/kmalloc"
        (kmalloc / "filter").write_text("bytes_req >= 448")
        (kmalloc / "enable").write_text("1")
        yield path
    finally:
        try:
            path.rmdir()
        finally:
            if added:
                kprobe(f"-:{group}/{EVENT}")


def capture(path, stem):
    dest = SHARED / (stem + ".trace")
    if dest.exists():
        raise FileExistsError(dest)
    boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    notes = hashlib.sha256(Path("/sys/kernel/notes").read_bytes()).hexdigest()
    module = Path("/sys/module/ksmbd/notes/.note.gnu.build-id").read_bytes()[16:].hex()
    (path / "trace").write_text("\n")
    start = time.time_ns()
    (path / "tracing_on").write_text("1")
    try:
        send(ACK, "start " + stem)
        wait(REQ, lambda s: s == "stop " + stem, 90)
    finally:
        (path / "tracing_on").write_text("0")
    stop = time.time_ns()
    trace = (path / "trace").read_text()
    with dest.open("x") as out:
        print(f"# probe={stem} boot={boot} notes={notes} ksmbd={module}", file=out)
        print(f"# start_ns={start} end_ns={stop}", file=out)
        for line in trace.splitlines():
            if line.startswith("#") or "smb2_" in line or EVENT + ":" in line:
                print(line, file=out)
    counts = re.search(r"entries-in-buffer/entries-written:\s*(\d+)/(\d+)", trace)
    if not counts or counts[1] != counts[2] or "smb2_allocate_rsp_buf" not in trace:
        raise RuntimeError(f"missing or incomplete trace: {dest}")
    send(ACK, "stop " + stem)
    print("saved", stem, flush=True)


def serve():
    for f in (REQ, ACK):
        f.unlink(missing_ok=True)
    with instance() as path:
        print("READY", flush=True)
        while True:
            cmd = wait(REQ, lambda s: s == "finish" or s.startswith("start "), 600)
            if cmd == "finish":
                break
            _, stem = cmd.split()
            if not re.fullmatch(r"(target|parent)-[a-z0-9-]+-(nounix|posix)", stem):
                raise ValueError(stem)
            capture(path, stem)
    send(ACK, "finish")
    print("trace disabled", flush=True)


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["finish"]:
        request("finish")
    elif sys.argv[1:] == ["serve"]:
        try:
            serve()
        except Exception as exc:
            send(ACK, "error " + str(exc))
            raise
    else:
        sys.exit("Usage: trace_vm.py serve|finish")
