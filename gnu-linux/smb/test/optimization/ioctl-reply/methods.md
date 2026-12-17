# 复测步骤

在两台 Fedora x86_64 虚拟机上运行。smb client 使用 Linux CIFS，smb server 运行 ksmbd。客户端使用 cifs-utils、xfsprogs（本次 xfs_io 6.5.0）、e2fsprogs、util-linux、coreutils、awk、jq、hyperfine 1.19.0 和 Bash。跟踪还需要 tracefs、函数跟踪、系统调用事件和 kmem 事件。

把本目录下的 `*.sh` 复制到两台虚拟机都能读写的空工作目录。工作目录不能在被测共享上。两台虚拟机均以 root 进入这个目录，执行 `set -o pipefail`。所有路径和服务器地址均为本次环境的值，换环境时按实际情况修改。

## 1. 构建，重启两台虚拟机

在构建终端按[路径变量](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/methods.md#路径变量)说明设置 `KERNEL_SRC`，保存原分支和提交。先测目标版，再测父提交。

```bash
cd "$KERNEL_SRC" &&
orig_branch=$(git symbolic-ref --short HEAD) &&
orig_head=$(git rev-parse HEAD) &&
subject='smb/server: bound variable IOCTL replies by MaxOutputResponse' &&
target=$(git log -1 --format=%H --fixed-strings --grep="$subject" HEAD) &&
test -n "$target" && test "$(git show -s --format=%s "$target")" = "$subject" &&
parent=$(git rev-parse "$target^1") &&
git diff --quiet && git diff --cached --quiet &&
git checkout --detach "$target"
```

构建并部署目标提交的内核和模块，用下列命令记录构建标识，再重启两台虚拟机。每次登录都检查 `uname -r` 和 `cat /proc/sys/kernel/random/boot_id`。同名内核要核对加载的模块 Build ID。

```bash
sha256sum x86_64-build/{.config,arch/x86/boot/bzImage}
for f in x86_64-build/fs/smb/{client/cifs,server/ksmbd}.ko; do
    readelf -n "$f" | grep 'Build ID'
done
```

两台机上测目标版时均设置 `v=target`，测父提交时均设置 `v=parent`。

## 2. 启动服务端

在 smb server 确认 ksmbd 未启动，`/usr/local/etc/ksmbd/ksmbd.conf` 中的可写共享 `[test]` 指向 `/tmp/s_test`。用 `lsblk -f` 确认已有测试卷的 UUID，保留卷上原有数据。两版必须复用同一卷和同一配置。

```bash
uuid=159fd87e-6ac3-4d44-b803-3345f43a6f15
mkdir /tmp/s_test &&
mount -t ext4 -U "$uuid" /tmp/s_test &&
findmnt -rn -M /tmp/s_test -o SOURCE,TARGET,FSTYPE,UUID &&
systemctl start ksmbd &&
systemctl is-active ksmbd
ip -4 -br addr show dev ens2
sha256sum /usr/local/etc/ksmbd/ksmbd.conf
od -An -tx1 -j16 /sys/module/ksmbd/notes/.note.gnu.build-id | tr -d ' \n'
echo
```

## 3. 准备稀疏文件并计时

在 smb client 确认 `/mnt` 空闲。使用 smb server 的实际地址。密码通过 `mount.cifs` 支持的环境变量传递。

```bash
server=192.168.53.107
read -rs -p 'SMB password ' PASSWD
echo
export PASSWD
if [[ $v == target ]]; then
    bash client.sh "$server" "$v" create
fi
```

[client.sh](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/ioctl-reply/client.sh) 用 `mktemp -d` 新建独立目录并把目录名保存在工作目录的 `name`。先写满 3 MiB 的 A，再用 `fallocate -p` 对首尾各 1 MiB 打洞。后续每次挂载都校验 SHA-256 和两个 seek 偏移，用 `filefrag -v` 记录布局。父提交保留并读取同一个文件。

服务端可用以下命令检查 inode、数据及测试前计数。确认此时无其他客户端。

```bash
f=/tmp/s_test/$(cat name)/ranges
stat -c '%i %s %b' "$f"
sha256sum "$f"
cat /proc/fs/ksmbd/server > "$v.before"
```

在 smb client 运行以下命令。每版均按 `nounix`、`posix` 的顺序挂载，参数固定为 `username=root,vers=3.1.1,$mode,nohandlecache,closetimeo=0`。脚本核对实际挂载源、挂载选项和返回值，完成后卸载。

```bash
bash client.sh "$server" "$v" bench 2>&1 | tee "$v-bench.log"
```

每种挂载先测 seek，再测 FIEMAP。每项运行 6 轮，第 0 轮完整预热，第 1 至 5 轮用于统计。以下是单轮计时的核心操作，脚本另有预检、输出校验和计数校验。

```bash
# 已挂载并通过预检。两项分别生成命令文件，每项每轮启动一个 xfs_io 进程。
f=/mnt/$(cat name)/ranges
tmp=$(mktemp -d /dev/shm/ioctl.XXXXXX)
awk 'BEGIN {for(i=0;i<37500;i++) print "seek -d 0"}' > "$tmp/seek"
awk 'BEGIN {for(i=0;i<135000;i++) print "fiemap -n 8 0 3m"}' > "$tmp/fiemap"
for op in seek fiemap; do
    hyperfine --shell=none --runs 1 --input "$tmp/$op" \
        --output "$tmp/reply" "xfs_io -r $f"
done
rm -- "$tmp/seek" "$tmp/fiemap" "$tmp/reply"
rmdir "$tmp"
```

- `seek -d 0` 在本次 xfs_io 版本中先调用 `SEEK_DATA(0)` 找到 1 MiB，再从这里调用 `SEEK_HOLE` 找到 2 MiB。只打印 DATA 一行，第二次调用用系统调用跟踪核验。每轮为 37,500 对，包含 75,000 次 IOCTL 和文件属性重验。
- `fiemap -n 8 0 3m` 要求显示完整范围。每轮 135,000 条命令应产生 135,000 次 IOCTL。这里的 8 是 xfs_io 参数。Linux CIFS 的 `smb3_fiemap()` 对每次 SMB 请求设置 1,024 个 16 字节范围的上限。
- 命令文件和输出均放在客户端的 tmpfs。耗时包括 xfs_io 启动、只读打开、命令解析、SMB 往返及写出结果。生成输入、挂载、校验、读取统计和跟踪均在计时外。每轮用 `cmp` 比对完整输出，要求退出码为 0、IOCTL 数量准确、无失败、无重连、无额外 FLUSH。每轮必须超过 10 秒。若机器更快，应同时增加两版相应用例的次数，更新汇总脚本中的预期计数，重跑整组。
- 在 smb server 执行 `cat /proc/fs/ksmbd/server > "$v.after"`。这两个快照还包含挂载、文件检查、卸载等操作。每一轮的计数单独来自客户端 `/proc/fs/cifs/Stats` 的前后差值。

## 4. 计时外抽查分配

在 smb client 运行下列命令。脚本会依次挂载两种模式。

```bash
bash client.sh "$server" "$v" trace 2>&1 | tee "$v-trace-client.log"
```

看到 `READY` 后，在 smb server 设置对应的 `mode=nounix` 或 `mode=posix`，执行以下命令。看到 `TRACING` 后在客户端按回车。客户端显示 `DONE` 后在服务端按回车，等服务端退出跟踪再在客户端按回车。第二种挂载重复一次。

```bash
bash trace-server.sh | tee "$v-$mode-trace.log"
```

[trace-client.sh](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/ioctl-reply/trace-client.sh) 对同一文件先运行 10 条 seek，再运行 10 条 FIEMAP，记录 lseek 参数和返回值。[trace-server.sh](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/ioctl-reply/trace-server.sh) 用独立的 tracefs 实例跟踪响应缓冲区申请、IOCTL 和范围查询。只统计同一工作线程中紧接着处理 `smb2_ioctl` 和 `fsctl_query_allocated_ranges` 的分配，排除开关文件及属性查询。

两种挂载都完成后，在工作目录运行 `bash check-trace.sh "$v"`。它按线程核对范围查询的调用顺序和分配大小，同时核对客户端 10 对 seek 的偏移与返回值。

再做一次只挂载和卸载的对照。在 smb server 执行 `cat /proc/fs/ksmbd/server > "$v-ctrl.before"`，smb client 执行 `bash control.sh "$server"`，smb server 执行 `cat /proc/fs/ksmbd/server > "$v-ctrl.after"`。比较前后快照中的 `error` 和 `warning` 增量。

## 5. 清理、切换版本和汇总

smb client 在目标版保留测试文件。父提交完成跟踪后才删除本次创建的文件和空目录。两版均检查已经卸载。

```bash
if [[ $v == parent ]]; then
    bash client.sh "$server" "$v" cleanup
fi
unset PASSWD
mountpoint /mnt
```

smb server 在两版都确认无客户端后停止服务并卸载测试盘。

```bash
grep -Eq '^clients:[[:space:]]+0$' /proc/fs/ksmbd/server &&
systemctl stop ksmbd &&
umount /tmp/s_test &&
rmdir /tmp/s_test
```

目标版完成后，在原构建终端执行 `git checkout --detach "$parent"`。按第 1 步构建并部署父提交的内核和模块，重启两台虚拟机。设 `v=parent`，复用工作目录，重复第 2 至 5 步。

在工作目录执行 `bash summarize.sh collect`，合并所有轮次和 hyperfine JSON，检查样本数、耗时、IOCTL 计数、失败数、FLUSH 和退出码，计算中位数及均值。用已合并的数据复算时执行 `bash summarize.sh`。正值表示节省时间，百分比以父提交为分母。

比较完成后，在原构建终端恢复分支和 HEAD。构建目录仍保留父提交产物。

```bash
git checkout "$orig_branch" &&
test "$(git branch --show-current)" = "$orig_branch" &&
test "$(git rev-parse HEAD)" = "$orig_head"
```
