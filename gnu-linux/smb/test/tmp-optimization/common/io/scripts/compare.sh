#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Dedicated QEMU pair only. Run in the same freshly staged directory on both guests.
set -euo pipefail
export LC_ALL=C
role=$1
run=$2
rounds=${3:-4}
[[ $role == server || $role == client ]]
[[ $run =~ ^[a-zA-Z0-9_-]+$ && $rounds =~ ^[0-9]+$ ]]
[[ $(id -u) == 0 && $(hostname) == gnu ]]
findmnt -M /tmp/9p -t 9p >/dev/null
[[ $PWD == /tmp/9p/smb-opt.* ]]
l=$PWD/logs/$run
mkdir -p "$l/sync"
mkdir "$l/sync/$role"
exec >>"$l/$role.log" 2>&1
echo "$(date -Is) $(uname -r) cpus=$(nproc) role=$role rounds=$rounds"
ip -br a show ens2
mounted=0
trace=
scratch=
printk=
cleanup() {
    rc=${1:-$?}
    set +e
    if [[ -n $trace ]]; then echo 0 > "$trace/tracing_on"; rmdir "$trace"; fi
    if ((mounted)); then
        [[ -z $scratch ]] || rm -f -- "$scratch"
        umount /mnt
    fi
    [[ -z $printk ]] || dmesg -n "$printk"
    echo "$(date -Is) $role exit=$rc"
    if ((rc)); then touch "$l/sync/failure"; fi
}
trap 'cleanup "$?"' EXIT
mark() { touch "$l/sync/$key.$1"; }
await_peer() {
    for ((i=0;i<1200;i++)); do
        [[ ! -e $l/sync/failure ]] || return 1
        [[ -e $l/sync/$key.$1 ]] && return 0
        sleep .05
    done
    echo "timeout $key.$1"
    return 1
}
if [[ $role == server ]]; then
    findmnt -T /tmp/s_test -t tmpfs
    [[ -d /tmp/s_test ]]
    sha256sum /usr/local/etc/ksmbd/ksmbd.conf
    getconf CLK_TCK
else
    : "${PASSWD:?Set PASSWD for the dedicated SMB test account}"
    server=${SMB_SERVER:-192.168.53.107}
    printk=$(awk '{print $1}' /proc/sys/kernel/printk)
    dmesg -n 3
    fio --version
    ! mountpoint -q /mnt || exit 1
fi
load_module() {
    systemctl stop ksmbd
    if [[ -d /sys/module/ksmbd ]]; then rmmod ksmbd; fi
    for dep in $(modinfo -F depends "./$tag.ko" | tr ',' ' '); do modprobe "$dep"; done
    insmod "./$tag.ko"
    systemctl start ksmbd
    for ((i=0;i<100;i++)); do
        if ss -lntH 'sport = :445' | grep -q .; then break; fi
        sleep .05
    done
    systemctl is-active --quiet ksmbd
    ss -lntH 'sport = :445' | grep -q .
    ver=$(cat /sys/module/ksmbd/srcversion)
    [[ $ver == "$(modinfo -F srcversion "./$tag.ko")" ]]
    slab=/sys/kernel/slab/ksmbd_work_cache
    echo "srcversion=$ver object=$(cat "$slab/object_size") slab=$(cat "$slab/slab_size")"
    sha256sum "$tag.ko"
}
trace_server() {
    mkdir /sys/kernel/tracing/instances/ksmbd-opt-$$
    trace=/sys/kernel/tracing/instances/ksmbd-opt-$$
    echo 0 > "$trace/tracing_on"
    echo 8192 > "$trace/buffer_size_kb"
    echo 'smb3_decrypt_req smb2_read smb2_write ksmbd_conn_try_dequeue_request __wake_up ksmbd_decompress_work_request' > "$trace/set_ftrace_filter"
    echo function > "$trace/current_tracer"
    echo 'bytes_req == 32 || bytes_req == 24' > "$trace/events/kmem/kmalloc/filter"
    echo 1 > "$trace/events/kmem/kmalloc/enable"
    echo 1 > "$trace/tracing_on"
    mark tracing
    await_peer verified
    echo 0 > "$trace/tracing_on"
    # Keep only relevant call sites, excluding addresses, other kernel activity and task names.
    awk '/^# entries-in-buffer/ {print}
        /: (smb3_decrypt_req|smb2_read|smb2_write|ksmbd_decompress_work_request|ksmbd_conn_try_dequeue_request) / ||
        /__wake_up .*<-ksmbd_conn_try_dequeue_request/ ||
        /kmalloc: call_site=ksmbd_iov_pin_rsp_read/ {
            sub(/^.*: /, ""); sub(/ptr=[^ ]+ /, ""); print
        }' "$trace/trace" > "$l/$key.trace"
    awk '/^overrun:|^dropped events:/{print; if ($NF) bad=1} END{exit bad}' \
      "$trace"/per_cpu/cpu*/stats >> "$l/$key.trace"
    rmdir "$trace"
    trace=
    mark untraced
}
verify_client() {
    python3 - "$scratch" <<'PY'
import hashlib, os, sys
path=sys.argv[1]
data=bytes(range(251))*((2**20+250)//251)
data=data[:2**20]
with open(path, 'wb', buffering=0) as f:
    for _ in range(8):
        assert f.write(data)==len(data)
    assert f.write(data[:317])==317
    os.fsync(f.fileno())
with open(path, 'rb', buffering=0) as f:
    for i in range(128):
        assert f.read(4096)==data[i*4096:(i+1)*4096]
    f.seek(0)
    for _ in range(8):
        assert f.read(2**20)==data
    assert f.read(4096)==data[:317]
    assert f.read(1)==b''
print("verified 8 MiB + 317 bytes, 128 x 4 KiB, short read and EOF",hashlib.sha256(data).hexdigest())
PY
}
one_case() {
    key=$round-$testcase-$tag
    echo "$(date -Is) $key"
    if [[ $role == server ]]; then
        load_module
        mark ready
        await_peer mounted
        if ((round==1)); then trace_server; fi
        await_peer start
        head -1 /proc/stat > "$l/$key.cpu"
        mark go
        await_peer done
        head -1 /proc/stat >> "$l/$key.cpu"
        await_peer unmounted
        echo "$key ok"
    else
        await_peer ready
        ! mountpoint -q /mnt || exit 1
        opts='vers=3.1.1,username=root,nosharesock,cache=none'
        [[ $testcase != seal ]] || opts+=,seal
        mount -t cifs "//$server/test" /mnt -o "$opts"
        mounted=1
        findmnt -M /mnt -t cifs -n -o SOURCE,FSTYPE,OPTIONS
        ls /mnt >/dev/null
        scratch=$(mktemp /mnt/ksmbd-opt.XXXXXXXX)
        mark mounted
        if ((round==1)); then
            await_peer tracing
            verify_client
            mark verified
            await_peer untraced
        fi
        dd if=/dev/zero of="$scratch" bs=1M count=128 status=none
        rw=write
        bs=4k
        [[ $testcase != seal ]] || bs=1m
        [[ $testcase != read ]] || rw=read
        cmd=(fio --name="$testcase" --filename="$scratch" --rw="$rw" --bs="$bs"
             --ioengine=psync --numjobs=4 --size=32m --offset_increment=32m
             --direct=1 --time_based --group_reporting=1 --eta=never --allow_file_create=0)
        "${cmd[@]}" --runtime=2 --output=/dev/null
        mark start
        await_peer go
        "${cmd[@]}" --runtime=10 --output-format=json --output="$l/$key.json"
        mark done
        rm -- "$scratch"
        scratch=
        umount /mnt
        mounted=0
        mark unmounted
        echo "$key ok"
    fi
}
for ((round=1; round<=rounds; round++)); do
    for testcase in seal read write; do
        case $testcase in
            seal) change=decrypt-in-place ;;
            read) change=inline-aux ;;
            write) change=dequeue-wake ;;
        esac
        if ((round%2)); then order=(base "$change"); else order=("$change" base); fi
        for tag in "${order[@]}"; do one_case; done
    done
done
