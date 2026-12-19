# ksmbd 读取 SMB3 ACL 的耗时对比

## 本轮复测 · `27a79de2f1e0` 对比第一父提交 `0e1ba61859c1`

先测目标，再测父提交。每种模式预热后各测 5 轮，最短一轮 13.687 秒。表中为每轮耗时中位数，节省和降幅按未舍入值计算。

| 负载 | 模式 | 每轮次数 | 父版 (s) | 目标 (s) | 节省 (s) | 降幅 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 读取 96 B ACL | nounix | 92,000 | 50.047 | 17.194 | 32.853 | 65.64% |
| 读取 96 B ACL | posix | 92,000 | 47.718 | 15.116 | 32.602 | 68.32% |
| 读取 660 B ACL | nounix | 92,000 | 49.645 | 17.043 | 32.601 | 65.67% |
| 读取 660 B ACL | posix | 92,000 | 50.988 | 16.047 | 34.941 | 68.53% |

计时结束后，用 96 B ACL 单独跟踪安全查询的主响应缓冲区申请量。两种模式下的字节数和降幅都与提交说明一致。

| 请求 | 父版 (B) | 目标 (B) | 降幅 |
| --- | ---: | ---: | ---: |
| QUERY_INFO (security) | 4,194,752 | 448 | 99.99% |

[总报告](../retest/report.md#p02) · [复测步骤](../retest/README.md) · [计时原始记录](../retest/results/02-timing.zip) · [调试原始记录](../retest/results/02-memory.zip) · [上次 10 轮记录](../retest/history/ten-rounds/README.md)

---

以下为历史记录及原有复测步骤。

**Subject** `smb/server: use a small reply buffer for standalone security queries` · [补丁索引](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/README.md)

Fedora QEMU · SMB 3.1.1 · 目标提交对比父提交

在本次 65,536 次读取的批量测试中，优化后 small 的中位耗时降低 **57.67%（nounix）和 58.49%（posix）**，large 降低 **52.52%（nounix）和 53.95%（posix）**。40 次正式计时全部成功，范围为 10.997 至 37.713 秒。同一组内，优化后最慢的一次仍快于父提交最快的一次。

## 中位数

| 挂载选项 | 文件与描述符长度 | 父提交（秒） | 优化提交（秒） | 差值（秒） | 耗时变化 |
|---|---|---:|---:|---:|---:|
| nounix | small（96 B） | 37.015 | 15.670 | -21.345 | -57.67% |
| nounix | large（660 B） | 35.525 | 16.866 | -18.659 | -52.52% |
| posix | small（96 B） | 33.130 | 13.752 | -19.378 | -58.49% |
| posix | large（660 B） | 34.566 | 15.916 | -18.650 | -53.95% |

## 平均值

| 挂载选项 | 文件与描述符长度 | 父提交（秒） | 优化提交（秒） | 差值（秒） | 耗时变化 |
|---|---|---:|---:|---:|---:|
| nounix | small（96 B） | 36.206 | 15.120 | -21.086 | -58.24% |
| nounix | large（660 B） | 35.319 | 16.673 | -18.646 | -52.79% |
| posix | small（96 B） | 33.705 | 13.205 | -20.500 | -60.82% |
| posix | large（660 B） | 34.863 | 14.783 | -20.080 | -57.60% |

每行均以相同挂载方式、相同文件的父提交为基线。差值为优化提交减去父提交，耗时变化为差值除以父提交耗时。先用未舍入的数据计算，再按表中精度显示。两种挂载方式分时段测试，且每组仅 5 次，虚拟机调度和主机负载会影响绝对耗时。结果适合判断这次优化在两种模式下是否有效，无法单凭这次对比确定哪种挂载方式更快。

## 每轮耗时（秒）

| 挂载选项 | 文件 | 版本 | 第 1 轮 | 第 2 轮 | 第 3 轮 | 第 4 轮 | 第 5 轮 |
|---|---|---|---:|---:|---:|---:|---:|
| nounix | small | parent | 32.546 | 37.015 | 37.378 | 36.377 | 37.713 |
| nounix | small | target | 15.012 | 15.670 | 15.975 | 16.291 | 12.650 |
| nounix | large | parent | 34.733 | 34.224 | 35.525 | 36.022 | 36.092 |
| nounix | large | target | 17.073 | 16.239 | 16.877 | 16.866 | 16.310 |
| posix | small | parent | 34.876 | 33.130 | 36.808 | 31.700 | 32.010 |
| posix | small | target | 10.997 | 14.190 | 15.385 | 13.752 | 11.699 |
| posix | large | parent | 36.336 | 35.071 | 34.566 | 34.123 | 34.220 |
| posix | large | target | 15.917 | 15.916 | 16.285 | 14.232 | 11.564 |

## 工作量与构建核验

- 两种挂载方式和两个版本的 ACL 字节数与 SHA-256 一致。试跑时每个文件参数触发两次查询。每组预热 1 次、正式计时 5 次，对应 786,432 次 ACL 查询。包括额外查询在内，四次启动中 small 的 QueryInfos 增量均为 786,444，Creates 和 Closes 各 12 次。large 的 QueryInfos 增量均为 786,445，Creates 和 Closes 各 13 次。这三类请求均无失败，客户端无重连。服务端全局 error 计数在每次试跑后均为 2，正式计时期间没有增加。
- 四次编译使用相同配置、相同内核镜像和相同 CIFS 模块。ksmbd 按模块构建，已逐次核对加载的模块 Build ID，按目标提交、父提交的顺序分别为 `7678589f79c3a7f97760f5e3954d335fef61e324` 和 `0571aa7a733e4650dd24a99e58535a6eca04dce2`。
- 部分虚拟机启动时出现 clocksource watchdog 远端 CPU 读取超时提示，计时前后时钟源均为 kvm-clock。关机时 QEMU 报告 qemu-ifdown 返回 256，新启动后均确认网络和挂载正常。客户端挂载 POSIX 时提示该扩展为实验性功能。

## 测试环境和方法

- 在同一工作树上分别构建优化提交和父提交。两种模式均先测优化提交再测父提交，每次都重新启动两台 Fedora QEMU 虚拟机。
- smb client 的地址为 `192.168.53.108`，smb server 在 `192.168.53.107` 上运行 ksmbd。两端使用 4 个 vCPU、`kvm-clock` 和内核 `7.4.0-rc6+`。服务端沿用同一份配置，`test` 共享指向 ext4 上的 `/tmp/s_test`。客户端使用 `vers=3.1.1,nohandlecache,username=root`，另加 `nounix` 或 `posix`，实际挂载的缓存模式均为 `cache=strict`。
- `findmnt` 输出的独立字段 `posix` 对应当前共享的 `tcon->posix_extensions`。核对时按完整选项匹配，排除 `mapposix` 和 `posixpaths`。两次 POSIX 挂载还记录了 `Dialect 0x311 posix`。
- 两个空文件均采用基本权限 0644。`large` 额外添加 17 个用户 ACL，UID 30001 至 30017，权限均为 `---`。分别对返回的安全描述符校验长度和 SHA-256。
- 试跑每个文件 4,000 次，仅用于确认工作量。正式测试先测 small 再测 large，用文件描述符 8 和 9 保持两个文件打开。hyperfine 1.19.0 以 `--shell=none --warmup 1 --runs 5` 测量，每轮显式执行一次 Bash，展开 65,536 个相同的文件名，用 `exec` 启动一个 `getfattr --only-values -n system.smb3_acl`。输出交给 hyperfine 丢弃，计时包含 Bash 展开。试跑和预热均未计入样本。
- `nounix` 数据直接使用上一轮保存的原始 JSON、日志和计数器。两轮的服务端脚本、文件准备、预热、参数展开和计时代码一致。共用版 `client.sh` 将固定的 `nounix` 校验改为按传入的挂载模式检查，另保存 `mode.txt`。

## 如何复现

`bench.sh` 是整理后的统一入口，和 `server.sh`、`pilot.sh`、`client.sh`、`compare.sh` 放在同一目录。以下命令均从这个目录执行。服务端依赖 acl，客户端依赖 cifs-utils、attr、hyperfine 和 jq。使用专用测试共享，客户端的 `/mnt` 必须空闲。输出根目录应是可跨重启保留的本地或共享路径，不能位于本次 CIFS 挂载内。

每个待测版本启动后，在 smb server 确认 `test` 共享指向 `/tmp/s_test`，启动 ksmbd 后准备文件。

```bash
# smb server
bash bench.sh server
```

在 smb client 上，按提示输入结果目录的绝对路径，四轮使用同一目录。根据本轮的挂载方式及实际启动的版本选择参数。在执行挂载时按提示输入密码，脚本会做试跑、正式计时、导出数据和卸载。

```bash
# smb client
read -r -p 'results=' results
mode=posix       # nounix 或 posix
version=target   # target 或 parent
bash bench.sh client "$mode" "$version" "$results" 192.168.53.107
```

`version` 只标记结果目录。切换版本时需单独编译、重启并核对 `/sys/module/ksmbd/srcversion`。每轮完成后，在客户端确认已卸载，再清理服务端本次新建的两个空文件和空目录。若使用已挂载的共享，可分别执行 `bash pilot.sh` 和 `bash client.sh posix /tmp/acl-out /mnt`，自行管理挂载及卸载。

四轮结果都保存后，用同一根目录汇总。以下示例把汇总文件写入新结果目录，保留本次归档。

```bash
bash bench.sh compare "$results" >"$results/summary.json" 2>"$results/counts.txt"
jq '.[] | {mount,command,median,mean}' "$results/summary.json"
```

## 归档内容

- `nounix/` 和 `posix/` 分别包含 `target/` 和 `parent/`。每个目录都有 hyperfine 导出的 `small.json`、`large.json`、合并的 `time.json`、计数器快照、构建日志、模块版本及虚拟机记录。
- `summary.json` 保存未舍入的汇总值和原始样本。`summary.csv` 方便导入表格。`counts.txt` 保存预热加五次正式测量的客户端计数增量。
- 可在本次归档根目录运行 `bash verify.sh`，检查构建和启动记录、ACL 一致性、挂载选项、退出状态及统计结果。此脚本用于验证随包附带的原始记录，重新测得的数据直接使用 `bash bench.sh compare` 汇总。

测试结束后已卸载共享并清理测试文件。原分支和 HEAD 已恢复，构建产物及两台 VM 中加载的模块仍对应最后一次构建的父提交。
