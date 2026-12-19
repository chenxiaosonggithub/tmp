# ksmbd 按 OutputBufferLength 分配扩展属性响应的耗时对比

## 本轮复测 · `e19b2b31bc05` 对比第一父提交 `7a691f5f760b`

先测目标，再测父提交。每种模式预热后各测 5 轮，最短一轮 14.016 秒。表中为每轮耗时中位数，节省和降幅按未舍入值计算。

| 负载 | 模式 | 每轮次数 | 父版 (s) | 目标 (s) | 节省 (s) | 降幅 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 无扩展属性 | nounix | 76 | 46.880 | 14.833 | 32.047 | 68.36% |
| 无扩展属性 | posix | 76 | 46.048 | 15.738 | 30.310 | 65.82% |
| 含扩展属性 | nounix | 19 | 46.134 | 15.013 | 31.121 | 67.46% |
| 含扩展属性 | posix | 19 | 45.832 | 16.032 | 29.801 | 65.02% |

计时结束后单独跟踪主响应缓冲区的申请量。两种模式下的字节数和降幅都与提交说明一致。

| 请求 | 父版 (B) | 目标 (B) | 降幅 |
| --- | ---: | ---: | ---: |
| CREATE + QUERY_INFO + CLOSE | 4,194,756 | 16,476 | 99.61% |
| QUERY_INFO | 4,194,752 | 15,456 | 99.63% |

[总报告](../retest/report.md#p08) · [复测步骤](../retest/README.md) · [计时原始记录](../retest/results/08-timing.zip) · [调试原始记录](../retest/results/08-memory.zip)

---

以下为历史记录及原有复测步骤。

**Subject** `smb/server: bound extended attribute replies by OutputBufferLength` · [补丁索引](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/README.md)

在本次两台 Fedora QEMU 虚拟机上，该补丁让 `getfattr -R -d` 扫描目录树的**中位耗时降低 57.47%～59.48%，每轮节省 19.874～22.380 秒**。四组中，目标版最慢的一轮都快于对应父提交最快的一轮。

[复测步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/ea-reply/methods.md) · [客户端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/ea-reply/client.sh) · [服务端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/ea-reply/server.sh)

## 每轮节省多少时间

先测目标提交，再测父提交。每组分别取 5 轮正式计时的中位数。40 轮正式计时为 13.047～38.953 秒，8 轮预热最短 13.374 秒。所有轮次均超过 10 秒。

| SMB 3.1.1 挂载 | 用户扩展属性 | 父提交中位数 | 目标版中位数 | 每轮节省 | 耗时降幅 |
| --- | --- | ---: | ---: | ---: | ---: |
| 非 POSIX（nounix） | 无 | 34.583 s | 14.709 s | 19.874 s | 57.47% |
| 非 POSIX（nounix） | 每个对象 1 个 | 36.328 s | 14.948 s | 21.381 s | 58.85% |
| POSIX（posix） | 无 | 37.386 s | 15.401 s | 21.984 s | 58.80% |
| POSIX（posix） | 每个对象 1 个 | 37.627 s | 15.247 s | 22.380 s | 59.48% |

节省时间为父提交耗时减目标版耗时，降幅为节省时间除以父提交耗时。差值与百分比使用未舍入的数值计算。按均值计算，四组降幅依次为 58.24%、59.44%、58.86%、59.02%。

## 怎样复测

smb client（192.168.53.108）通过 Linux CIFS 挂载 smb server（192.168.53.107）的 ksmbd 共享。两版均以 SMB 3.1.1 先挂载 `nounix`，再挂载 `posix`。共用 `username=root,actimeo=3600,nohandlecache,closetimeo=0`。先在服务端创建独立目录和两棵测试树，重启后按同一 inode 清单复用。

| 目录树 | 单遍扫描 | 同一个 getfattr 进程的路径参数 | 每轮输出 |
| --- | --- | --- | --- |
| `plain` | 1 个目录和 1,999 个空文件，均无用户扩展属性 | 重复 `plain` 56 次 | 空 |
| `attr` | 文件布局相同，每个对象都有 `user.bench="abc"` | 重复 `attr` 14 次 | 28,000 组路径和属性值 |

每个版本、挂载和目录树组合，先完整预热 1 轮，再正式计时 5 轮。每轮以 hyperfine 计时 `getfattr -R -d`，输出写到客户端 tmpfs。每轮结束后核验退出码、完整输出及 CIFS 请求计数。以下命令假定已经按[复测步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/ea-reply/methods.md)启动服务、准备数据并进入两台机共享的工作目录。

```bash
# smb server 在两版正式测试前都校验同一份数据
bash server.sh reuse

# smb client 在两个版本上运行同一命令，父提交改为 v=parent
v=target
read -rs -p 'SMB password ' PASSWD
echo
export PASSWD
bash client.sh 192.168.53.107 bench > "results/$v-bench.log" 2>&1
unset PASSWD
```

## 为什么两棵树的扫描次数不同

计时外抽查每棵树的 4 个文件。无属性文件只调用一次 `listxattr`。有属性文件调用两次 `listxattr` 和两次 `getxattr`。本次客户端的 `smb2_query_eas()` 每次都发送 `CREATE / QUERY_INFO / CLOSE` 复合请求。因此两组正式轮各有 112,000 次 `QUERY_INFO`。这使两组选用的工作量都足以持续 10 秒以上。两棵树的遍历量和输出量不同，只在同一行比较两版耗时。

| 挂载 | 目录树 | 每正式轮 CREATE 和 CLOSE 各自次数 | QUERY_INFO | QUERY_DIRECTORY |
| --- | --- | ---: | ---: | ---: |
| nounix | plain | 112,056 | 112,000 | 784 |
| nounix | attr | 112,014 | 112,000 | 196 |
| posix | plain | 112,056 | 112,000 | 1,064 |
| posix | attr | 112,014 | 112,000 | 266 |

`actimeo=3600` 避免了普通属性缓存到期导致的额外查询。每组预热因首次查找目录，额外增加一次 `QUERY_INFO`、一次 `CREATE` 和一次 `CLOSE`。两版按轮核对所有计数，客户端记录的四类操作失败及重连增量均为 0。

## 确认命中补丁

计时结束后用独立的 tracefs 实例跟踪服务端，在同一个工作线程内核对 `smb2_allocate_rsp_buf`、分配事件、`smb2_open`、`smb2_query_info`、`smb2_get_ea`、`smb2_close` 的调用顺序。每个版本每种挂载均命中 20 次 EA 查询，另有 11 次普通查询未纳入分配统计。

| 挂载 | 父提交单次申请量 | 目标版单次申请量 | 申请量降幅 |
| --- | ---: | ---: | ---: |
| nounix | 4,194,756 B | 16,476 B | 99.61% |
| posix | 4,194,756 B | 16,476 B | 99.61% |

本次客户端 `CIFSMaxBufSize` 为 16,384 字节，按 `smb2_query_eas()` 计算，`OutputBufferLength = 16,384 − 880 − 124 = 15,380` 字节。父提交在复合请求中对 `FILE_FULL_EA_INFORMATION` 回退到大缓冲区。目标版按输出长度限定 EA 响应，再计入其余命令、头和对齐。表中是 `kmem:kmalloc` 记录的 `bytes_req`，表示主响应缓冲区的申请字节数。耗时表衡量端到端扫描，两张表的百分比含义不同。本用例仅验证 Linux CIFS 发起的复合请求，未测独立 QUERY_INFO 的耗时。

## 怎样核验单一变量

- `git diff` 只有 `fs/smb/server/smb2pdu.c` 改变。两次编译均通过。两台虚拟机每版均重启，`uname -r` 为 `7.4.0-rc6+`。两版的 `.config`、`bzImage`、`cifs.ko` 及运行中的内核 notes 摘要相同。两版的 `ksmbd.ko` 不同，加载的模块 Build ID 与各自构建产物匹配。
- 两版复用同一个 ext4 测试卷、相同的 inode、扩展属性和 ksmbd 配置。短扫描预检只用于选取工作量，正式对比前已重启两台机器。
- 每版服务端统计窗口涵盖挂载、预热、计时和卸载，均增加 2,688,018 次 QUERY_INFO。`error/other` 各增加 1,344,004 次。无用户属性时，`smb2_get_ea()` 返回 `STATUS_NO_EAS_ON_FILE`，客户端列举属性时将 `-ENODATA` 转为空列表。每版恰有 1,344,000 次这类请求，另 4 次与仅挂载和卸载的对照一致。每个跟踪窗口中 4 个无属性文件对应 4 次 `error/other`。每版 840 次 `warning` 与 840 次目录扫描结束的 `STATUS_NO_MORE_FILES` 数量相符。
- 两版固定顺序，各启动一次进行正式测试。宿主机负载和虚拟机调度仍可能影响绝对耗时。时钟源均为 `kvm-clock`。目标版服务端在计时期间、目标版客户端在计时后的跟踪挂载期间各出现一次时钟看门狗读取超时，所有样本均保留。QEMU 关机时报告 `qemu-ifdown` 返回 256，启动后两版地址、挂载和请求核验均通过。

复测后，在工作目录执行以下命令复算。`samples.tsv` 第 0 轮为预热，第 1～5 轮计入统计。

```bash
cd results
bash ../verify.sh && bash ../check-trace.sh && bash ../summarize.sh
```

已卸载 CIFS、删除本次测试树、停止 ksmbd、卸载测试卷并关闭两台虚拟机。源码已恢复到原分支，构建目录保留父提交产物。
