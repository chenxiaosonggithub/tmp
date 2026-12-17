# ksmbd 流信息查询性能对比

**Subject** `smb/server: limit stream information replies to the requested length` · [补丁索引](../README.md)

目标提交 `858f5f0f020f` 在四组测试中都缩短了查询耗时。与第一父提交 `09893e7a9516` 相比，每 10 万次查询的中位耗时减少 **50.47%～58.68%**。降幅最大的是 POSIX 挂载下带两个命名流的文件，每轮节省 17.692 秒。

每个数值均以秒为单位，耗时越低越好。差值为目标减父提交，变化率为差值除以父提交耗时。表内按未舍入数据计算。

## 每轮 10 万次查询的中位耗时

| 挂载 | 文件 | 父提交 | 目标提交 | 差值 | 变化率 |
|---|---|---:|---:|---:|---:|
| nounix | plain | 27.775 | 13.757 | -14.018 | -50.47% |
| nounix | named | 30.067 | 13.681 | -16.387 | -54.50% |
| posix | plain | 29.900 | 13.825 | -16.075 | -53.76% |
| posix | named | 30.149 | 12.457 | -17.692 | -58.68% |

## 每轮 10 万次查询的平均耗时

| 挂载 | 文件 | 父提交 | 目标提交 | 差值 | 变化率 |
|---|---|---:|---:|---:|---:|
| nounix | plain | 27.761 | 13.747 | -14.014 | -50.48% |
| nounix | named | 29.274 | 13.596 | -15.678 | -53.56% |
| posix | plain | 29.907 | 13.847 | -16.059 | -53.70% |
| posix | named | 30.123 | 12.422 | -17.701 | -58.76% |

## 逐轮耗时

| 版本 | 挂载 | 文件 | 第 1 轮 | 第 2 轮 | 第 3 轮 | 第 4 轮 | 第 5 轮 |
|---|---|---|---:|---:|---:|---:|---:|
| 父提交 | nounix | plain | 28.643 | 27.580 | 27.925 | 27.775 | 26.883 |
| 父提交 | nounix | named | 26.571 | 29.097 | 30.067 | 30.492 | 30.141 |
| 父提交 | posix | plain | 29.407 | 30.237 | 29.765 | 29.900 | 30.225 |
| 父提交 | posix | named | 29.488 | 30.149 | 30.112 | 30.623 | 30.240 |
| 目标提交 | nounix | plain | 13.757 | 13.534 | 14.112 | 14.028 | 13.306 |
| 目标提交 | nounix | named | 12.975 | 13.958 | 13.670 | 13.695 | 13.681 |
| 目标提交 | posix | plain | 13.752 | 13.613 | 13.825 | 14.032 | 14.014 |
| 目标提交 | posix | named | 12.857 | 12.010 | 12.457 | 12.502 | 12.283 |

[逐轮原始数据](samples.csv) · [完整统计](summary.csv) · [目标提交日志](target-client.log) · [父提交日志](parent-client.log)

## 核验与环境恢复

- 共 40 轮正式计时，合计 400 万次查询，范围为 12.010～30.623 秒。每个版本每种挂载的客户端计数均为 1,200,011 次 QUERY_INFO，含预热、校验及文件系统操作。CREATE、QUERY_INFO 和 CLOSE 失败数均为 0。
- 两版的服务端统计完全一致。每次挂载对应 2 个全局 `other` 状态计数。短跑及正式测试合计挂载 4 次，计数均为 8。另做仅挂载和卸载两种模式的对照后，计数均为 12。对照也能观察到相同增量，没有额外的流查询失败。
- 两次构建各阶段成功。关机切换版本时 QEMU 报告 `/etc/qemu-ifdown` 返回 256，服务端关机时还有一条 ens3 队列提示。两轮测试均通过 ens2 的同一地址完成。客户端与服务端内核日志检查未发现 panic、Oops 或内核告警堆栈。
- 测试结束后卸载了 CIFS 共享和服务端测试盘，清理了创建的文件，停止了本次启动的 ksmbd。未修改服务端配置。源码已恢复到 `for-ai` 的 `858f5f0f020f`，工作树干净。构建产物和两台保留运行的虚拟机仍对应最后构建的父提交。

## 方法与复现

2026-12-15 在两台 Fedora 40 x86_64 QEMU/KVM 虚拟机之间测试。客户端 qemu99 为 `192.168.53.108`，服务端 qemu98 为 `192.168.53.107`。使用 ksmbd 的 `test` 共享和同一块 ext4 测试盘。两版均运行 `7.4.0-rc6+`。

- 先测目标 `858f5f0f020ffd44df2025b35fd32c13d1faa7fc`，再测第一父提交 `09893e7a951661f5e350f6b400374ece5d154e25`。两次均通过 `bash ../x86_64-build.sh all` 编译并重启两台虚拟机。两个版本的 `.config`、`bzImage` 和 `cifs.ko` 的 SHA-256 一致。服务端实际加载的 `ksmbd.ko` Build ID 分别为 `c68fd475142525ee6539de91d0a5fe9f2792d760` 和 `bad160198235e8bea81d9edfb823e5d23453dc2f`。
- 分别使用 `vers=3.1.1,nounix,nohandlecache`、`vers=3.1.1,posix,nohandlecache`，以 `findmnt` 返回的完整选项核实实际模式。每种模式依次测试 `plain` 和 `named`。两者均为空文件，前者只有默认流，后者另有 `:one:$DATA` 和 `:two:$DATA`，内容分别为 `abc`、`def`。
- 由 Bash 准备文件、检查挂载、调用测试、卸载和汇总。内嵌 Python 在同一文件描述符上循环调用 `CIFS_QUERY_INFO`，每次恢复请求头 `(1, 22, 0, 0, 16384, 0)`。初次查询和每轮最后一次查询均核对返回长度、流名和大小。普通文件返回 38 字节，命名流文件返回 134 字节。
- 每个版本均先短跑校验，再正式测试。每组正式测试先单次校验，再预热 10 万次，之后连续测 5 轮，每轮 10 万次。使用 `perf_counter_ns()` 计时。统计包括重填请求头和同步 ioctl，不计入挂载、打开本地文件描述符、校验、预热及打印。短跑数据单独保存，未纳入统计。
- 该 ioctl 触发客户端 `smb2_ioctl_query_info()` 的 SMB2 CREATE、QUERY_INFO、CLOSE 复合请求。补丁让 ksmbd 在计算复合响应缓冲区大小时按请求的输出长度限制流信息部分。这里测得的是这条路径的端到端耗时，未单独测量内存分配耗时或独立 QUERY_INFO 请求。两版按固定顺序各启动一次，结果受虚拟机调度和宿主机负载影响。

### 复现命令

服务端需安装 `attr` 并已配置好 `test` 共享。将现有 ext4 测试卷挂到 `/tmp/s_test`，确认 `stream-bench` 目录尚不存在。首次运行使用 `create`，更换内核并重新挂载同一测试卷后使用 `reuse`。

```bash
bash server.sh create
# 第二个版本使用 bash server.sh reuse
```

客户端需安装 `cifs-utils` 和 Python 3，在虚拟机中以 root 执行。第二个版本将 `version` 改为 `parent`。如更换虚拟机，请同步调整服务端地址。

```bash
set -o pipefail
version=target
server=192.168.53.107
read -rs -p 'SMB password ' PASSWD
export PASSWD
bash client.sh "$server" 1000 1 | tee "$version-pilot.log"
bash client.sh "$server" 100000 5 | tee "$version-client.log"
bash mount-check.sh "$server" | tee "$version-control.log"
unset PASSWD
```

在两个正式测试日志所在目录运行以下命令，生成逐轮数据和对比表。

```bash
bash summarize.sh parent-client.log target-client.log > summary.csv
```

正式测试日志按 `sample 挂载模式 文件名 轮次 查询次数 耗时秒数` 保存原始计时。`samples.csv` 中每行对应一次正式计时。`summary.csv` 给出中位数、均值、差值、变化百分比以及每组的最小值和最大值。
