# ksmbd 响应缓冲区逐补丁复测

[复测报告](report.md) · [逐轮原始计时](results/samples.tsv) · [计时汇总](results/summary.tsv) · [每请求申请字节](results/memory.tsv) · [全部分配分类](results/allocations.tsv) · [补丁目录](../README.md)

范围为 `63882ae69339..1c742d48753f`。按 [cases.py](cases.py) 的顺序，分别把每个目标与其第一父提交对比。跳过重构 `40f4531b39f2` 的独立测试，仍用它作 `d7ee225b2034` 的基线。每对先完整测目标再测父提交。每批先完成全部计时，再重新构建和启动，逐对做调试。每阶段均使用独立目录。

## 怎么读结果

每个计时场景分别在 `nounix` 和 `posix` 下预热，再按固定工作量计时。每个版本、场景和模式各测 5 轮，共 440 个正式样本。01、02 使用重新采集的 80 个样本和调试记录，03–16 沿用原有的 360 个样本和调试记录。[01、02 的上次 10 轮记录](history/ten-rounds/README.md)仅存档。任一正式样本 ≤ 10 秒则拒收，调大 [client.py](client.py) 的次数后重测整对。对每组取正式轮次的中位数，节省时间为父提交减目标，降幅为节省时间除以父提交。正值表示耗时减少。均值、样本标准差、最快和最慢轮见汇总表。保存纳秒原值，不剔除慢轮。

挂载、编译、准备数据、预热、读取计数器、卸载和服务端跟踪都在计时外。测量覆盖客户机执行工具、协议往返和服务端处理。相同负载下对比每批耗时。工作量与早期报告有差异，绝对秒数不能直接横向比较。两种模式顺序固定，每版只有一次启动，各轮共享同一虚拟机和缓存环境，宿主机调度和随时间变化的负载会影响结果。

| 序号 | 场景与每次工作量 | 校验重点 |
| --- | --- | --- |
| 01 | 小目录树遍历 2,000 个子目录，每个含一个文件。大目录含 10,000 个文件 | 条目数及每批 QUERY_DIRECTORY 次数 |
| 02 | 取 96 B 或 660 B 的 ACL，保持文件打开 | 每次 2 个独立安全查询，检查描述符 |
| 03 | 用 xfs_io 复制 4 KiB，最多 1,000 块一批 | 每块 2 个 IOCTL，检查目标内容，恢复全零 |
| 04 | 查询默认流，或默认流加两个命名流 | 检查名称、长度和流大小 |
| 05 | readlink 读取 1,067 B 的 MF 符号链接 | 每次 1 个 READ，逐个核对目标 |
| 06 | libsmb2 6.2 直连，每个复合请求在偏移 0 写入 1,024 个 W | 协商、POSIX 上下文、3 个响应及服务端总计数 |
| 07 | 3 MiB 稀疏文件上执行 seek 或 fiemap | 16 B 或 16 KiB 上限，核对数据和空洞边界 |
| 08 | 对含 2,000 个对象的目录递归读取 EA | 每遍无属性 2,000 次查询，有属性 8,000 次。两组每轮各 152,000 次 |
| 09 | FS_FULL_SIZE_INFORMATION 或 FILE_BASIC_INFORMATION | 64 B 上限，校验响应 |
| 10–12 | 文件系统属性、规范化名称、所有者及组和 DACL | 校验对应的复合查询返回 |
| 13 | 一组两次 FLUSH | 每轮 FLUSH 计数为组数两倍 |
| 14 | 不支持的 FSCTL_LMR_REQUEST_RESILIENCY | 应返回 EOPNOTSUPP |
| 15 | 一组五次 FILE_BASIC_INFORMATION | 每组五次查询，逐条验证 |
| 16 | 不支持的 FILE_ID_INFORMATION | 应返回 EIO |

[early.py](early.py) 实现前八个补丁中的常规工具负载。[client.py](client.py) 在客户机 vCPU 1 串行运行，普通场景预热约 1/24 批，检查 CIFS Stats 命令增量和重连。路径查找允许少量附加查询。06 单独用 [direct.py](direct.py) 调用[原直连程序](../compound-write-reply/libsmb2/client.c)，两种模式各有 1 个准备请求、1 整轮预热和 5 轮正式样本（SMB_ROUNDS=5）。其 CIFS 计数列留空。13、15 及若干调试用例使用临时 CIFS 模块，在临时提取的源码上应用 [公共复合请求补丁](../common/compound-client.diff)，额外的调试请求再应用[扩展补丁](extra-client.diff)，同一对的两端复用该模块。服务端始终使用当次内核构建的 ksmbd。

## 准备环境

需要一台 x86_64 LLVM 构建机和两台 Fedora QEMU 客机，每台 4 个 vCPU。构建机已配置 `x86_64-build`，启用模块版 CIFS、ksmbd、CIFS_STATS2、function tracer、kprobe events 及 kmem 跟踪。构建机与客机通过 9p 共享构建输出目录。常规测试工具包括 Python 3、GCC、acl、attr、xfsprogs、cifs-utils、util-linux。06 在 Ubuntu 准备校验过的依赖，在 Fedora 用 GCC、patch 和 krb5-devel 编译程序。

使用专用测试机，确认 `[test]` 指向 `/tmp/s_test`，ksmbd 未运行，测试盘未挂载，客户端没有其他 CIFS 挂载，`/mnt` 空闲。本机 ext4 测试卷 UUID 写在 [guest.sh](guest.sh) 和 [server.py](server.py) 中。换盘前先确认用途，再同步更新 UUID。脚本不格式化磁盘。首次创建时拒绝覆盖同名路径，后续启动及停止服务时校验 inode、内容、权限和相关扩展属性。仅在整批结束且校验一致后删除本次创建的文件。

构建终端执行一次以下命令并保持同一终端。另开两个独立终端启动 qemu99 客户端和 qemu98 服务端。每步核对返回值，失败时暂停该对，保留日志并恢复分支。

```bash
cd /home/chenxiaosong/code/kernel-for-ai
src=/home/chenxiaosong/code/tmp/gnu-linux/smb/test/optimization/retest
orig_branch=$(git symbolic-ref --short HEAD) && orig_head=$(git rev-parse HEAD)
git diff --quiet && git diff --cached --quiet
work=$(mktemp -d "$PWD/x86_64-build/pair.XXXXXXXX")
```

## 每对构建

计时阶段 `phase=timing`，调试阶段 `phase=memory`。全量复测时各阶段按 `n=1` 至 `16` 依次运行。仅重测前两对时使用新建的工作目录，按计时 01、计时 02、调试 01、调试 02 的顺序执行，最后在调试 02 的父版清理测试对象。每对仅准备一次目录。06 可向 prepare.py 传入 `--libsmb2 路径`，复用[准备脚本](../compound-write-reply/libsmb2/prepare.sh) 生成的 deps 和 libsrc。

```bash
phase=timing
n=1
python3 -B "$src/prepare.py" "$work" "$phase" "$n"
printf -v d '%s/%s/%02d' "$work" "$phase" "$n"
echo "/tmp/9p/${d#*x86_64-build/}"
tag=target
```

用 [build.sh](build.sh) 核对父子关系及工作区，执行 `git checkout --detach` 后调用 `bash ../x86_64-build.sh all`。即使退出码为零也检查 olddefconfig、bzImage、modules、modules_install 四个阶段，并保存内核及模块标识。目标版完成双机测试、关机和单侧核验后，改为 `tag=parent`，从下面这一步开始重复。

```bash
bash "$d/build.sh" "$tag"
printf 'build_rc=%s\n' "$?"
```

两个客机启动终端分别核实 Docker 身份、启动脚本和当次 bzImage 摘要。仅在已确认身份为 `root@gnu` 的客机内执行关机。

```bash
printf '%s@%s\n' "$(id -un)" "$(hostname)"
grep -nE '^(kernel_version|build_dir|build_path)=' start.sh
sha256sum /home/chenxiaosong/code/kernel-for-ai/x86_64-build/arch/x86/boot/bzImage
# qemu99 在 99.fedora 中执行
taskset -c 16-19 bash start.sh
# qemu98 在 98.fedora 中执行
taskset -c 20-23 bash start.sh
```

## 在两台客机运行

登录后两端都检查身份、内核、9p 及网卡，输入本次构建终端打印的路径。将 n 和 tag 设为当前值，ip 取服务端 ens2 的实际地址。相同的 uname 版本不足以确认补丁，测试程序还核对内核 notes、CIFS 和 ksmbd 模块的 Build ID。

```bash
printf '%s@%s\n' "$(id -un)" "$(hostname)"
uname -r
findmnt -M /tmp/9p -t 9p
ip -br -4 addr show dev ens2
read -r -p 'guest directory ' guest
cd "$guest"
dmesg -n 3
n=1
tag=target
ip=192.168.53.107
set -o pipefail
```

服务端首次设 `op=create`，之后每次启动均设 `op=reuse`。首次创建后在构建终端执行 `cp "$d/results/tree.sha256" "$work/"`，后续 prepare.py 将清单复制到新目录。

```bash
# qemu98
op=create
bash guest.sh "$op" "$tag" "$n" "$ip" |& tee "results/$tag-$op.log"
# qemu99
bash guest.sh init "$tag" "$n" "$ip" |& tee "results/$tag-init.log"
read -rs -p 'SMB password ' PASSWD
export PASSWD
```

**计时阶段**仅执行以下客户机命令。06 另在服务端计时前后各执行一次 `cat /proc/fs/ksmbd/server > "results/$tag-write-$point.log"`。分别设 `point=pre` 和 `point=post`，确认连接数和打开文件数已归零。

```bash
bash guest.sh time "$tag" "$n" "$ip" |& tee "results/$tag-time.log"
```

**调试阶段**在第 06 对先按文末步骤做仅连接对照。所有补丁都先在服务端启动跟踪，看到 READY 后在客户端运行短请求。客户端通过 9p 控制跟踪窗口，最终通知服务端移除探针。确认输出 trace disabled。

```bash
# qemu98
python3 -Bu trace_vm.py serve |& tee "results/$tag-serve.log"
# qemu99
bash guest.sh trace "$tag" "$n" "$ip" |& tee "results/$tag-trace.log"
```

[trace_vm.py](trace_vm.py) 在私有 tracefs 实例里记录 `smb2_allocate_rsp_buf` 入口、x86_64 上 `__kvmalloc_node_noprof` 的首参数、`kmem:kmalloc` 的 `bytes_req` 和后续 SMB 命令处理函数。[memory.py](memory.py) 按线程和顺序配对，检查缓冲区是否溢出，并要求命令链与次数符合负载。路径查找产生的 9,388 B 或 9,404 B 查询仍列入完整分配表。对照项来自每个目标提交的 `Memory Savings` 原文，逐行核对父版、目标版字节数及两位小数的降幅。复合请求已含填充。指标只覆盖每次请求的主响应缓冲区申请量。分配器取整、实际驻留内存、其他 iov 和缓存不在测量范围内。kmalloc 事件确认的是申请参数，较大的申请可能回退到 vmalloc。

## 结束每版并复核

```bash
# qemu99
unset PASSWD
bash guest.sh restore "$tag" "$n" "$ip" |& tee "results/$tag-restore.log"
# qemu98，仅最后一次调试的父版改用 op=cleanup
op=stop
bash guest.sh "$op" "$tag" "$n" "$ip" |& tee "results/$tag-$op.log"
```

两端分别保存内核版本、boot ID、时钟源、vCPU、IP 与内核警告，确认无挂载和测试进程残留后关机。

```bash
vm=99  # 服务端设为 98
(uname -r; cat /proc/sys/kernel/random/boot_id /sys/devices/system/clocksource/clocksource0/current_clocksource; nproc; ip -br -4 addr show dev ens2; { dmesg -l emerg,alert,crit,err,warn | grep -Ei 'x86 CPU feature dependency|clocksource|watchdog|Oops|WARNING:|BUG:|Call Trace:|kernel panic|soft lockup|hung task|blocked for more than|reconnect|I/O error' || true; }) > "results/$tag-qemu$vm.log"
printf '%s@%s\n' "$(id -un)" "$(hostname)"
poweroff
```

在原构建终端检查当前版本。目标端成功后再构建父提交。

```bash
(cd "$d" && python3 -B "$src/$phase.py" "$n" --tag "$tag")
```

父提交也完成后，先比较再恢复分支，核对原 HEAD。恢复源码不会改变构建产物。pack.py 为每对生成独立压缩包，复测时通过 `--dest` 选择新输出目录。

```bash
(cd "$d" && python3 -B "$src/$phase.py" "$n")
git checkout "$orig_branch" &&
    test "$(git branch --show-current)" = "$orig_branch" &&
    test "$(git rev-parse HEAD)" = "$orig_head"
python3 -B "$src/pack.py" "$d" --dest "$work/results"
```

## 从归档复算

需要 Python 3.11 或更高版本。以本目录的 [results](results/) 为例，先校验文件，再从 32 份 ZIP 中重新读取构建、客机、计时与跟踪记录。去掉 `--kernel` 可在没有内核仓库时使用归档中的提交说明。复算在临时目录中进行，程序会逐项比较原始数据复算出的 TSV 与包内对应表。全套核对通过后才重写结果目录下的汇总表和上一级的 report.md。

```bash
(cd "$src/results" && sha256sum -c SHA256SUMS)
python3 -B "$src/report.py" --kernel /home/chenxiaosong/code/kernel-for-ai
```

复算新一批数据时加 `--results "$work/results"`。复算需要 16 对的完整归档。如果只重测前两对，就把原有 03–16 的计时和调试归档及相关日志复制到新结果目录，再运行复算。脚本分别核对前两对及后 14 对的清单和计时、跟踪顺序，并跨批次核对环境与构建标识。输出的 [comparison.tsv](results/comparison.tsv) 中 `difference_pp` 表示本轮耗时降幅减去提交说明里的降幅，单位是百分点。

## 06 仅连接对照

06 的内存阶段在开启跟踪前做一次仅连接的对照。服务端先记录 `/proc/fs/ksmbd/server`，客户端建立并断开两次连接，服务端再次记录计数。确认连接和打开文件均为零，然后再运行上文的 trace 步骤。

```bash
# qemu98
cat /proc/fs/ksmbd/server > "results/$tag-write-control-before.log"
# qemu99
python3 -Bu direct.py "$ip" "$tag" connect |& tee "results/$tag-connect.log"
# qemu98
cat /proc/fs/ksmbd/server > "results/$tag-write-control-after.log"
```

## 本轮环境与观察

2026-12-19（北京时间）在 `/home/chenxiaosong/code/kernel-for-ai` 逐次切换源码并编译。客户端 qemu99 为 `192.168.53.108`，服务端 qemu98 为 `192.168.53.107`。两端使用 `7.4.0-rc6+`、kvm-clock 和 4 个 vCPU。客户端 QEMU 绑定宿主机 CPU 16–19，服务端绑定 20–23。配置中 CIFS 和 SMB_SERVER 为模块，开启 CIFS_STATS2，关闭 KASAN。ksmbd 使用原有 test 共享和同一 ext4 卷，未改服务配置。首次测完 16 对后清理了测试对象。重测前两对时重新创建了同样规模的目录树。每批清单均包含 23,019 个路径，批内所有版本和两个阶段复用同一批对象。

- 各提交只改动服务端源文件 `fs/smb/server/smb2pdu.c`，内核镜像可以相同。每次均重新检出和构建，以运行时的 ksmbd 模块 Build ID 区分补丁，另记录内核 notes 和客机 boot ID。
- 两台客机启动时均出现 x86 CPU 特性依赖警告。关机后 QEMU 报 `qemu-ifdown` 返回 256。两端均正常关机并回到 Docker，后续启动每次重新核对网卡、实际地址和共享。只归档与测试有关的诊断信息。
- 前两对重测的 80 个正式计时窗口内，客户端记录的各项 CIFS 命令失败数增量均为 0。服务端停服前的全局统计包含挂载等计时外操作，计时阶段 01、02 的目标版与父版每次均记录 8 个 `error/other`，调试阶段 01 为 8 个，02 为 4 个。未单独跟踪这些状态码的来源。
- [小目录遍历](results/01-timing.zip)中，父版和目标版的 `QUERY_DIRECTORY` 次数相同，nounix 每轮 104,364 次，posix 每轮 104,494 次。父版每轮还发出 5,635–10,983 次（nounix）或 5,723–11,129 次（posix）`QUERY_INFO`，目标版分别为 52 次和 48–52 次。这些附加请求也计入端到端耗时，不能把全部降幅归因于分配和清零。[目录查询计数表](report.md#p01)列出了两种负载的完整范围。
- [复合写计时](results/06-timing.zip)中每版 CREATE、WRITE、CLOSE 各增加 2,160,002 次，写入 2,211,842,048 字节。两版全局 error 计数均增加 2。[仅连接对照](results/06-memory.zip)中同一程序按两种模式建立并断开连接，未发送 CREATE、WRITE、CLOSE，写入 0 字节，全局 error 也增加 2。计时程序逐条检查三条命令的响应和写入长度。
- 申请量与分配器取整可从 [01 的跟踪记录](results/01-memory.zip)区分。例如 `target-dir-small-nounix.trace` 中请求 16,028 B，kmalloc 记录 16,384 B。父版申请 4,194,756 B 时可见 kmalloc 返回空指针，随后请求仍成功，因此不能把此次失败尝试的 `bytes_alloc` 计作实际占用。

首次全量测试的内存阶段，第 13 对的首次目标版启动中，qemu98 的时钟看门狗消息打断了自动登录提示。两台客机均已登录，未发送测试请求。记录[控制台片段](results/13-boot-retry.log)后正常关机，重新构建并启动这一对。该次启动未纳入统计。
