# 普通星号枚举的复测方法

## 版本与构建

在两台空闲的 Fedora QEMU 上按 `build-test-kernel` 的流程验证。宿主工作区为 `/home/chenxiaosong/code/kernel-for-ai`，在 `for-ai` 的 `fcecfcd6597b15c01e1f1c8bea6b93135b863273` 上仅应用 [ksmbd.patch](ksmbd.patch)。它和[第二轮原型](history/prototype/server-suffix.patch)的代码改动相同。无需更换启动镜像来比较两个模块。

复测时用独立工作区和新的输出目录，保留原始结果。以下为本次准备工作的核心命令。提交后复现时在独立工作区从上述基线开始，先应用该 diff，保证它是唯一的未暂存修改。

```bash
d=/home/chenxiaosong/code/tmp/gnu-linux/smb/test/optimization/ksmbd-literal-suffix
r=$(mktemp -d "$d/retest.XXXXXXXX")
echo "$r"
git apply --check "$d/ksmbd.patch" && git apply "$d/ksmbd.patch"
```

在 `ai-build` 环境中确认身份为 `chenxiaosong@workspace-fedora`，进入同一内核树。填入上面的 `d` 和 `r`，每一步检查通过再继续。

```bash
set -o pipefail
bash ../x86_64-build.sh all 2>&1 | tee "$r/kernel.log"
printf 'build_rc=%s\n' "$?" | tee "$r/kernel.rc"
bash "$d/scripts/modules.sh" >"$r/modules.log" 2>&1
printf 'modules_rc=%s\n' "$?"
tail "$r/modules.log"
```

检查 [kernel.log](results/kernel.log) 中配置、bzImage、模块、安装和 DEPMOD。为保持两版构建方式相同，[modules.sh](scripts/modules.sh) 从基线提取两份干净的源码，只给其中一份打补丁，分别使用同一内核输出目录和 LLVM 构建 ksmbd。比较优化版源码与工作区、优化版 `smb2pdu.o` 和内核树内构建的同一目标文件的 .text 段。核对 [modules.log](results/modules.log) 中两个 text 哈希。两份外部模块的 SHA-256 也和上一轮一致。每次装载核对模块的运行时 srcversion，记录 .ko 哈希。

在本地 x86_64 内核根目录编译。使用既有的 libsmb2 6.2 静态库，哈希由脚本检查。

```bash
stage=$(sed -n 's/^STAGE=//p' "$r/modules.log" | tail -1)
usr=x86_64-build/pair.8weOYfrU/memory/06/libsmb2/deps/usr
bash "$d/scripts/prepare.sh" "$stage" "$usr" > "$r/tools.log"
python3 -B "$d/scripts/check-matcher.py" > "$r/matcher.log"
bash "$d/scripts/check-layout.sh" "$stage" > "$r/layout.log"
basename "$stage"
```

[check-matcher.py](scripts/check-matcher.py) 提取当前内核树的原匹配器、字符表、strncasecmp 及补丁实际使用的筛选条件，在用户态用 signed 和 unsigned char 分别对照。它涵盖所有非零单字节组合、短字符串及包含通配符的模式、最长到 256 字节的后缀。每种 5,524,172 例，是辅助语义检查。真实 SMB 查询的检查见下文。

## 两台来宾

依次检查 `start.sh` 指向的镜像，启动后确认两台为 `root@gnu`、`7.4.0-rc6+`、各 4 个 vCPU。确认 `findmnt -M /tmp/9p -t 9p` 成功，进入 `/tmp/9p/` 下与 stage 同名的目录。启动前服务和挂载均空闲。临时记录原打印级别，两台都用 `old=$(awk '{print $1}' /proc/sys/kernel/printk); dmesg -n 3` 减少控制台输出。

qemu98 的 ksmbd 既有 `test` 共享指向 `/tmp/s_test`。确认其不存在、`/tmp` 是 tmpfs，创建专用数据。未运行会初始化虚拟磁盘的脚本，未改共享配置。

```bash
mkdir /tmp/s_test && python3 -B fixture.py create >logs/fixture.log
```

qemu99 使用 `ip -br a show ens2` 核对对端地址，确认 `/mnt` 空闲。直接用 libsmb2 建连，不挂载。通过环境传入专用共享口令。

```bash
export SMB_SERVER=192.168.53.107
read -rs -p 'Test share password ' PASSWD
export PASSWD
```

下表每次先启动服务端，再启动客户端。等两个终端本组均成功返回后进入下一组。两台通过共享目录的空文件同步。初次实验先跑默认调度版 [run-default.sh](scripts/run-default.sh)，随后增加了固定 CPU 的测试分支。[run.sh](scripts/run.sh) 可执行所有组。两次编译的普通 query 程序哈希相同，默认调度各组顺序文件相同。

| qemu98 | qemu99 |
|---|---|
| `bash run.sh server smoke` | `bash run.sh client smoke` |
| `bash run.sh server tmpfs` | `bash run.sh client tmpfs` |
| `bash ext4.sh ext4` | `bash run.sh client ext4` |
| `bash run.sh server pincheck` | `bash run.sh client pincheck` |
| `bash run.sh server pinned` | `bash run.sh client pinned` |
| `bash run.sh server pinmore` | `bash run.sh client pinmore` |

[ext4.sh](scripts/ext4.sh) 在来宾 tmpfs 内新建 192 MiB 稀疏文件，创建 ext4，使用 loop 挂载，生成相同文件名并临时 bind 到 `mf-bench`。结束时停止服务、卸载并删除临时镜像。测的是热目录，不能推断冷盘的性能。固定 CPU 组在 tmpfs 上运行。qemu99 的查询程序固定在其 vCPU 2，建立连接后等 qemu98 将该次连接唯一的 ksmbd TCP 线程固定在服务端的 vCPU 2，验证后才开始预热。未调整虚拟机宿主调度、网卡中断或工作队列配置。

## 测量和判定

* [fixture.py](scripts/fixture.py) 生成 20,000 个带日期、序号、扩展名的普通空文件，其中大小写混合的 PDF 为 200 项。辅助目录有 8,192 个短名和 216 个边界用例。每组首对用 [verify.py](scripts/verify.py) 逐个核对 21 种目录和搜索模式组合，另比对跨模块的输出顺序。
* [query.c](scripts/query.c) 复用同一个 SMB 3.1.1 连接，独立发 CREATE、一个或多个 QUERY_DIRECTORY 直到 NO_MORE_FILES、CLOSE。使用 FILE_ID_FULL_DIRECTORY_INFORMATION，输出上限 65,536 字节。普通星号包括点目录共 20,002 项和 57 个数据页，PDF 为 200 项和 1 个数据页。每次扫描与该样本首轮逐项比较 UTF-16 文件名、顺序及页数。每个样本单独预热 6 次，按 CLOCK_MONOTONIC 测量后续固定次数的整个批次，登录、预热、断开不计时。
* [plan.py](scripts/plan.py) 事先生成顺序表。两对共四个样本为一块，块内呈 ABBA 或 BAAB，交替抵消缓慢漂移。每个样本都重启服务并重载模块。主试验 28 对，每样本 120 次全量枚举。另在四个块结束后各插入 1 对同一基线重载，标记为 A/A，单独统计。ext4 12 对，每样本 120 次。固定 CPU 第一组 16 对，每样本 80 次。第一组区间较宽，另用独立顺序表预定并完整运行 32 对，每样本同样 80 次。两组都单独保留，复测由第一组结果触发。tmpfs 和 ext4 各有 8 对另外运行 250 次 PDF 筛选。预检每样本只计 3 次，独立保存。
* [stats.py](scripts/stats.py) 对等量工作的成对样本计算 `d = ln(基线耗时 / 优化耗时)`，再将均值转换为 `100 × (exp(mean(d)) − 1)` 的吞吐变化率。用配对对数比的 Student t 区间及单侧 95% 下限估计不确定性。另把同一块两对取平均后重算，检查时序影响。区间依赖样本或块近似独立的假设。单次扫描、文件项和结果页都不算独立重复。
* 对主试验检查双侧 95% 区间是否整体落在零以下，同时用单侧 95% 下限和 −5% 比较。5% 是本轮用于检验能否排除明显回退的参考线。未检出下降不能证明差异精确为零。其他组独立报告，未合并原始样本，也没有减去 A/A 的测量差。逐批秒数的中位数、降幅和配对比值是不同统计量。
* 服务端和客户端记录全量枚举前后的 /proc/stat。忙碌 ticks 累加 user、nice、system、irq、softirq。采样覆盖预热和同步开销，包含来宾其他任务，不等同于 ksmbd 独占 CPU 时间。仅作辅助判断。

### 辅助检查

[sensitivity.py](scripts/sensitivity.py) 将每个完整的四样本测试块轮流移出一次，报告剩余测试块配对吞吐变化的最小和最大值，用于观察是否有单块主导结果。正式估计不删除任何数据。附表还列出严格高于 −5% 的配对数以及单侧符号检验的 p 值。符号检验针对配对中位数，需要独立配对的假设，与配对几何均值区间含义不同。

[反汇编](results/match-path.log) 记录 `__query_dir()` 中从 veto 检查到通用匹配器的指令。优化版遇到 `*` 时读取私有结构偏移 36 处的 `suffix_len`，值为 0，跳到原通用比较。后缀限定模式的比较直接调用 `strncasecmp()`。在 x86-64 上，私有结构有四个 8 字节指针和 4 字节信息类，增加的 4 字节字段占用原有尾部填充，总长仍为 40 字节。

[check-layout.sh](scripts/check-layout.sh) 核对两版模块中 SMB 3.1.1 的 CREATE 上限均为 572 字节。按 `smb2_allocate_rsp_buf()` 和 `smb2_rsp_bound()`，64 KiB 输出上限的独立目录查询申请 `4 + 72 + 65,536 = 65,612` 字节。对应的 CREATE、QUERY_DIRECTORY、CLOSE 复合请求按 `smb2_compound_rsp_size()` 计算一次 4 字节前缀，三项按 8 字节对齐，共 `4 + 568 + 65,608 + 448 = 66,628` 字节。两项均为代码推导的主响应区申请大小。计时只使用独立请求。

## 清理及复算

客户端清除口令变量。服务端停止测试服务、卸载测试 ksmbd、确认临时挂载已经清理后运行 `python3 -B fixture.py remove && rmdir /tmp/s_test`。两机执行 `dmesg -n "$old"` 恢复打印级别。检查告警及测试服务状态。保留共享目录中的结果，在本地内核根目录执行下列命令。

```bash
python3 -B "$d/scripts/collect.py" "$stage" "$r"
python3 -B "$d/scripts/stats.py"
python3 -B "$d/scripts/summary.py" "$r"
python3 -B "$d/scripts/sensitivity.py" "$r"
python3 -B "$d/scripts/message.py" "$r" >"$r/commit.txt"
```

确认日志和统计结果后清理本次新建的 stage，按启动前状态恢复虚拟机并分离 tmux。只需复算现有结果时运行 `python3 -B "$d/scripts/summary.py"` 即可。
