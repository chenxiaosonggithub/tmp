# ext4 冷缓存顺序读复测

在第三台虚拟机 `qemu97` 上，对比同一文件按不同长度调用 `read(2)` 后的 folio 分布、读取耗时和读线程 CPU 时间。

| 版本 | kernel-for-ai 提交 | 结果标签 |
| --- | --- | --- |
| 优化版 | `004fd5ef8dbf` | `v2` |
| 原版 | `d5bcdaabbba7` | `ref` |

已有优化提交时直接使用。只有原版源码时，可在原版上应用 [v2.patch](v2.patch) 得到相同改动。两版使用相同的内核配置，先启动优化版，再启动原版。

## 每版各跑三轮

在虚拟机内以 root 运行，需要 GCC、Python 3.9 及以上版本、可用的 CPU 2、4 KiB 基页和已挂载的 tracefs。上次测试用的 10 GiB `/dev/sda` 已有 ext4。先核对设备，按需挂载，保留两次启动之间的测试文件。

```bash
lsblk -o NAME,SIZE,FSTYPE,MOUNTPOINTS /dev/sda
mkdir -p /mnt/ra-ext4-1216
mount -t ext4 -o noatime /dev/sda /mnt/ra-ext4-1216
```

两次启动使用同一个持久化结果目录，每组新实验另选空目录。第二次把 `tag=v2` 改为 `tag=ref`。脚本会临时将 `read_ahead_kb` 从 8192 调至 128，结束时恢复。保留 Python 断言以执行挂载点和数据校验。

```bash
src=/home/chenxiaosong/code/tmp/gnu-linux/mm/buffered-read-folio-order
out=/root/ra-ext4-run1
tag=v2
(
    set -eu
    mkdir -p "$out"
    cd "$out"
    uname -a > "$tag-kernel.txt"
    gcc -Wall -Wextra -O2 -fPIC -shared -o read.so "$src/read.c"
    for i in 1 2 3; do
        d="$tag-$i"
        test ! -e "$d"
        python3 -u "$src/bench.py" "$d" > "$d.log" 2>&1
        mv "$d.log" "$d/"
        tail -1 "$d/$d.log"
    done
)
cat /sys/block/sda/queue/read_ahead_kb
umount /mnt/ra-ext4-1216
```

[bench.py](bench.py) 自动创建或校验测试文件，逐次确认页缓存为空。[read.c](read.c) 编译成运行目录下的 `read.so`，负责计时。trace 和计时分开执行。

## 汇总

在包含 `ref-1` 至 `ref-3` 和 `v2-1` 至 `v2-3` 的结果目录运行。保留每轮的同名日志、`times.csv`、`folios.json` 和 `*.trace`。

```bash
cd "$out"
python3 "$src/compare.py" ref v2 results.csv
python3 "$src/sensitivity.py"
```

[compare.py](compare.py) 输出合并三轮的 `results.csv`。[sensitivity.py](sensitivity.py) 输出分轮和仅保留后两轮的 `batches.csv`。上次的完整数据保存在 `kernel-for-ai/x86_64-build/ra-ext4-1216.zip`。
