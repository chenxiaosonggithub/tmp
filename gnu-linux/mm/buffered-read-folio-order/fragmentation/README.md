# 内存碎片下的 ext4 顺序读复测

[分析报告](report.md) 和 [结果](comparison.csv) 对应 2026-12-18 的 qemu97 实验。

**只在可重启、无其他任务的专用测试虚拟机内加载模块。** 即使还有数 GiB 空闲内存，耗尽 32 KiB 连续块也可能导致其他内核分配触发 OOM。不要在宿主机或构建环境加载。正式脚本先释放碎片再打开 trace 文件读取。若测试进程被杀，应在虚拟机中执行 `echo 0 > /sys/module/ra_frag/parameters/sweep` 和 `rmmod ra_frag`，再检查 dmesg。不要在两轮测试之间重用同一次启动的内存状态。

## 文件

- `Kbuild`、`ra_frag.c` 构建临时测试模块。参数 order 为 5 或 3，sweep 写 1 创建碎片，写 0 释放。模块卸载时也会释放。占用上限为 RAM 的 1/4 与 1 GiB 中的较小值。
- `run.py` 在虚拟机内运行。使用上级目录已有的 `read.c`，独立归档中该文件放在同级。内核改动与上级目录的 v2.patch 一致。
- `compare_frag.py` 只依赖 Python 标准库。运行时工作目录下应有 ref 和 v2 两个结果子目录。每次复测新建空目录，避免混合结果。

## 构建

在 kernel-for-ai 中先构建并测试 `004fd5ef8dbf`，再以相同配置构建并测试 `d5bcdaabbba7`。每次内核完成编译后在构建机单独构建匹配的外部模块。下例中 `x86_64-build` 通过 9p 共享到虚拟机 `/tmp/9p`。将第二次的 tag 改为 ref。另行复测时更换 ra-frag-new 的目录名。

```bash
set -eu
src=/home/chenxiaosong/code/tmp/gnu-linux/mm/buffered-read-folio-order/fragmentation
out="$PWD/x86_64-build/ra-frag-new"
tag=v2
mkdir -p "$out"
mkdir "$out/$tag-mod"
cp "$src"/{Kbuild,ra_frag.c} "$out/$tag-mod/"
make -C x86_64-build M="$out/$tag-mod" LLVM=1 LD=ld.lld modules
cp "$out/$tag-mod/ra_frag.ko" "$out/$tag.ko"
cp "$src/run.py" "$src/../read.c" "$src/compare_frag.py" "$out/"
```

## 虚拟机

两版均在启动后约 28 秒开始。qemu97 需要 4 KiB 页、4 GiB 内存、CPU 2、tracefs、GCC、Python 3.9+ 和 root。确认 10 GiB 的 /dev/sda 已为 ext4 且未挂载。使用专用空盘，本次没有格式化。保留第一次创建的 frag-1218-4M.dat 供第二次启动复用。脚本要求盘预读为 8192 KiB，不改写该值。下列命令在虚拟机内运行，第二次同样将 tag 改为 ref。

```bash
(
    set -eu
    uname -a
    lsblk -o NAME,SIZE,FSTYPE,MOUNTPOINTS /dev/sda
    test "$(blockdev --getsize64 /dev/sda)" = 10737418240
    if findmnt -rn -S /dev/sda; then exit 1; fi
    tag=v2
    share=/tmp/9p/ra-frag-new
    disk=/mnt/ra-ext4-1216
    test ! -e "$share/$tag"
    mkdir -p "$disk"
    if findmnt -rn -M "$disk"; then exit 1; fi
    mount -t ext4 -o noatime /dev/sda "$disk"
    trap 'umount "$disk"' EXIT
    work=$(mktemp -d /tmp/frag.XXXXXX)
    cd "$work"
    cp "$share"/{run.py,read.c} .
    cp "$share/$tag.ko" ra_frag.ko
    gcc -Wall -Wextra -O2 -fPIC -shared -o read.so read.c
    while [ "$(cut -d. -f1 /proc/uptime)" -lt 28 ]; do sleep 1; done
    python3 -u run.py "$tag" > "$tag.log" 2>&1
    tail -1 "$tag.log"
    cp "$tag.log" "$tag/"
    dmesg > "$tag/dmesg.txt"
    { uname -a; cat /proc/sys/kernel/tainted /proc/vmstat; } > "$tag/system.txt"
    cp -r "$tag" "$share/"
    diff -qr "$tag" "$share/$tag"
)
```

两版全部完成后可移除专用盘上本次创建的测试文件。将正式运行的 ref 和 v2 目录置于同一路径，在该路径执行 `python3 compare_frag.py` 生成 comparison.csv。独立归档中直接执行即可。程序按 order、每次读的 KiB 数和批次分组，负数 trial 为预热，null 为独立跟踪。trace 文件名依次为碎片阶数、批次、每次读取 KiB。追踪页缓存事件按设备与 inode 过滤，分配、直接回收和规整事件按测试 PID 过滤。

原始运行目录为 kernel-for-ai/x86_64-build/ra-frag-1218。正式数据只使用 ref/ 与 v2/，pilot/ 和 diagnostic/ 是排除的预跑。若需复核预跑 OOM，可在 diagnostic/dmesg.txt 查找 __tracing_open。

