# ksmbd 独立 FILE_ALL_INFORMATION 响应的耗时对比

**Subject** `ksmbd: use a small buffer for standalone FILE_ALL_INFORMATION` · [补丁索引](../README.md)

## 8844a9879bac 五轮复测

**本次没有观察到稳定的端到端提速。** 在同次开机只更换 `ksmbd.ko` 的 5 对测试里，每轮查询 20 万次。按每对耗时降幅的中位数，POSIX 和非 POSIX 短名分别慢 0.45% 和 0.23%，长名分别快 2.31% 和 3.35%。分别启动两版内核时，四组中位耗时均增加，增幅 21.41%～36.35%。

[完整报告和复测步骤](8844a9879bac/README.md) · [每对两版原值和差值](8844a9879bac/results/pairs.tsv) · [分别启动的逐轮数据](8844a9879bac/results/samples.tsv)

## cbe784a67741 历史测试

**`cbe784a67741` 确实缩小了响应缓冲区。在同次开机、只更换 ksmbd 模块的四对测试中，POSIX 短名和长名每 20 万次查询分别节省 1.150 秒和 1.412 秒，两组均为 4 对全快。** 非 POSIX 短名 3 对变快，长名只有 2 对变快。两版分别重启时四组都更慢，所以现有数据不能支持在不同启动环境下都能获得固定比例的提速。

2026 年 12 月 16 日实测。共 56 轮正式计时、16 轮全量预热，单轮 **14.581～19.460 秒**。共执行 14,400,000 次计时查询，每轮固定 200,000 次，保留全部样本。

[完整复测步骤](methods.md) · [客户端](client.sh) · [服务端](server.sh) · [交替测试](paired.sh) · [服务端跟踪](trace-server.sh) · [逐对耗时](results/pairs.tsv) · [分配记录](results/allocations.tsv)

## 同次开机只换服务端模块

这组更接近单一变量对照。两台虚拟机和原文件保持不变，按相同流程重载模块并重启服务，核对实际加载的 Build ID。预热后，四对测试的先测版本依次为目标、父版、父版、目标。只在同一挂载、同一文件名长度内比较。

| SMB 3.1.1 挂载 | ASCII 文件名 | 每对节省时间的中位数 | 每对降幅的中位数 | 平均节省时间 | 目标版更快 |
| --- | ---: | ---: | ---: | ---: | ---: |
| POSIX（`posix`） | 64 B | 1.150 s | 7.25% | 1.139 s | 4/4 |
| POSIX（`posix`） | 200 B | 1.412 s | 8.51% | 1.614 s | 4/4 |
| 非 POSIX（`nounix`） | 64 B | 0.674 s | 4.04% | 0.629 s | 3/4 |
| 非 POSIX（`nounix`） | 200 B | 0.218 s | 1.28% | −0.199 s | 2/4 |

先在每对内计算**父版耗时 − 目标版耗时**，再除以该对父版耗时得到降幅。两列分别取四对的中位数。负值表示目标版更慢。以下列出每一对节省的秒数，全部用未舍入数据计算。

| 挂载 | 文件名 | 第 1 对 | 第 2 对 | 第 3 对 | 第 4 对 |
| --- | ---: | ---: | ---: | ---: | ---: |
| POSIX | 64 B | +1.871 | +0.941 | +1.359 | +0.387 |
| POSIX | 200 B | +2.699 | +1.849 | +0.935 | +0.976 |
| 非 POSIX | 64 B | −0.224 | +1.286 | +1.393 | +0.062 |
| 非 POSIX | 200 B | +2.632 | −3.865 | +0.677 | −0.242 |

非 POSIX 长名第 2 对中，父版用了 15.595 秒，目标版用了 19.460 秒。两轮的返回值、命令数和模块均通过核验。该组耗时变化方向不一致，不能认定有稳定提速。

[含预热的逐轮数据](results/paired-samples.tsv) · [每对两版原值、差值与降幅](results/pairs.tsv) · [中位数和均值汇总](results/paired-summary.tsv) · [配对核验](results/paired-verification.log)

## 两版分别编译并重启

先测目标版，再测父版。每版每组预热 1 轮、正式计时 3 轮。下表用父版中位数为基线，两版分别取中位数后再相减。四组均为耗时增加，表头按增加量列出，原始汇总中的节省值为负。

| 挂载 | 文件名 | 父版中位数 | 目标版中位数 | 目标版多用 | 耗时增加 |
| --- | ---: | ---: | ---: | ---: | ---: |
| POSIX | 64 B | 15.156 s | 15.524 s | 0.368 s | 2.43% |
| POSIX | 200 B | 16.022 s | 17.758 s | 1.736 s | 10.84% |
| 非 POSIX | 64 B | 16.525 s | 17.560 s | 1.035 s | 6.26% |
| 非 POSIX | 200 B | 15.240 s | 15.997 s | 0.757 s | 4.97% |

两次启动先后顺序固定，虚拟机调度和网络等待都计入耗时。[目标版客户端](results/target-client-kernel.log)在开机后 2.254 秒、[父版客户端](results/parent-client-clock.log)在 96.464 秒、[父版服务端](results/parent-server-clock.log)在 237.093 秒各记录一次 `Watchdog remote CPU … read timed out`。两版分别在开机约 90、94 秒后开始预热。父版客户端的提示出现在预热期间，服务端的提示在测试期间。两端仍使用 `kvm-clock`，[交替测试客户端](results/paired-client-clock.log)和[服务端](results/paired-server-clock.log)未新增同类提示。无法据此量化调度对耗时的影响。两组实验单独报告。

[目标版原始日志](results/target-bench.log) · [父版原始日志](results/parent-bench.log) · [逐轮时间与计数](results/samples.tsv) · [hyperfine 数据](results/hyperfine.json) · [汇总](results/summary.tsv) · [核验](results/verification.log)

## 为什么用 lseek

补丁只改变独立的 `FILE_ALL_INFORMATION`。Linux CIFS 在 POSIX 挂载上执行 `statx` 强制刷新时可能请求 `SMB_FIND_FILE_POSIX_INFO`，而 `CIFS_QUERY_INFO` ioctl 会生成复合请求。两者都不能保证在两种挂载上测到同一条优化路径。

[query.c](query.c) 在同一个打开的只读文件描述符上重复 `lseek(9, 0, SEEK_END)`。`cifs_llseek()` 将 inode 的重验证时间置零，`cifs_revalidate_file_attr()` 通过 `cifs_get_file_info()`、`smb2_query_file_info()` 调用 `SMB2_query_info()`。后者明确请求 `FILE_ALL_INFORMATION`。每次调用都检查末尾偏移为 5，覆盖文件大小的正确性。这里没有逐字段校验整个 SMB 响应。

两台 x86-64 Fedora QEMU 虚拟机均运行 `7.4.0-rc6+`，时钟源为 `kvm-clock`。先测 `cbe784a67741bed31ae10ec6ba55d22c68626733`，再测第一父提交 `d5bcdaabbba771ef35453c296ad34c22c29fd6d1`。

- [目标版构建](results/target-build.log)与[父版构建](results/parent-build.log)只差 `fs/smb/server/smb2pdu.c`。两版 KASAN 均关闭。`.config`、`bzImage`、内核 notes 和 `cifs.ko` 摘要一致。服务端 `ksmbd.ko` 不同，实际加载的 Build ID 与各自构建相符。
- qemu99（192.168.53.108）挂载 qemu98（192.168.53.107）的 ksmbd 共享 `//192.168.53.107/test`。SMB 3.1.1 使用 `username=root,vers=3.1.1,actimeo=3600,nohandlecache,closetimeo=0` 加 `nounix` 或 `posix`，只在相同挂载与长度下比较。客户端和服务端分别在宿主机 CPU 16–19 和 20–23 上运行，计时程序固定到客户端 vCPU 1。
- [目标版文件](results/target-verify.log)和[父版文件](results/parent-verify.log)来自同一个 ext4 卷，文件名、inode、时间、大小和内容一致。64 和 200 字节的文件分别是 inode 16385、16388。共享配置未修改。每轮 hyperfine 测单进程串行查询的完整耗时，含客户端、网络、服务端和返回值校验。挂载、文件打开和关闭、读取计数及跟踪都在计时外。


## 响应分配核验

计时外跟踪每版、每种挂载、每个长度各 10 次，共 160 条请求。每次都观察到 `smb2_allocate_rsp_buf → smb2_query_info → get_file_all_info`，没有打开和关闭操作，也没有进入 `find_file_posix_info`。两种挂载得到相同的分配结果。表中单位为字节，分别给出 `kmem:kmalloc` 的申请量 `bytes_req` 和实际分配量 `bytes_alloc`。

| 共享根下的 ASCII 文件名 | 父版主响应申请 / 分配 | 目标版主响应申请 / 分配 | 目标版额外 UTF-16 申请 / 分配 | 处理方式 |
| ---: | ---: | ---: | ---: | --- |
| 64 B | 8368 / 16384 | 448 / 512 | 无 | 直接转换 |
| 134 B | 8368 / 16384 | 448 / 512 | 无 | 含终止符恰好放下 |
| 135 B | 8368 / 16384 | 448 / 512 | 274 / 512 | 去掉终止符后拷回 |
| 200 B | 8368 / 16384 | 448 / 512 | 404 / 512 | 文件名通过额外的 iov 返回 |

主响应每次少申请 7920 B，降幅为 **94.65%**。目标版的 448 B 减去 4 B 前缀、72 B 响应头和 100 B 固定字段，还剩 272 B。共享根下的文件名转换为 UTF-16 时，还需容纳前导反斜线和终止符，正好可放下 134 个 ASCII 文件名字符。200 字节长名将新增临时申请算在内，两项合计从 8368 B 减到 852 B，减少 89.82%。两版共有的原始路径等分配没有计入。这里的百分比仅表示上述内存申请量的变化，不能用作耗时降幅或网络流量降幅。

[目标版 nounix](results/target-nounix-trace.log) · [目标版 posix](results/target-posix-trace.log) · [父版 nounix](results/parent-nounix-trace.log) · [父版 posix](results/parent-posix-trace.log)

## 计数、复算和清理

- 每轮客户端 `QueryInfos` 增加 200,000，`Creates`、`Closes`、三类失败和重连增量全为 0。分别启动时每版服务端的完整计时窗口有 3,200,016 条 `QUERY_INFO`，其中 3,200,000 条来自预热和正式计时。同次开机交替时，每次加载后有 800,016 条，其中计时占 800,000 条。
- 在每个含挂载和卸载的完整窗口，服务端 `warning` 增量为 0，`error` 增量为 4，均计入 `other`。[目标版对照](results/target-control.log)与[父版对照](results/parent-control.log)分别只执行 4 条有效负载查询。扣除指定查询后，额外 16 条 `QUERY_INFO` 和上述状态增量都与对照一致。四个独立跟踪窗口的 `error` 增量均为 0。
- 目标版启动时家目录自动 NFS 挂载早于网络就绪，手动补挂后正常。交替预热的第一组中，服务端第一次读取客户端日志时文件尚不可见，重读完成了核验，后续在计时外加入等待。所有原始轮次均保留。

在本目录用 Python 3.10 或更新版本从原始日志复算。

```bash
set -o pipefail
(cd results && python3 -B ../summarize.py | tee verification.log &&
    python3 -B ../paired.py | tee paired-verification.log)
```

测试完成后已卸载 CIFS、[删除四个文件和清单](results/cleanup.log)、停止 ksmbd、卸载测试卷并关闭虚拟机。QEMU 每次退出均报告 `/etc/qemu-ifdown` 返回 256，测试期间无 CIFS 重连。临时模块副本已删除。内核源码已恢复到 `for-ai` 的 `cbe784a67741`，构建目录保留父版 `d5bcdaabbba7` 的产物。
