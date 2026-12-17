# CIFS 短 SET_INFO、QUERY_INFO 请求的历史记录

以下数据来自原三版对比，拆分脚本时没有重新计时。原始日志和分项结果已分别归档到 [SET_INFO](../../tmp-optimization/set-info/README.md#历史结果) 和 [QUERY_INFO](../../tmp-optimization/query-info/README.md#历史结果) 的 `results/history/`。原合并表和复核记录保存在 [公共历史目录](results/history/cifs-info/)。

**SET_INFO 总耗时在 POSIX 下减少 3.30%，非 POSIX 下减少 4.38%。QUERY_INFO 没测出提速，两种挂载分别多用 2.39% 和 0.58%。** 这是本机 6 对交替实测的结果。所有组合都有快有慢，不能据此认定固定比例的提速或回退。两项补丁都稳定地把每条短请求的一次大池取用换成一次小池取用。

## 同一次开机只换客户端模块

2026 年 12 月 17 日实测。两台虚拟机、ksmbd、共享、测试文件保持不变。每个补丁都与父提交比较。每组先完整预热一对，再测 6 对，目标提交和父提交各先测 3 次。一次加载后依次挂载 `nounix` 和 `posix`，每种挂载各执行一轮，下一次加载前卸载。即使版本相同也重载模块。所有正式轮均保留。

| 操作 | 挂载 | 父提交 6 轮合计 | 目标提交 6 轮合计 | 平均每轮节省 | 总耗时降幅 | 配对节省中位数 | 配对降幅中位数 | 目标更快 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| SET_INFO | POSIX | 104.974 | 101.513 | +0.577 | +3.30% | +1.520 | +8.02% | 4/6 |
| SET_INFO | 非 POSIX | 103.702 | 99.161 | +0.757 | +4.38% | +1.434 | +7.93% | 4/6 |
| QUERY_INFO | POSIX | 95.866 | 98.157 | −0.382 | −2.39% | −0.355 | −2.16% | 2/6 |
| QUERY_INFO | 非 POSIX | 93.601 | 94.140 | −0.090 | −0.58% | +0.047 | +0.32% | 3/6 |

耗时单位为秒，正值省时，负值多用时。每对节省时间为父提交耗时减去目标提交耗时，除以该对父提交耗时得到配对降幅。对这两项分别取中位数。总耗时降幅按两版的 6 轮合计耗时用同一公式计算。表格从未舍入数据计算。48 轮正式计时为 13.967～19.471 秒，8 轮预热为 15.494～17.297 秒。

[汇总](results/history/cifs-info/summary.tsv) · [每对原值和差值](results/history/cifs-info/pairs.tsv) · [全部计时、预热与计数](results/history/cifs-info/samples.tsv) · [SET_INFO 顺序](../../tmp-optimization/set-info/results/history/order-set.log) · [QUERY_INFO 顺序](../../tmp-optimization/query-info/results/history/order-query.log) · [复核结果](results/history/cifs-info/verification.log)

逐对耗时和顺序分析见 [SET_INFO 历史结果](../../tmp-optimization/set-info/README.md#历史结果) 和 [QUERY_INFO 历史结果](../../tmp-optimization/query-info/README.md#历史结果)。

## 计时路径

| Subject | 每轮 180,000 次操作 | 计时内唯一的 SMB 命令 |
| --- | --- | --- |
| `cifs: use small request buffers for short SMB2 SET_INFO` | 对同一文件描述符反复执行 `ftruncate`，文件在 6 和 5 字节之间交替 | SET_INFO |
| `cifs: use small request buffers for short SMB2 QUERY_INFO` | 对同一文件描述符反复执行 `statx`，强制同步并逐次检查大小为 5 | QUERY_INFO |

两项都在单进程内串行执行。打开文件、挂载、关闭文件和采集计数均在计时外。沿用 `stat --cached=never` 强制刷新属性的思路，用 `AT_EMPTY_PATH | AT_STATX_FORCE_SYNC` 复用已打开的句柄。这样能把路径遍历、反复启动进程和目录同步等工作排除在计时之外。结果只覆盖这两种短请求，不代表 `statfs`、`rsync`、加密或并发负载的性能。

## 分开启动的参考数据

先测 SET_INFO 补丁，再测 QUERY_INFO 补丁，最后测父提交。每次都先构建内核，再重新启动客户端和服务端。每种挂载、每个操作各预热一轮、正式计时一轮。版本与开机顺序重合，开机至测试的间隔也不同。这组结果用于核对路径和量级，未并入交替测试。单位为秒。

| 操作 | 挂载 | 父提交预热 | 目标提交预热 | 父提交正式 | 目标提交正式 | 节省 | 降幅 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| SET_INFO | POSIX | 16.280 | 13.487 | 16.852 | 13.927 | +2.926 | +17.36% |
| SET_INFO | 非 POSIX | 16.039 | 18.973 | 14.999 | 18.440 | −3.441 | −22.94% |
| QUERY_INFO | POSIX | 16.529 | 14.424 | 17.061 | 13.496 | +3.565 | +20.90% |
| QUERY_INFO | 非 POSIX | 16.972 | 17.824 | 14.330 | 13.268 | +1.062 | +7.41% |

[SET_INFO 目标](../../tmp-optimization/set-info/results/history/set-set-boot.log) · [SET_INFO 父提交](../../tmp-optimization/set-info/results/history/query-set-boot.log) · [QUERY_INFO 目标](../../tmp-optimization/query-info/results/history/query-query-boot.log) · [QUERY_INFO 父提交](../../tmp-optimization/query-info/results/history/base-query-boot.log)

## 单一变量和计数核验

- 两台 Fedora QEMU 的内核均为 `7.4.0-rc6+`，时钟源为 `kvm-clock`。qemu99 绑定宿主机 CPU 16～19，qemu98 绑定 CPU 20～23，计时程序绑在客户端 vCPU 1。没有独占宿主机，网络和调度等待都计入墙钟时间。
- [SET_INFO](../../tmp-optimization/set-info/results/history/set-build.log)、[QUERY_INFO](../../tmp-optimization/query-info/results/history/query-build.log)、[父提交](../../tmp-optimization/query-info/results/history/base-build.log) 三次构建均启用 `CONFIG_CIFS_STATS2`，关闭 KASAN。`.config`、bzImage、内核 notes、`ksmbd.ko` 的 SHA-256 相同。`cifs.ko` 不同，每次都核对加载的 Build ID。交替测试还核对两端启动 ID 未变。
- qemu99（192.168.53.108）将 qemu98 的 `//192.168.53.107/test` 挂到 `/mnt`，ksmbd 配置未改。固定 `username=root,vers=3.1.1,actimeo=3600,nohandlecache,closetimeo=0,nostrictsync`，分别加 `nounix` 和 `posix`。按实际挂载选项分组，两个模式之间不计算降幅。复用同一 ext4 卷的同一个文件，inode 为 16385。

72 轮含预热共 12,960,000 次操作。每轮客户端 `SMBs` 和目标命令均增加 180,000，其他命令、失败、重连增量均为 0。每轮结束在计时外强制查大小，服务端按阶段核验内容为 `hello`。两项操作、两种挂载的 `/proc/fs/cifs/Stats` 缓冲池计数结果完全一致。

| 每轮取用次数 | 父提交 | 目标提交 | 变化 |
| --- | ---: | ---: | ---: |
| Total Large | 180,000 | 0 | −180,000 |
| Small | 180,000 | 360,000 | +180,000 |

计数包括请求和响应。按版本相减，每条短请求少取用一次默认容量 16,588 B 的大缓冲，多取用一次 448 B 的小缓冲。池取用总次数没有减少。`fs/smb/client/misc.c` 中的 `cifs_buf_get()` 只清零 SMB2 头长度加 3 字节。池对象容量差不能直接换算成实际写入量、峰值内存或耗时降幅。

[SET_INFO 前](../../tmp-optimization/set-info/results/history/base-set-prepair.log)和[后](../../tmp-optimization/set-info/results/history/base-set-postpair.log)的 ksmbd 计数相差 5,040,000 条 SET_INFO。[QUERY_INFO 前](../../tmp-optimization/query-info/results/history/base-query-prepair.log)和[后](../../tmp-optimization/query-info/results/history/base-query-postpair.log)相差 5,040,252 条 QUERY_INFO，其中 5,040,000 条在计时内，其余 252 条与挂载、打开和轮外检查有关。两组各挂载 28 次，`warning` 增量均为 0，`error` 与 `other` 各增 56。仅挂载、检查选项再卸载的[非 POSIX 对照](../../tmp-optimization/query-info/results/history/base-mount-nounix.log)和[POSIX 对照](../../tmp-optimization/query-info/results/history/base-mount-posix.log)每次也各增 2。与短用例扣除指定操作后比较，没有额外失败。

首次启动在计时前另做了 10 次非 POSIX 的截断检查，见[创建后](../../tmp-optimization/set-info/results/history/set-before.log)与[检查后](../../tmp-optimization/set-info/results/history/set-start.log)的差值。该版开测前的短用例日志在保存服务端快照时发生同名覆盖，计时后按相同参数[重跑短用例](../../tmp-optimization/set-info/results/history/set-set-control.log)。该版核验[短用例与计时合计](../../tmp-optimization/set-info/results/history/set-set-postboot.log)，再与[重跑后的快照](../../tmp-optimization/set-info/results/history/set-set-postcontrol.log)比对。计时原始日志完整。其他版本均独立保存了两次快照。

## 环境记录和恢复

- 前两次开机两端各在启动约 1.25 秒时记录一次 `Watchdog remote CPU 1 read timed out`。第三次开机[服务端](../../tmp-optimization/query-info/results/history/base-server-clock.log)在 95.19 秒、[客户端](../../tmp-optimization/query-info/results/history/base-client-clock.log)在 120.08 秒各记录一次，客户端提示发生在 SET_INFO 交替预热期间。两端始终使用 `kvm-clock`。所有样本均保留。
- 已卸载 CIFS，[删除测试文件和清单](../../tmp-optimization/query-info/results/history/cleanup.log)，停止 ksmbd，卸载测试卷，关闭两台虚拟机。QEMU 退出时 `/etc/qemu-ifdown` 返回 256，未见计时期间重连。未改服务配置。三份临时模块副本已删除。内核源码已恢复到 `for-ai` 分支的 SET_INFO 目标提交，构建产物仍对应最后测试的父提交。
- 在各用例目录执行 `python3 -B summarize.py --history` 可分别复算对应的日志。每个原始日志中的 JSON 行均为单轮 hyperfine 结果。
