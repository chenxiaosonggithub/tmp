# ksmbd 缩小复合请求中定长 QUERY_INFO 响应缓冲区的耗时对比

**Subject** `smb/server: bound compound replies for fixed-size QUERY_INFO classes` · [补丁索引](../README.md)

在本次两台 Fedora QEMU 虚拟机上，`c8bb12197583` 使 120,000 次定长复合查询的**中位耗时降低 53.44%～61.20%，每轮节省 18.352～22.274 秒**。四组中，目标版最慢的一轮都快于对应父版最快的一轮。

[完整复测步骤](methods.md) · [客户端](client.sh) · [服务端](server.sh) · [逐轮数据](results/samples.tsv) · [hyperfine 数据](results/hyperfine.json) · [汇总表](results/summary.tsv) · [核验记录](results/verification.log)

## 每轮节省多少时间

2026 年 12 月 16 日实测目标提交 `c8bb12197583bca106dc9120d35d876f8316cc47` 和第一父提交 `e27284baeb3064d9aecb31abf2a20a4dfef5d469`。每组取 5 轮正式计时的中位数。40 轮正式计时为 12.026～36.967 秒，8 轮预热最短 12.076 秒。全部超过 10 秒。

| SMB 3.1.1 挂载 | 查询内容 | 父版中位数 | 目标版中位数 | 每轮节省 | 耗时降幅 |
| --- | --- | ---: | ---: | ---: | ---: |
| 非 POSIX（`nounix`） | 文件系统容量 | 34.033 s | 14.224 s | 19.809 s | 58.20% |
| 非 POSIX（`nounix`） | 文件基本属性 | 36.398 s | 14.124 s | 22.274 s | 61.20% |
| POSIX（`posix`） | 文件系统容量 | 35.964 s | 15.811 s | 20.153 s | 56.04% |
| POSIX（`posix`） | 文件基本属性 | 34.341 s | 15.989 s | 18.352 s | 53.44% |

仅在同一行内比较。每轮节省时间等于父版耗时减去目标版耗时，降幅为节省时间除以父版耗时。差值及降幅用未舍入的数据计算。按均值计算，四组降幅依次为 59.78%、61.59%、56.37%、53.77%。

## 如何命中这两个分支

补丁在 `fs/smb/server/smb2pdu.c` 的 `smb2_query_info_rsp_bound()` 里为两类定长响应给出上界。这里各选一项，对应补丁说明中的 `smbinfo filefsfullsizeinfo` 和 `smbinfo filebasicinfo`。客户端没有安装 `smbinfo`，计时使用 [query.c](query.c) 直接循环调用 `CIFS_QUERY_INFO`，避免每次查询都启动一个进程。

| 用例 | SMB 信息类 | 返回长度 | 结果校验 |
| --- | --- | ---: | --- |
| `fullsize` | `FS_FULL_SIZE_INFORMATION` | 32 B | 总分配单元数、调用者可用和实际可用单元数、每单元扇区数、扇区大小 |
| `basic` | `FILE_BASIC_INFORMATION` | 40 B | 创建、访问、修改、变更时间，文件属性和填充字段 |

Linux CIFS 的 `smb2_ioctl_query_info()` 每次发送一个 `CREATE / QUERY_INFO / CLOSE` 复合请求。即使用户态复用同一个文件描述符，每次仍会在服务端完成这三步。两种挂载均走相同路径。若用 `stat -f`，这个内核的 `smb311_queryfs()` 在 POSIX 挂载下会分别调用打开、查询和关闭，无法同样覆盖复合响应分配。

## 如何控制变量

- 先测目标版，再测第一父提交。两版仅 `fs/smb/server/smb2pdu.c` 有源码差异。两台 Fedora QEMU 虚拟机每版均重新启动，内核版本均为 `7.4.0-rc6+`，时钟源为 `kvm-clock`。核对 [目标版构建](results/target-build.log) 与 [父版构建](results/parent-build.log)，两次 KASAN 都关闭，`.config`、`bzImage`、`cifs.ko` 和内核 notes 摘要相同。`ksmbd.ko` 不同，加载的模块 Build ID 分别匹配各自的构建产物。
- qemu99（192.168.53.108）挂载 qemu98（192.168.53.107）的 ksmbd 共享 `//192.168.53.107/test`。两版都先测 `nounix`，后测 `posix`。其他挂载选项均为 `username=root,vers=3.1.1,actimeo=3600,nohandlecache,closetimeo=0`。同一挂载方式下的实际选项、计时工具和测试程序摘要一致。
- [目标版服务端](results/target-verify.log)和[父版服务端](results/parent-verify.log)使用同一个 ext4 测试卷和空文件（inode 16385），ksmbd 配置未修改。文件系统共 1,268,648 个分配单元，调用者可用 1,198,690 个，实际可用 1,268,322 个，每个 4,096 字节。两版的查询结果逐字节相同，与服务端容量及文件时间相符。
- [目标版计时](results/target-bench.log)和[父版计时](results/parent-bench.log)都在每组第 0 轮完整预热后取第 1～5 轮。每轮 hyperfine 测量单个客户端进程，包含 120,000 次同步往返和返回内容校验。挂载、编译、打开文件描述符、读取计数和跟踪在计时外。每版只进行一次正式启动，固定顺序及宿主机调度可能影响绝对耗时。这组数据只适用于上述两种复合查询。

## 分配量与请求数核验

在计时结束后单独跟踪。每版每种挂载各抽查 10 次容量和 10 次文件属性查询。逐一核对 80 次请求，每次都在该请求的工作线程上观察到 `smb2_allocate_rsp_buf → kmem:kmalloc → smb2_open → smb2_query_info → smb2_close`。文件属性查询还进入了 `get_file_basic_info`。

| 挂载 | 父版每次申请 | 目标版每次申请 | 申请量降幅 |
| --- | ---: | ---: | ---: |
| 非 POSIX | [4,194,756 B](results/parent-nounix-trace.log) | [1,468 B](results/target-nounix-trace.log) | 99.965% |
| POSIX | [4,194,756 B](results/parent-posix-trace.log) | [1,468 B](results/target-posix-trace.log) | 99.965% |

表中是 `kmem:kmalloc` 的 `bytes_req`，表示主响应缓冲区的单次申请字节数。父版按 4 MiB 的事务上限回退，目标版为这两个定长信息类使用小缓冲区上界。实际返回的查询数据仍为 32 和 40 字节。申请量降幅和端到端耗时降幅是两个不同指标。

两版共计 48 轮，每轮 `CREATE`、`QUERY_INFO`、`CLOSE` 各增加 120,000 次，三类命令失败和重连增量都为 0。每版服务端计数窗口含挂载、打开文件、预热、正式计时、关闭文件和卸载。三类命令各增加 2,880,014 次，其中预热和正式轮合计各占 2,880,000 次。服务端 `warning` 增量 0，`error` 增量 4，均归入 `other`。从[目标版对照](results/target-control.log)、[父版对照](results/parent-control.log)和两版批量测试中分别扣除指定查询后，剩余命令及状态增量完全一致。四个独立跟踪窗口内 `error` 增量均为 0。

## 复算与环境恢复

在本目录执行以下命令，从原始日志重新校验并生成两张 TSV 表和 hyperfine 数据。

```bash
(cd results && python3 ../summarize.py)
```

已卸载 CIFS、[删除测试文件](results/cleanup.log)、停止 ksmbd、卸载 ext4 测试卷并关闭两台虚拟机。源码已恢复到 `for-ai` 的 `c8bb12197583`，构建目录保留父版产物。QEMU 关机时报告 `qemu-ifdown` 返回 256。正式测试前两版均确认网络和挂载正常，未观察到计时期间重连。
