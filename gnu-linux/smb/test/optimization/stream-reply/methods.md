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
