# 复测独立 FILE_ALL_INFORMATION 的端到端耗时

测量一次进程内连续 200,000 次 `lseek(9, 0, SEEK_END)` 的墙钟时间。每次查询都必须返回 5。每个版本依次测 `nounix`、`posix`，每种挂载先测 64 字节 ASCII 文件名，再测 200 字节文件名。每个组合完整预热一轮，正式测三轮。第二组在同一次开机中交替加载服务端模块，另做四对比较。

每一行只比较**相同挂载、相同文件、相同查询数**下的两个版本。查询程序固定在客户端 vCPU 1。两台 QEMU 分别限制在不重叠的四个宿主机物理核心上。保留启动脚本原来的 4 个 vCPU、4 GiB 内存和虚拟网卡。没有独占宿主机，CPU 调度和网络仍会影响计时。

## 1. 目录与构建

为避免覆盖现有日志，在构建机上按下方命令复制脚本、创建新的工作目录。三个终端均将 `work` 设为新目录的绝对路径。本次工作目录通过 NFS 共享，与被测的 CIFS 挂载分开。需要 Bash、GCC、cifs-utils、util-linux、hyperfine、jq、awk、Python 3.10 以上版本及内核 tracefs 的函数跟踪和 kmem 事件。

分别为构建机、smb client 和 smb server 打开终端，确认各终端空闲并核对身份。

```bash
printf '%s@%s\n' "$(id -un)" "$(hostname)"
```

在构建终端按[路径变量](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/methods.md#路径变量)说明设置 `KERNEL_SRC` 和 `SMB_TEST_DIR`。工作树或暂存区有已跟踪改动、切换提交失败时停止，保留改动。

在包含该补丁的内核分支上执行以下命令，按完整 Subject 定位目标提交并解析父提交。`sed` 只更新工作目录中 `summarize.py` 副本的校验值，保留原脚本以便复算历史数据。

```bash
src="$SMB_TEST_DIR/tmp-optimization/file-all-info-reply" &&
work=$(mktemp -d "$src/../file-all-run.XXXXXX") &&
mkdir "$work/results" &&
cp "$src"/*.sh "$src"/*.py "$src"/query.c "$work/" &&
echo "work=$work" &&
cd "$KERNEL_SRC" &&
orig_branch=$(git symbolic-ref --short HEAD) &&
orig_head=$(git rev-parse HEAD) &&
subject='ksmbd: use a small buffer for standalone FILE_ALL_INFORMATION' &&
target=$(git log -1 --format=%H --fixed-strings --grep="$subject" HEAD) &&
test -n "$target" && test "$(git show -s --format=%s "$target")" = "$subject" &&
parent=$(git rev-parse --verify "$target^1") &&
git diff --quiet && git diff --cached --quiet &&
git diff --stat "$parent" "$target" &&
sed -E -i -e "s/(\"target\": \")[0-9a-f]{40}/\1$target/" \
          -e "s/(\"parent\": \")[0-9a-f]{40}/\1$parent/" "$work/summarize.py" &&
git checkout --detach "$target" &&
pair=$(mktemp -d "$work/pair.XXXXXX") &&
echo "$pair" &&
v=target
```

两版使用相同的内核配置和工具链，分别保存构建摘要。构建成功后保留两版的 ksmbd 模块，供同次开机交替测试使用。

```bash
build_log=$(mktemp)
(
    export LC_ALL=C LLVM=1
    make O=x86_64-build olddefconfig &&
    make O=x86_64-build -j"$(nproc)" bzImage modules &&
    make O=x86_64-build INSTALL_MOD_PATH="$PWD/x86_64-build/mod" modules_install
) > "$build_log" 2>&1
rc=$?
{
    git rev-parse HEAD
    git diff --stat "$parent" "$target"
    printf 'build_rc=%s\n' "$rc"
    grep -Ei 'fail!|error:|\*\*\*|warning:|^Kernel:|ksmbd\.ko|DEPMOD|configuration written|No change to|^real|MODPOST' "$build_log"
    grep CONFIG_KASAN x86_64-build/.config
    sha256sum x86_64-build/{.config,arch/x86/boot/bzImage,mod/lib/modules/*/kernel/fs/smb/{client/cifs,server/ksmbd}.ko}
    for f in x86_64-build/{vmlinux,fs/smb/{client/cifs,server/ksmbd}.ko}; do
        echo "$f"
        readelf -n "$f" | grep 'Build ID'
    done
    note=$(mktemp) &&
    objcopy -O binary -j .notes x86_64-build/vmlinux "$note" &&
    sha256sum < "$note" | sed 's/  -$/  vmlinux.notes/' &&
    rm -- "$note"
} | tee "$work/results/$v-build.log"

# 仅在构建成功后执行
cp x86_64-build/mod/lib/modules/*/kernel/fs/smb/server/ksmbd.ko "$pair/$v.ko"
```

## 2. 启动两台 Fedora 虚拟机

构建通过后，将内核和模块部署到两台虚拟机。若旧虚拟机仍在运行，先确认当前终端位于空闲的测试虚拟机内，再执行 `poweroff`。退出后核对宿主机身份。其他机器复测时可用 `lscpu -e=CPU,CORE,SOCKET,NODE` 选两组不重叠的物理核心，两个版本必须固定。这里的 `taskset` 限定整台虚拟机的调度范围。

在各自的终端中，将 `SMB_CLIENT_VM_DIR` 和 `SMB_SERVER_VM_DIR` 分别设为 smb client 和 smb server 的虚拟机启动目录。每个终端只执行对应的命令。

```bash
# smb client
cd "$SMB_CLIENT_VM_DIR" && taskset -c 16-19 bash start.sh

# smb server
cd "$SMB_SERVER_VM_DIR" && taskset -c 20-23 bash start.sh
```

登录后确认已在两台虚拟机内以 root 身份操作，核对内核版本、时钟源与内核 notes。待 `ens2` 获得地址后，确认两端均已挂载工作目录所在的 NFS 共享。

```bash
v=target  # 第二次启动改成 parent
set -o pipefail
# 输入当前虚拟机中工作目录的绝对路径
read -r -p 'work=' work
uname -r
ip -br -4 addr show dev ens2
sha256sum /sys/kernel/notes
cat /sys/devices/system/clocksource/clocksource0/current_clocksource
cd "$work"
```

在 smb server 用 `lsblk -f` 确认以下 UUID 对应空闲的 ext4 测试卷。检查 ksmbd 尚未启动且 `/usr/local/etc/ksmbd/ksmbd.conf` 的 `[test]` 指向 `/tmp/s_test`。直接挂载同一个已有测试卷，不要格式化，保留文件、inode 和原配置。

```bash
uuid=159fd87e-6ac3-4d44-b803-3345f43a6f15
mkdir /tmp/s_test &&
mount -t ext4 -U "$uuid" /tmp/s_test &&
systemctl start ksmbd &&
systemctl is-active ksmbd

# 仅首次在目标版创建文件
if [[ $v == target ]]; then bash server.sh create > results/target-prepare.log; fi
bash server.sh reuse | tee "results/$v-verify.log" &&
cat /proc/fs/ksmbd/server > "results/$v-ctrl.before"
```

[server.sh](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/file-all-info-reply/server.sh) 在共享根目录创建 4 个随机命名的文件，长度分别为 64、134、135、200 字节。文件名记录在工作目录中的 `names`，每个文件内容均为 `hello`。核对 ksmbd 实际加载的 Build ID 与该次构建相符，客户端连接数为 0。第二次启动继续用同一份 `names` 和原文件。

## 3. 核对查询并计时

在 smb client 用实际服务端地址，确认 `/mnt` 空闲且没有其他 CIFS 挂载。设置 SMB 测试账号密码。以下步骤在目标版、父提交上顺序相同。

```bash
# smb client
server=192.168.53.107
read -rs -p 'SMB password ' PASSWD
echo
export PASSWD
bash client.sh "$server" control > "results/$v-control.log" 2>&1 &&
tail -13 "results/$v-control.log"

# 出现 complete control 后，在 smb server 执行
cat /proc/fs/ksmbd/server > "results/$v-ctrl.after"
cp "results/$v-ctrl.after" "results/$v.before"

# smb client
bash client.sh "$server" bench > "results/$v-bench.log" 2>&1 &&
tail -4 "results/$v-bench.log"
mountpoint /mnt

# 出现 complete bench 且 /mnt 已卸载后，在 smb server 执行
cat /proc/fs/ksmbd/server > "results/$v.after"
```

[client.sh](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/file-all-info-reply/client.sh) 挂载 `//192.168.53.107/test`，选项为 `username=root,vers=3.1.1,nounix,actimeo=3600,nohandlecache,closetimeo=0`。验证实际挂载源和选项，卸载后仅将 `nounix` 换成 `posix` 重复。两版均在开机约 79 秒做对照，约 90 秒后开始预热。对照阶段每种挂载每个计时文件各查询 1 次，不计时。它用于核对挂载、文件打开和卸载产生的额外请求。

计时阶段，脚本在本地临时目录编译 [query.c](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/file-all-info-reply/query.c)。在服务端共享根下预先只读打开指定文件，通过文件描述符 9 传给子进程。对每个计时组合，文件只打开一次，依次执行第 0 至第 3 轮。第 0 轮只预热。每轮的实际计时命令如下。

```bash
env -u PASSWD taskset -c 1 hyperfine --shell=none --runs 1 --style none \
    --output ./out --export-json run.json "./query 200000"
```

- 计时含一次进程启动、200,000 次串行查询、每次返回值校验和一行汇总输出。编译、挂载、打开与关闭文件、读计数、跟踪均在计时外。
- 每轮前后读取 `/proc/fs/cifs/Stats`。`QueryInfos` 必须增加 200,000，`Creates`、`Closes`、三类失败和重连增量都必须为 0。服务端分别从对照与计时窗口中扣除已知查询，核对剩余命令和状态增量。
- 任一轮含预热若不超过 10 秒，脚本停止。复测机器更快时，同时提高 `client.sh` 的 `count` 和 `summarize.py` 的 `N`，从目标版重新测完整组。不要单独延长某版或删除偏快的轮次。

## 4. 在计时外核验请求类型与分配

```bash
# smb client
bash client.sh "$server" trace 2>&1 | tee "results/$v-trace-client.log"
```

1. 看到 `READY nounix` 后，在 smb server 启动 [trace-server.sh](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/file-all-info-reply/trace-server.sh)。
2. 看到 `TRACING` 后，在 smb client 按一次回车。客户端依次对 64、134、135、200 字节文件名各做 10 次查询。
3. 等 `DONE nounix`，在 smb server 按回车停止跟踪。脚本退出并删除独立 tracefs 实例后，再在 smb client 按回车关闭文件并卸载。
4. 看到 `READY posix` 后，将下方 `mode` 改为 `posix`，重复前述操作。确认 `complete trace` 和 `/mnt` 已卸载。

```bash
# smb server
mode=nounix
bash trace-server.sh 2>&1 | tee "results/$v-$mode-trace.log"
```

每个跟踪窗口应有 40 条成功的 `QUERY_INFO`，无 `CREATE`、`CLOSE`、警告和错误。检查跟踪缓冲区没有覆盖丢失，并在每个工作线程内依次匹配 `smb2_allocate_rsp_buf` 及其 kmalloc 事件、`smb2_query_info`、`get_file_all_info`、原始路径申请、可能的 UTF-16 临时申请、`smbConvertToUTF16`。跟踪仅筛选关心的函数和申请大小，不统计所有内存分配。

## 5. 切换到父提交，复算各自启动的数据

目标版拿到计时和跟踪数据后，在 smb client 执行 `unset PASSWD`，确认没有残留挂载。保留 `names` 和测试文件。smb server 等待连接和打开文件数都归零，停止服务并卸载测试卷。

```bash
grep -Eq '^clients:[[:space:]]+0$' /proc/fs/ksmbd/server &&
grep -Eq '^open_files:[[:space:]]+0$' /proc/fs/ksmbd/server &&
systemctl stop ksmbd &&
umount /tmp/s_test &&
rmdir /tmp/s_test
```

两端检查 `dmesg` 中的异常，离开工作目录，确认当前终端位于测试虚拟机内，再分别执行 `poweroff`。退出后核对宿主机身份。在原构建终端切到父提交。

```bash
git diff --quiet && git diff --cached --quiet &&
git checkout --detach "$parent" && v=parent
```

再次执行第 1 节两版通用的构建、日志和模块复制命令，保留同一个 `pair` 目录。核实 `.config`、`bzImage`、`cifs.ko` 和内核 notes 摘要一致。两台虚拟机均重新启动并设 `v=parent`。重复第 2～4 节，复用原文件，仍按原顺序完成对照、计时、跟踪。在原构建终端用子 shell 进入结果目录复算。

```bash
set -o pipefail
(cd "$work/results" && python3 -B ../summarize.py | tee verification.log)
```

[summarize.py](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/file-all-info-reply/summarize.py) 检查两版提交、构建及模块身份、两台虚拟机的启动 ID、时钟源、文件和卷、挂载选项、工具与程序摘要、请求计数、跟踪顺序和时间门槛。生成 `samples.tsv`、`summary.tsv`、`hyperfine.json` 和 `allocations.tsv`。表内节省时间等于父提交耗时减目标版耗时，降幅为节省时间除以父提交耗时再乘 100%。负值表示变慢。

## 6. 同次开机，只更换服务端模块

保留父提交测试后的两台虚拟机、测试卷、文件和工作目录。确保跟踪已关闭、客户端已卸载、服务端空闲。下面的操作仅适用于专用测试机。对每个编号依次执行一次以下三步。从 0 开始，每次看到 `CLOSED` 才递增 `i`，直到 9。`pair` 使用构建时输出的实际目录。

```bash
# smb server
# 输入构建机上 mktemp 创建的 pair 目录绝对路径
read -r -p 'pair=' pair
i=0
bash paired.sh start "$i" "$pair"

# 出现 READY 后在 smb client 执行
i=0
bash paired.sh client "$i" "$server"

# 出现 DONE 后在 smb server 执行
bash paired.sh finish "$i"
```

[paired.sh](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/file-all-info-reply/paired.sh) 每次都检查空闲状态、停止服务、卸载模块、从两次构建的副本中加载指定版本、启动服务并核验模块哈希及实际 Build ID。连续两次相同版本也完整重载。每次按主测试顺序执行四组，每组一轮，使用 `client.sh` 的 `bench single` 选项。只改变循环轮数，程序和查询次数保持不变。

| 编号 | 先执行 | 后执行 | 用途 |
| --- | --- | --- | --- |
| 0、1 | 目标版 | 父提交 | 预热 |
| 2、3 | 目标版 | 父提交 | 第 1 对 |
| 4、5 | 父提交 | 目标版 | 第 2 对 |
| 6、7 | 父提交 | 目标版 | 第 3 对 |
| 8、9 | 目标版 | 父提交 | 第 4 对 |

在构建终端执行以下命令复算配对结果。主测试和交替测试分别统计。`paired-summary.tsv` 的 `saved_s` 是父提交、目标版各自统计量之差。`paired_saved_s` 和 `paired_saved_pct` 是先算每一对的秒数差和降幅，再分别求中位数或均值。对内差值用 `pairs.tsv` 逐一核查。对数少，判断方向时同时看几对变快、几对变慢。

```bash
(cd "$work/results" && python3 -B ../paired.py | tee paired-verification.log)
```

## 7. 清理和恢复

1. 在 smb client 执行 `unset PASSWD`，确认 `/mnt` 已卸载。
2. 在 smb server 上等待服务空闲，执行 `bash server.sh cleanup | tee results/cleanup.log`。该命令检查测试文件和内容后只删除本次 4 个文件和 `names`。按第 5 节停服务、卸载测试卷。两端核实身份后关机。
3. 在原构建终端完成对比后删除两个临时副本，切回原分支并核对原 HEAD。

```bash
rm -- "$pair/parent.ko" "$pair/target.ko" && rmdir "$pair"
git checkout "$orig_branch" &&
test "$(git branch --show-current)" = "$orig_branch" &&
test "$(git rev-parse HEAD)" = "$orig_head"
```

切回分支只恢复源码。构建目录仍对应最后编译的父提交。
