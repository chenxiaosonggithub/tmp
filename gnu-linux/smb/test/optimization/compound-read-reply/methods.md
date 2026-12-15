# 复现方法

在独立的结果目录中运行，避免覆盖已有结果。使用两台 Fedora 40 x86_64 QEMU 虚拟机和 ksmbd 的 `test` 共享。脚本和结果放在两台虚拟机都能访问的目录，独立于 SMB 测试共享。虚拟机中的操作均以 root 执行。

## 内核和测试数据

1. 记录原分支及 HEAD，确认工作区和暂存区的已跟踪文件干净。先执行 `git checkout --detach 26b186ebf6d4d8c0e186e8a22c2fd2a4a5b63513` 和 `bash ../x86_64-build.sh all`。确认 olddefconfig、bzImage、modules 和 modules_install 成功，再启动客户端 qemu99 和服务端 qemu98。对照 `*-build-id.log` 检查内核和实际加载的 cifs、ksmbd 模块。
2. qemu98 上确认 `/tmp/s_test` 是 `test` 共享的路径，挂载已有 ext4 测试卷。首次运行 `bash server.sh create`。它在新目录 `mf-bench-26b186ebf6d4` 创建空文件 `target` 及 `l0001` 至 `l5000`。每个文件含 XSym 头、目标长度、MD5 和填充到 1024 字节的目标字段，合计 1067 字节。脚本核对每个文件的 SHA-256 并启动 ksmbd。
3. 执行下方客户端测试。待目标版本所有测试结束后，确认无客户端连接，停止 ksmbd，卸载测试卷并保留文件。切换到第一父提交 `git checkout --detach cafb2c381000bd2fbb37ed18e08d0929d12d819f`，执行同样的完整构建并重启两台虚拟机，重新挂载同一测试卷。用 `bash server.sh reuse` 复核并复用原文件。对父提交重复相同测试。
4. 两版结果齐全后，在结果目录运行 `bash summarize.sh` 生成 `samples.csv` 和 `summary.csv`。恢复原分支并核对 HEAD。客户端已卸载且无其他连接时，在服务端运行 `bash server.sh cleanup`，然后卸载测试卷。清理会核对数据、停止本次启动的 ksmbd 并移除本次创建的 5000 个文件、目标文件及子目录。

## 客户端

安装 cifs-utils、coreutils、findutils、hyperfine 和 jq。保持 `/mnt` 空闲，第二版将 `version` 改为 `parent`。在实际环境中 qemu99 为 `192.168.53.108`，qemu98 为 `192.168.53.107`。

```bash
set -o pipefail
version=target
server=192.168.53.107
read -rs -p 'SMB password ' PASSWD
echo
export PASSWD
bash client.sh "$server" "$version" pilot 1 2>&1 | tee "$version-pilot.log" &&
bash client.sh "$server" "$version" bench 12 2>&1 | tee "$version-bench.log"
unset PASSWD
```

- 分别挂载 `nounix`、`posix`，固定其他选项为 `username=root,vers=3.1.1,mfsymlinks,nohandlecache,actimeo=0`。逐项核对 findmnt 返回的完整选项和共享地址。
- 试跑时先在独立 tracefs 实例中抽查一个链接的 `cifs:smb3_read_done`，关闭并删除实例后逐一核对 5000 个链接都解析为 `target`。每种模式单遍预热 1 次、试跑 2 次。带 `pilot` 的文件只用于校验和确定工作量，均不进入正式统计。
- 正式测试前，在客户端本地 /tmp 生成 12 遍有序文件名列表。hyperfine 使用 `--shell=none --warmup 1 --runs 5`，执行 `xargs -a "$list" -n 5000 readlink --`。每轮串行启动 12 次 readlink，每次读取同一批 5000 个链接。计时包含 xargs、进程启动和输出至 /dev/null 的开销，不包含挂载、生成列表、跟踪和预热。每组对比 /proc/fs/cifs/Stats 前后计数，含预热应新增 360000 次 READ。
- `*-bench-*.json` 是 hyperfine 原始结果，单位为秒。汇总同时校验每组 5 个样本和退出码、均值、中位数以及 READ 计数。差值为目标减父提交，变化率为差值除以父提交耗时，负值表示用时减少。

## 计时外的服务端分配抽样

每个版本的两组正式测试完成后，另挂载共享，两台虚拟机使用同一结果目录。先在服务端运行下方命令，随后在客户端运行第二条命令。两端指定相同的 `version`，客户端沿用上文的 `server`，并在执行前设置 `PASSWD`。

```bash
# qemu98
bash alloc-server.sh "$version" | tee "$version-alloc-server.log"
# qemu99
read -rs -p 'SMB password ' PASSWD
echo
export PASSWD
bash alloc-client.sh "$server" "$version" | tee "$version-alloc-client.log"
unset PASSWD
```

在每种挂载上先对空文件 `target` 做 10 次 stat 作为对照，再读取 10 个不同的 MF 链接。服务端在单独的 tracefs 实例中记录 `kmem:kmalloc`，仅保留来自 `smb2_allocate_rsp_buf` 且 `bytes_req >= 1000` 的申请大小。客户端同步等待服务端结束当前采样后再切换操作或卸载。每个 `*.sizes` 文件按事件顺序列出申请字节数。该数字表示一次申请的大小，不能直接推算峰值内存、实际分配量或网络传输量。正式计时期间未开启这项追踪。

`sync-pilot/` 保留第一次调试两台虚拟机同步的记录。初次同步时，服务端的跟踪窗口包含下一次挂载操作。改为客户端等待每次跟踪结束后才切换操作，重新采样后只使用结果目录顶层的 `*.sizes`。两轮附加检查均在对应版本正式计时结束后进行。
