# 逐个复测 SMB 缓冲区补丁

使用专用 Fedora x86-64 虚拟机。以下路径适用于本次环境，换环境时按实际测试卷 UUID、共享路径和服务器地址调整。不要对有其他使用者的挂载点、磁盘或服务执行这些步骤。

## 每个补丁测什么

[提交对照](cases.tsv) 中的编号与 [内核补丁](patches/) 一致。以 [汇总表](results/summary.tsv) 的 `iterations` 为每轮次数。下表中 `N` 代表该次数，`client.sh` 会在临时目录编译并执行这些命令。每行分别在目标和其第一父提交的 `nounix`、`posix` 上测试。每种组合预检 12 次，预热 4,096 次（压缩写 48 次），正式测 3 轮。

| 编号 | 每轮操作 | 验证内容 |
| --- | --- | --- |
| 01 | `query 1 /mnt/sba N` | 通过 CIFS_QUERY_INFO 发送文件系统类型 2、类 5、上限 64 的查询，校验 NTFS 及 20 字节结果。 |
| 02 | `query 2 /mnt/sba N` | 类型 1、类 48、上限 128，核对规范化文件名和 UTF-16 长度。 |
| 03 | `query 3 /mnt/sba N` | 类型 1、类 18、上限 256，核对 FILE_ALL_INFORMATION 的名字、前导反斜线和长度。截断的长名另用 `check-local.sh` 检查。 |
| 04 | `query 4 /mnt/sba N` | 类型 3，附加信息 7，输出上限 16 KiB，检查 owner、group、DACL 的偏移和返回字节。 |
| 05 | `compound flush2 N` | 对同一打开句柄发送两项 FLUSH，检查两个响应和 2N 次 Flushes。 |
| 06 | `compound qread256 N` | 定长 FILE_BASIC_INFORMATION 后接 256 KiB READ。检查末项短读返回完整的 4,096 个 A。只减少主响应预留，另行分配的数据缓冲区不计入节省量。 |
| 07 | `query 7 /mnt/sba N` | FSCTL_SRV_ENUM_SNAPS 返回 16 字节的空快照列表。 |
| 08 | `query 8 /mnt/sba N` | FSCTL_LMR_REQUEST_RESILIENCY，每次得到预期的 EOPNOTSUPP。测的是拒绝请求的开销。 |
| 09 | `compound query5 N` | 一个包内发五项 FILE_BASIC_INFORMATION，检查所有响应及 5N 次查询。该用例隔离扫描上限，与重解析点五项链走同一分配分支。 |
| 10 | `vfs 10 /mnt/smb-zero N` | 对已分配的普通 8 KiB 文件执行 FSCTL_SET_ZERO_DATA，范围 [0,4096)。前半段预置为零，后半段全 Z，复测不改变字节内容。 |
| 11 | `vfs 11 /mnt/smb-noholes N` | 对已分配且无洞的 8 KiB 文件先设置再取消稀疏属性，每次 2 个 FSCTL_SET_SPARSE。用 SEEK_HOLE 和文件摘要复核。 |
| 12 | `compress /mnt/smb-comp N` | 在同一位置直接写 4 MiB 的 00 至 ff 重复串，核对 LZ77 协商、N 次 WRITE、4 MiB × N 逻辑写入量及网卡发送量。 |
| 13 | `vfs 13 /mnt/smb-ads:bench N` | 每次从偏移 0 直接请求 4 MiB。命名流只有 1,024 个 S。检查每次短读、N 次 READ 和累计字节数。 |
| 14 | `query 14 /mnt/smb-ea N` | 每次 fgetxattr 读取 user.bench 的 3,072 个 E。检查内容和服务端 QUERY_INFO 请求数。 |
| 15 | `query 15 /mnt/sba N` | 以 64 字节上限请求类型 1、类 59。ksmbd 未实现该类，Linux 每次返回 EIO。只测此错误响应。 |

1～4、7、8、10、11、15 通过 Linux 的 CIFS_QUERY_INFO 发出 CREATE、QUERY_INFO 或 IOCTL、CLOSE 复合请求。打开和关闭测试文件也会有少量额外请求。每轮记录 `/proc/fs/cifs/Stats` 差值并检查无重连。计时用 Python 的 `perf_counter_ns()`，包括启动本地 C 程序、打开、循环操作、结果校验和关闭。编译、挂载、卸载、跟踪、读统计、预检、预热和试跑均在计时区间外。程序固定在客户机 CPU 1。

### 测试客户端的适用范围

- 05、06、09 在原生挂载会话上加载同一份 [复合请求测试模块](compound-client.diff)，仅对 `smb-compound-bench` 启用这些特定组合。普通 Linux 文件操作无法稳定发出完全相同的链。
- 13 使用同一份 [命名流测试模块](stream-client.diff)。POSIX 挂载正常协商，只有读取测试路径时使用 Windows 风格的打开和路径查询，省略 POSIX CREATE 上下文。否则冒号按普通文件名处理，不能测到命名流。此结果适用于命名流读取，不代表原生 POSIX 文件的读取速度。
- 两份模块各只编译一次。对照双方的客户端源码与各自模块基线一致，测试模块不进入 15 个内核补丁。其余用例使用对应构建的原生 CIFS。

## 复现流程

### 准备工作目录

需有本机以下 3 个独立的交互终端。

```bash
bash ~/ssh-from-ai.sh 1  # ai-build
bash ~/ssh-from-ai.sh 2  # qemu99 客户端
bash ~/ssh-from-ai.sh 3  # qemu98 服务端
```

各终端空闲时用 `printf '%s@%s\n' "$(id -un)" "$(hostname)"` 核对身份。编译终端应为 `chenxiaosong@workspace-fedora`。QEMU 终端在 Docker 中应为 `root@workspace-fedora`，在虚拟机中为 `root@gnu`。仅在已确认处于虚拟机内时使用 `poweroff`。若有旧虚拟机先关机，等 QEMU 退出并复核 Docker 身份。

在 ai-build 终端建立独立工作目录。使用 9p 的构建目录传递文件和日志。确保两台虚拟机都能读写本次临时目录及其 results 子目录，计时程序在客户机本地临时目录运行。内核仓库应已包含 [cases.tsv](cases.tsv) 中的提交。

```bash
cd /home/chenxiaosong/code/kernel-for-ai
src=/home/chenxiaosong/code/tmp/gnu-linux/smb/test/optimization/smb-buffer-series
d=$(mktemp -d "$PWD/x86_64-build/smb-series.XXXXXXXX")
mkdir "$d/results"
cp "$src"/*.sh "$src"/*.c "$src"/*.py "$src"/*.diff "$src"/cases.tsv "$d/"
cp "$src/results/summary.tsv" "$d/reference.tsv"
echo "/tmp/9p/${d##*/}"
orig_branch=$(git symbolic-ref --short HEAD) && orig_head=$(git rev-parse HEAD)
git diff --quiet && git diff --cached --quiet
```

### 按版本构建

完整复测从版本 15 依次到 0。只测一个编号 T 时，先取 V=T，再取 V=T−1。V=0 是第一个补丁的父版。目标版的正式计时完成后才切换到父版。相邻两对可以共用一次构建和启动，分别运行不同的用例。每次必须检查上一条命令成功，出现错误先停止，保留工作区改动并恢复原分支。

```bash
v=15
if ((v)); then
    ref=$(awk -v v="$v" '$1==v {print $2}' "$d/cases.tsv")
else
    ref=$(awk '$1==1 {print $3}' "$d/cases.tsv")
fi
target=$(git rev-parse --verify "$ref^{commit}") &&
parent=$(git rev-parse --verify "$target^1") &&
printf '%s %s %s %s\n' "$orig_branch" "$orig_head" "$target" "$parent" &&
git diff --quiet && git diff --cached --quiet && git checkout --detach "$target" &&
log=$(mktemp) && bash ../x86_64-build.sh all > "$log" 2>&1
rc=$?
printf 'build_rc=%s\n' "$rc"
grep -Ei 'fail|error:|warning:|\*\*\*|^Kernel:|MODPOST|DEPMOD|configuration written|No change to' "$log"
bash "$d/record-build.sh" "$v" "$log" "$rc"
# 只在首次成功构建后执行一次
bash "$d/test-modules.sh" compound stream
```

检查配置、bzImage、模块编译和安装阶段。每次构建通过后，在两条 QEMU 终端分别从 Docker 启动。

```bash
# qemu99
cd /home/chenxiaosong/qemu-kernel/vm/99.fedora/ && taskset -c 16-19 bash start.sh
# qemu98
cd /home/chenxiaosong/qemu-kernel/vm/98.fedora/ && taskset -c 20-23 bash start.sh
```

两端登录后都执行下列命令。每次用实际目录与版本号替换示例。测试脚本会核对内核 notes 和实际加载模块的 Build ID。仅靠 `uname -r` 无法区分这些版本。

```bash
printf '%s@%s\n' "$(id -un)" "$(hostname)"
uname -r
ip -br -4 addr show dev ens2
d=/tmp/9p/smb-series.XXXXXXXX
cd "$d"
v=15
set -o pipefail
dmesg -n 3
```

### 启动 ksmbd 和计时

服务端先核对 `lsblk -f`、`systemctl is-active ksmbd`、`/usr/local/etc/ksmbd/ksmbd.conf`。脚本使用已有 ext4 测试盘，不调用会重新格式化设备的初始化脚本。共享 `test` 指向 `/tmp/s_test`，`test3` 指向 `/tmp/s_test3` 并启用 `streams_xattr`。所有版本都用 bind mount 将同一测试卷用于两个路径。服务端配置文件保持不变。

```bash
# qemu98，整个实验第一次用 create，后续均用 reuse
op=create
bash server.sh "$v" "$op" > "results/$v-server.log" 2>&1 && cat "results/$v-server.log"
```

客户端从服务端 `ens2` 获取实际 IP。挂载公共选项为 `vers=3.1.1,username=root,actimeo=3600,nohandlecache,closetimeo=0,nosharesock`。依次增加 `nounix`、`posix`，每种模式分开挂载并核对生效选项。12 增加 `cache=none,compress,wsize=4194304`。13 使用 `test3` 并增加 `nomapposix,noserverino,cache=none,rsize=4194304`。

```bash
# qemu99
ip=192.168.53.107
read -rs -p 'SMB password ' PASSWD
export PASSWD
t=15                       # 用例号，可为 v 或 v+1
```

每个版本、用例先做一次独立的短跟踪。qemu98 同步设置相同的 `t`。跟踪结束后才允许正式计时。

```bash
# qemu98
t=15
bash trace.sh "$v" "$t" start
# qemu99
bash client.sh "$ip" "$v" "$t" 4 0 > "results/$v-$t.probe" 2>&1
# qemu98
bash trace.sh "$v" "$t" end
```

qemu99 正式测量。先用汇总表中的固定次数复测。换机器时可在目标版上把末尾的轮数参数改成 0，试跑确定两种模式中较快者也能持续约 14 秒的次数。必须在正式计时之前确定次数，父版沿用。任一正式轮不超过 10 秒应增大次数并重测整对，不能混用不同次数的结果。

```bash
n=$(awk -v t="$t" '$1==t && $5=="nounix" {print $6}' reference.tsv)
bash client.sh "$ip" "$v" "$t" "$n" 3 > "results/$v-$t.log" 2>&1 &&
tail -1 "results/$v-$t.log"
```

得到父版数据后在 ai-build 执行 `python3 "$d/summarize.py" "$d/results" "$t"`，查看本对比较并确认核验通过。全套测试时，版本 14 至 1 先测编号 V+1 的父版数据，再测编号 V 的目标版数据。完成该版本后，用 `findmnt -M /mnt` 确认客户端已卸载，服务端执行下列命令。

```bash
# qemu98，最后一次把 stop 换成 cleanup，仅清除此次创建且已核实 inode 和内容的文件
bash server.sh "$v" stop > "results/$v-stop.log" 2>&1
```

到达空闲提示符并重新确认各自均为 `root@gnu` 后分别关机，等出现 Docker 提示符并核对身份，再开始下一次构建。全部跑完后，在 ai-build 汇总、对比并恢复原分支。

```bash
python3 "$d/summarize.py" "$d/results"
git checkout "$orig_branch" &&
test "$(git branch --show-current)" = "$orig_branch" &&
test "$(git rev-parse HEAD)" = "$orig_head"
```

`summarize.py` 校验第一父提交关系、两端重启、相同的内核镜像和配置、相同的非被测模块、服务端配置、测试文件、挂载参数、客户端压测工具及各轮请求数。通过后生成 `samples.tsv` 和 `summary.tsv`。若需恢复最新构建产物，恢复源码后在 ai-build 重新执行 `bash ../x86_64-build.sh all` 并核对日志。退出空闲 Docker 会话使用 `tmux det`。

### 单独复核 13 号的 READ 请求长度

本次在所有正式测试完成后保留测试文件，先用 `stop` 卸载。再按上述构建步骤依次测试版本 13 和版本 12，保存构建日志时分别给 `record-build.sh` 传入标签 `13x` 和 `12x`。每次启动两台虚拟机并运行 `bash server.sh "$v" reuse`。两次分别确认模块 Build ID 与计时版本相同。在两端设置同一标签 `v`，并在客户端按前述方法设置 `ip` 和 `PASSWD`。按下列顺序执行。

```bash
# qemu98
bash stream-probe.sh "$v" start
# qemu99
bash stream-probe.sh "$v" client "$ip"
# qemu98
bash stream-probe.sh "$v" stop
```

两次均捕获 40 个 `offset=0x0 len=0x400000`，每种模式 20 个。父版的 `smb2_alloc_read_buf` 申请了 40 次 4,194,304 字节，目标版省掉全部 40 次。两版都读取 1,024 字节的流，仍需扩展属性缓冲区。只比较这次短跟踪的分配情况，耗时统计不包含以上操作。最后一台服务端执行 `bash server.sh 12x cleanup` 后关机，按前述步骤恢复分支并重新构建分支顶端。

## 局部回归测试

在内核根目录运行 `bash "$src/check-local.sh"`。需要 Git、GCC、Python 3、ASan、UBSan 和配置完毕的 x86_64-build 目录。脚本从固定提交提取相关函数。检查包括响应大小、复合响应偏移和对齐、规范化与完整名称的截断、流读取、零区间和压缩采样。内存分配与文件操作使用测试替身。这些检查与虚拟机端到端计时分开报告。

## 如何解读

每行节省秒数 = 父版中位数 − 目标版中位数。降幅 = 节省秒数 ÷ 父版中位数 × 100%。先用未舍入的纳秒值计算。负值表示本次变慢。同一版本只启动一次，每个用例每种挂载仅有 3 轮，且目标版先测。保持单项补丁是唯一有意改变的因素，仍可能受到主机调度、启动顺序和缓存的影响。两边耗时区间重叠时不据此认定稳定收益。每个用例代表一条选中的路径，不把不同操作和挂载模式的数字相加。
