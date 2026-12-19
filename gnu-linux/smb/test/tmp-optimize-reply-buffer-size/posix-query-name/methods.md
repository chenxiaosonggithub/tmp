# 复测 ksmbd 短 POSIX 文件名查询耗时

smb client 上的 Linux CIFS 客户端在已打开文件上串行执行 200,000 次强制属性刷新，smb server 上的 ksmbd 回答每次查询。每种挂载先完整预热 1 轮，再测 5 轮。只比较同一挂载方式下的目标版和父提交。

## 1. 准备和构建

以下命令将脚本和查询程序复制到新的工作目录，避免覆盖已有数据。确保构建机和两台虚拟机都能访问该目录，且目录位于被测 SMB 共享之外。需要 Bash、GCC、cifs-utils、util-linux、coreutils、awk、hyperfine、jq、Python 3 和支持函数跟踪及 kmem 事件的 tracefs。

分别为构建机、smb client 和 smb server 打开终端，确认各终端空闲并核对身份。

```bash
printf '%s@%s\n' "$(id -un)" "$(hostname)"
```

在构建终端按[路径变量](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/methods.md#路径变量)说明设置 `KERNEL_SRC` 和 `SMB_TEST_DIR`。若有已跟踪改动或切换失败，保留现场并停止。

在包含该补丁的内核分支上执行以下命令，按完整 Subject 定位目标提交并解析父提交。`sed` 只更新工作目录中 `summarize.py` 副本的校验值，保留原脚本以便复算历史数据。

```bash
src="$SMB_TEST_DIR/tmp-optimization/posix-query-name" &&
work=$(mktemp -d "$src/../posix-run.XXXXXX") &&
mkdir "$work/results" &&
cp "$src"/*.sh "$src"/*.py "$src"/query.c "$work/" &&
echo "work=$work" &&
cd "$KERNEL_SRC" &&
orig_branch=$(git symbolic-ref --short HEAD) &&
orig_head=$(git rev-parse HEAD) &&
subject='ksmbd: convert short POSIX query names directly into the reply' &&
target=$(git log -1 --format=%H --fixed-strings --grep="$subject" HEAD) &&
test -n "$target" && test "$(git show -s --format=%s "$target")" = "$subject" &&
parent=$(git rev-parse --verify "$target^1") &&
git diff --quiet && git diff --cached --quiet &&
git diff --stat "$parent" "$target" &&
sed -E -i -e "s/(\"target\": \")[0-9a-f]{40}/\1$target/" \
          -e "s/(\"parent\": \")[0-9a-f]{40}/\1$parent/" "$work/summarize.py" &&
git checkout --detach "$target" &&
v=target
```

两版使用相同的内核配置和工具链，分别保存构建摘要。构建失败时停止测试。

```bash
log=$(mktemp)
(
    export LC_ALL=C LLVM=1
    make O=x86_64-build olddefconfig &&
    make O=x86_64-build -j"$(nproc)" bzImage modules &&
    make O=x86_64-build INSTALL_MOD_PATH="$PWD/x86_64-build/mod" modules_install
) > "$log" 2>&1
rc=$?
{
    git rev-parse HEAD
    git diff --stat "$parent" "$target"
    printf 'build_rc=%s\n' "$rc"
    grep -Ei 'fail!|error:|\*\*\*|warning:|^Kernel:|ksmbd\.ko|DEPMOD|configuration written|No change to|^real|MODPOST' "$log"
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
```

## 2. 启动虚拟机并固定服务端数据

构建通过后，将内核和模块部署到两台虚拟机。若旧虚拟机仍在运行，先确认当前终端位于空闲的测试虚拟机内，再执行 `poweroff`。退出后核对宿主机身份。

在各自的终端中，将 `SMB_CLIENT_VM_DIR` 和 `SMB_SERVER_VM_DIR` 分别设为 smb client 和 smb server 的虚拟机启动目录。每个终端只执行对应的命令。

```bash
# smb client
cd "$SMB_CLIENT_VM_DIR" && bash start.sh
# smb server
cd "$SMB_SERVER_VM_DIR" && bash start.sh
```

登录后确认已在两台虚拟机内以 root 身份操作，核实内核 notes 与构建一致。待 `ens2` 获得 IPv4 地址后，确认两端均已挂载工作目录所在的 NFS 共享。NFS 用于读取脚本和保存日志，计时程序在客户端本地临时目录运行。

```bash
# 两台虚拟机均执行，父提交设 v=parent
v=target
set -o pipefail
# 输入当前虚拟机中工作目录的绝对路径
read -r -p 'work=' work
uname -r
ip -br -4 addr show dev ens2
sha256sum /sys/kernel/notes
cd "$work"
```

在 smb server 用 `lsblk -f` 确认下面的 UUID 对应空闲的 ext4 测试卷，检查 ksmbd 尚未启动、`/usr/local/etc/ksmbd/ksmbd.conf` 中的 `[test]` 指向 `/tmp/s_test`。使用现有卷，不格式化。两版都执行以下命令。

```bash
uuid=159fd87e-6ac3-4d44-b803-3345f43a6f15
mkdir /tmp/s_test &&
mount -t ext4 -U "$uuid" /tmp/s_test &&
systemctl start ksmbd &&
systemctl is-active ksmbd
```

仅目标版首次执行 `bash server.sh create | tee results/target-prepare.log`。[server.sh](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/posix-query-name/server.sh) 在共享根下创建 4 个文件，各写入 5 字节 `hello`。文件名均为 ASCII，长度分别为 64、127、128、129 字节。随机生成的名称保存到工作目录的 `names`。两版均执行以下命令，确认没有其他客户端，核对 ksmbd Build ID、卷、文件名、inode、时间、大小和内容。

```bash
bash server.sh reuse | tee "results/$v-verify.log" &&
cat /proc/fs/ksmbd/server > "results/$v-ctrl.before"
```

## 3. 对照与计时

在 smb client 确认 `/mnt` 空闲且没有其他 CIFS 挂载。用 smb server 的实际 ens2 地址。按提示输入 SMB 测试用户密码。每个阶段由 [client.sh](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/posix-query-name/client.sh) 按 `nounix`、`posix` 顺序分别挂载、核实选项、只读打开文件、执行查询、关闭并卸载。先做不计时的单次查询对照，用于核实计数及区分挂载等操作带来的固定开销。本次两版都在开机约 107 秒后做对照，约 117 秒后开始预热，避开启动阶段。

```bash
# smb client
server=192.168.53.107
read -rs -p 'SMB password ' PASSWD
echo
export PASSWD
bash client.sh "$server" control > "results/$v-control.log" 2>&1 &&
tail -5 "results/$v-control.log"

# 确认 complete control 后，在 smb server 执行
cat /proc/fs/ksmbd/server > "results/$v-ctrl.after"
cat /proc/fs/ksmbd/server > "results/$v.before"

# smb client
bash client.sh "$server" bench > "results/$v-bench.log" 2>&1 &&
tail -4 "results/$v-bench.log"
mountpoint /mnt

# 确认 complete bench 且 /mnt 已卸载后，在 smb server 执行
cat /proc/fs/ksmbd/server > "results/$v.after"
```

每轮只测 64 字节文件名。脚本在客户端本地临时目录编译 [query.c](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/posix-query-name/query.c)，用同一个只读文件描述符 9 做完该挂载的 6 轮。每轮的计时命令如下。

```bash
env -u PASSWD hyperfine --shell=none --runs 1 --style none \
    --output ./out --export-json run.json "./query 200000"
```

- 每轮启动单个进程，循环调用 `statx(9, "", AT_EMPTY_PATH | AT_STATX_FORCE_SYNC, STATX_SIZE, &st)`。每次均检查 `STATX_SIZE` 有效且大小为 5。计时包括进程启动、循环、网络往返、逐次校验和一行汇总输出。挂载、编译、打开文件、读取计数和跟踪在计时外。
- 每轮前后读取 `/proc/fs/cifs/Stats`。要求 `QueryInfos` 增加 200,000，`Creates`、`Closes`、三类失败数和重连数增量均为 0。核实服务端两个窗口各自扣除指定查询后，剩余请求数和状态增量一致。
- 第 0 轮为全量预热，第 1～5 轮为正式数据。包含预热在内的任一轮耗时不超过 10 秒时脚本会停止。复测机器更快时，同步增大 `client.sh` 的 `count` 和 `summarize.py` 的 `N`，从目标版起重新跑完两版。不要按时间动态改变查询次数或只补跑快的轮次。

## 4. 单独跟踪文件名分配

先在 smb client 启动跟踪用例。每次挂载都会预先打开 4 个文件，依次对应文件描述符 9、8、7、6。

```bash
bash client.sh "$server" trace 2>&1 | tee "results/$v-trace-client.log"
unset PASSWD
```

1. 看到 `READY nounix` 后，在 smb server 执行下方两行命令。
2. 看到服务端 `TRACING` 后，在 smb client 按回车。客户端按 64、127、128、129 字节的顺序各执行 10 次相同的强制属性刷新，每次检查大小。
3. 看到 `DONE nounix` 后，在 smb server 按回车关闭跟踪。等脚本完成后，在 smb client 按回车关闭文件并卸载。
4. 看到 `READY posix` 后，将下方的 `mode` 改成 `posix`，重复上述步骤。最终确认 `complete trace` 和 `/mnt` 已卸载。

```bash
mode=nounix
bash trace-server.sh 2>&1 | tee "results/$v-$mode-trace.log"
```

[trace-server.sh](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/posix-query-name/trace-server.sh) 创建独立 tracefs 实例，启用函数跟踪和选定申请大小的 `kmem:kmalloc` 事件，退出时销毁实例。逐请求核对工作线程和调用顺序。两种挂载都会进入 `convert_to_nt_pathname`，其原始路径申请为文件名长度加 2 字节（前导反斜线及 NUL）。仅 POSIX 查询进入 `find_file_posix_info`。本次构建中 `smb2_encode_query_name` 内联到此函数，临时 UTF-16 分配按该调用点单独统计。128 字节文件名的原始路径也申请 130 字节，不能仅按大小识别临时缓冲区。

## 5. 切换到父提交、复算和恢复

在 smb server 检查 `/proc/fs/ksmbd/server`，等待连接及打开文件数归零。先保留目标版的 4 个文件和 `names`。两版均在核验完成后执行下列命令，本次在父提交对比后还进行了第 6 节的交替测试，因此第二次关机前也保留文件和 `names`，到最后一次测试完成才清理。

```bash
# 仅在所有测试结束后执行。若后续还有测试则跳过此行。
bash server.sh cleanup | tee results/cleanup.log

# 每次关机前均执行
grep -E '^clients:[[:space:]]+0$' /proc/fs/ksmbd/server &&
systemctl stop ksmbd &&
umount /tmp/s_test &&
rmdir /tmp/s_test
```

在两端检查内核日志，离开工作目录，确认两个终端都在测试虚拟机内后分别关机。完成目标版测试且拿到数据后，在原构建终端切换到父提交。

```bash
git diff --quiet && git diff --cached --quiet &&
git checkout --detach "$parent" && v=parent
```

重复步骤 1 的构建与核验、步骤 2～4 的启动和测试。两台虚拟机都设 `v=parent`，不再创建测试文件。确认两版内核镜像、配置、客户端模块及工具相同，服务端加载的 ksmbd Build ID 分别与当次构建吻合。拿到父提交的跟踪日志后，在原构建终端执行下列命令。

```bash
set -o pipefail
(cd "$work/results" && python3 ../summarize.py | tee verification.log)
```

[summarize.py](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/posix-query-name/summarize.py) 核对构建产物、启动 ID、实际加载的模块、挂载选项、测试程序、文件、逐轮耗时、命令增量和跟踪记录。输出 `samples.tsv`、`summary.tsv`、`hyperfine.json`。分别计算 5 轮中位数和均值，节省秒数为父提交耗时减目标版耗时，降幅为节省秒数除以父提交耗时乘 100%。负值表示耗时增加。

两版对比完成后，若进行下节的交替测试，先在构建终端暂存父提交模块。将 `pair` 的目录名记下。然后按本节开头的命令停服务、卸载测试卷并关机，保留测试文件。

```bash
pair=$(mktemp -d "$work/pair.XXXXXX") &&
cp x86_64-build/mod/lib/modules/*/kernel/fs/smb/server/ksmbd.ko "$pair/parent.ko" &&
echo "$pair" && sha256sum "$pair/parent.ko"
```

在原构建终端恢复分支并核对 HEAD。此时构建目录还保留父提交产物。

```bash
git checkout "$orig_branch" &&
test "$(git branch --show-current)" = "$orig_branch" &&
test "$(git rev-parse HEAD)" = "$orig_head"
```

## 6. 同次开机交替测试

第一组测试有两个局限。两版分别开机，测量顺序固定。没有改动的 `nounix` 分支也出现明显的时间差。因此再做一组配对实验，复用上面的测试卷、文件和两版模块。实验过程中两台虚拟机各只启动一次。每个测试块都关闭 ksmbd、卸载其模块、加载指定版本并重启服务，连续使用同一版本也执行这套步骤。切换时确认没有连接或打开文件，仅在专用测试虚拟机操作。

在构建终端重新切到目标提交，设 `v=paired`，按第 1 节构建并保存日志。把新编译的目标模块放在父提交模块旁边。与第一组构建摘要逐一核对哈希，要求两种模块与各自的原始产物相同，内核镜像及客户端模块保持不变。

```bash
git diff --quiet && git diff --cached --quiet &&
git checkout --detach "$target" && v=paired
# 执行第 1 节的构建和记录步骤，确认成功后执行
cp x86_64-build/mod/lib/modules/*/kernel/fs/smb/server/ksmbd.ko "$pair/target.ko" &&
sha256sum "$pair"/*.ko
```

两台虚拟机按第 2 节启动，设 `v=paired`，进入相同工作目录。smb server 挂好原卷，启动 ksmbd，只执行 `bash server.sh reuse > results/paired-verify.log` 检查旧文件。smb client 按第 3 节设置 `server` 和 `PASSWD`。先在工作目录生成单轮脚本。只改循环轮数和脚本自身的哈希记录路径。程序、负载、计时命令、挂载参数和校验均保持不变。

```bash
sed 's/for i in {0..5}/for i in 0/; s/ client.sh query.c/ single.sh query.c/' client.sh > single.sh
```

[paired.sh](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/posix-query-name/paired.sh) 按下表选择版本。每块依次测 `nounix` 和 `posix`，每种挂载均完整执行 200,000 次。前两块给每个版本、每种挂载各预热一轮。随后做 4 对正式测试。每个版本各有两次排在前面，两次排在后面。

| 块号 | 第一块 | 第二块 | 用途 |
| --- | --- | --- | --- |
| 0、1 | 目标 | 父提交 | 预热 |
| 2、3 | 目标 | 父提交 | 第 1 对 |
| 4、5 | 父提交 | 目标 | 第 2 对 |
| 6、7 | 父提交 | 目标 | 第 3 对 |
| 8、9 | 目标 | 父提交 | 第 4 对 |

两端对同一块设置相同的 `i`，从 0 按顺序执行到 9。以下以第 0 块为例。服务端的 `pair` 改为第 5 节创建的目录在虚拟机中的路径。

```bash
# smb server
read -r -p 'pair=' pair
i=0
bash paired.sh start "$i" "$pair"

# 显示 READY 后在 smb client 执行
i=0
bash paired.sh client "$i" "$server"

# 显示 DONE 后在 smb server 执行
bash paired.sh finish "$i"
```

确认出现 `CLOSED` 后再开始下一块。所有块完成后，客户端执行 `unset PASSWD`，确认 `/mnt` 已卸载。用以下命令验证每块实际加载的模块、两端启动 ID、挂载和程序摘要、服务端计数、文件、时间门槛及查询结果，并生成两张表。

```bash
set -o pipefail
(cd "$work/results" && python3 ../paired.py | tee paired-verification.log)
```

`paired-summary.tsv` 中，`saved_s` 为两版各自统计量相减，`paired_saved_s` 为每对先做父提交耗时减目标版耗时，再对四个差值统计。配对降幅也先用每对的父提交耗时作分母，再对四个百分比统计。配对结果以四对差值的中位数为主，保留每对原始差值以观察方向是否一致。两组实验分别报告，不混合计算。

复算通过后，删除本次生成的 `single.sh`，按第 5 节清理测试文件、停止服务并关机。在构建终端删掉暂存的两份模块并恢复原分支。最终构建产物为目标版。

```bash
rm -- "$pair/parent.ko" "$pair/target.ko" && rmdir "$pair"
git checkout "$orig_branch" &&
test "$(git branch --show-current)" = "$orig_branch" &&
test "$(git rev-parse HEAD)" = "$orig_head"
```
