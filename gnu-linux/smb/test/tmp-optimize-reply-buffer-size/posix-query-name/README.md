# ksmbd 短 POSIX 文件名查询的耗时对比

**Subject** `ksmbd: convert short POSIX query names directly into the reply` · [补丁索引](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/README.md)

**确认了分配优化，未测出稳定的端到端提速。** 对 64 字节的 ASCII 文件名，应用补丁后每次 POSIX 查询省掉一次 130 B 的临时 UTF-16 分配。每轮 20 万次查询，两版分别启动时 POSIX 中位耗时减少 2.342 秒（9.42%），但未修改的非 POSIX 路径也减少了 6.20%。同次开机交替加载模块后，POSIX 四对差值的中位数为节省 0.675 秒，平均却多用 0.465 秒。现有数据不足以把固定比例的耗时降幅归因于这个补丁。

[复测步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/posix-query-name/methods.md) · [客户端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/posix-query-name/client.sh) · [查询程序](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/posix-query-name/query.c) · [服务端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/posix-query-name/server.sh) · [分配跟踪](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/posix-query-name/trace-server.sh) · [交替测试](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/posix-query-name/paired.sh)

## 分别启动两版内核的测试

每种挂载完整预热 1 轮，再正式测 5 轮，每轮 200,000 次强制属性查询。20 轮正式计时为 21.587～25.478 秒，4 轮预热为 21.871～24.850 秒。下表按未舍入的中位数计算。每轮减少时间等于父提交耗时减目标版耗时，降幅为减少时间除以父提交耗时。

| SMB 3.1.1 挂载 | 父提交中位数 | 目标版中位数 | 每轮减少 | 耗时降幅 |
| --- | ---: | ---: | ---: | ---: |
| POSIX（`posix`） | 24.871 s | 22.529 s | 2.342 s | 9.42% |
| 非 POSIX（`nounix`） | 24.707 s | 23.175 s | 1.531 s | 6.20% |

| 挂载 | 版本 | 第 1 轮 | 第 2 轮 | 第 3 轮 | 第 4 轮 | 第 5 轮 | 均值 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| POSIX | 父提交 | 23.897 | 23.598 | 25.396 | 24.871 | 25.478 | 24.648 |
| POSIX | 目标版 | 22.878 | 21.617 | 22.529 | 22.657 | 21.587 | 22.254 |
| 非 POSIX | 父提交 | 23.806 | 25.002 | 24.943 | 24.230 | 24.707 | 24.538 |
| 非 POSIX | 目标版 | 23.567 | 23.024 | 23.175 | 23.624 | 23.164 | 23.311 |

逐轮单位为秒。按均值计算，POSIX 耗时减少 9.71%，非 POSIX 减少 5.00%。父提交的服务端在开机后 319.425 秒记录一次 `Watchdog remote CPU 1 read timed out`，时钟源仍为 `kvm-clock`。所有轮次均保留。非 POSIX 对照也明显变快，说明分开启动、固定顺序的结果可能受到环境影响。不能直接从 9.42% 中扣掉 6.20% 来估算补丁收益。

## 同一次开机交替加载服务端模块

为减少两次启动和固定先后顺序的影响，补测期间客户端和服务端均保持同一次启动，只更换服务端的 `ksmbd.ko`。两份模块的 SHA-256 和实际加载的 Build ID 与上述两版完全一致。每块都重新加载模块、重启 ksmbd，再依次挂载 `nounix` 和 `posix`，每种挂载测一轮。每次仍执行 200,000 次相同的 `statx`。两版各预热一块后，按下表顺序做 4 对测试。20 轮含预热均在 18.015～25.617 秒之间。

表内单位为秒。每对的差值为父提交耗时减目标版耗时，正值表示目标版更快。各列分别使用未舍入数据计算。

| 对次 | 顺序 | POSIX 父提交 | POSIX 目标版 | POSIX 差值 | 非 POSIX 父提交 | 非 POSIX 目标版 | 非 POSIX 差值 |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 目标版→父提交 | 24.259 | 22.458 | +1.801 | 22.587 | 23.686 | −1.099 |
| 2 | 父提交→目标版 | 18.015 | 23.027 | −5.012 | 19.395 | 22.175 | −2.780 |
| 3 | 父提交→目标版 | 23.432 | 22.438 | +0.994 | 22.208 | 23.699 | −1.492 |
| 4 | 目标版→父提交 | 25.617 | 25.260 | +0.356 | 25.349 | 19.603 | +5.746 |

| 挂载 | 每对节省秒数的中位数 | 每对降幅的中位数 | 每对节省秒数的均值 | 目标版更快 |
| --- | ---: | ---: | ---: | ---: |
| POSIX | +0.675 s | +2.82% | −0.465 s | 3/4 对 |
| 非 POSIX | −1.296 s | −5.79% | +0.094 s | 1/4 对 |

这里先在每对内做差、计算降幅，再分别取中位数。第 2 对中 POSIX 父提交用时 18.015 秒，目标版用时 23.027 秒，两轮的查询数量和返回值都正确，保留原始结果。非 POSIX 的差值范围也很大。仅凭 4 对样本无法分离调度、网络抖动和短路径优化各自的影响。

## 计时路径与单一变量

两台 x86-64 Fedora QEMU 虚拟机上都使用 `7.4.0-rc6+` 和 `kvm-clock`。先测目标提交，再测父提交。两版均重新编译并重启两台虚拟机。只在同一挂载方式内比较。

- 两版源码差异只有 `fs/smb/server/smb2pdu.c`。内核配置、镜像、内核 notes 和 `cifs.ko` 的 SHA-256 一致。`ksmbd.ko` 不同，实际加载的两个模块 Build ID 均与当次构建一致。
- 两版均在 smb server 上运行 ksmbd，共享配置不变。复用同一 ext4 卷和同一批文件。计时文件位于共享根目录，名字为 64 字节 ASCII，inode 16385，内容为 5 字节 `hello`。
- smb client（192.168.53.108）把 `//192.168.53.107/test` 挂载到 `/mnt`。两版均先用 `nounix`，再用 `posix`，其他指定选项都是 `username=root,vers=3.1.1,actimeo=3600,nohandlecache,closetimeo=0`。脚本核对实际挂载选项和测试程序摘要。
- 用 [query.c](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/posix-query-name/query.c) 在预先打开的只读文件描述符上执行 `statx`，设置 `AT_EMPTY_PATH | AT_STATX_FORCE_SYNC`，每次校验大小为 5。这对应补丁说明中的 `stat --cached=never` 查询，单进程循环避免重复启动命令。hyperfine 测量整个进程，包括客户端、网络、服务端和返回值校验。文件准备、挂载、打开、读计数以及跟踪均在计时外。

## 为什么需要两种挂载

`cifs_getattr()` 在强制同步时让元数据缓存失效，`smb2_query_path_info()` 复用可读句柄。每次只发送一条独立的 `QUERY_INFO`。POSIX 挂载查询 `SMB_FIND_FILE_POSIX_INFO`，进入补丁修改的 `find_file_posix_info()`。非 POSIX 挂载查询 `FILE_ALL_INFORMATION`，进入未修改的 `get_file_all_info()`。因此，`nounix` 用来观察同一环境的耗时波动，不能把它的变化算作补丁收益。

独立 POSIX 响应为文件名留出 256 字节（448 字节缓冲区减去 4 字节前缀、72 字节响应头和 116 字节固定内容）。ASCII 文件名转为 UTF-16 后，127 个字符加上终止符刚好占 256 字节。128 个字符加终止符需要 258 字节，所以仍使用临时缓冲区。终止符不发到线上。

## 临时缓冲区核验

下表只统计 POSIX 查询转换文件名时的临时 UTF-16 申请。计时结束后单独跟踪，每版每种挂载每个长度各查询 10 次。每个请求都核对了工作线程、函数顺序、原始路径申请大小和返回的 5 字节文件大小。

| 共享根下 ASCII 文件名 | 父提交临时申请 | 目标版临时申请 | 目标版处理方式 |
| ---: | ---: | ---: | --- |
| 64 字节 | 10 × 130 B | 0 | 直接写入响应 |
| 127 字节 | 10 × 256 B | 0 | 含终止符正好放下 |
| 128 字节 | 10 × 258 B | 10 × 258 B | 去掉终止符后可放入响应 |
| 129 字节 | 10 × 260 B | 10 × 260 B | 额外使用一个 iov |

在 POSIX 挂载下，查询 64 字节文件名时，目标版比父提交少一次 130 B 临时申请。按每轮 20 万次推算，少申请 20 万次，累计申请量少 26,000,000 B。这个数字是请求字节数之和，不表示峰值内存减少了 26 MB。非 POSIX 挂载下，两版均未进入上述 POSIX 分支。两种路径仍会申请原始文件名缓冲区。

## 请求计数与复算

每轮客户端 `QueryInfos` 增加 200,000，`Creates`、`Closes`、三类失败和重连增量均为 0。每版服务端在第一组计时窗口内共增加 2,400,014 条 `QUERY_INFO`，其中 2,400,000 条来自预热和正式计时，剩余 14 条与挂载及文件准备有关。每版 `warning` 增量为 0，`error` 增量为 4，均计入 `other`。两版分别与各自的对照组比较，扣除指定的查询后，所有命令与状态计数增量一致。四个独立跟踪窗口的 `error` 增量均为 0。

复测后，在工作目录从日志复算，两组统计分别输出到 `results/`。

```bash
(cd results && python3 ../summarize.py && python3 ../paired.py)
```

## 清理与恢复

两组共 36 轮正式计时、8 轮预热，累计 8,800,000 次计时查询。所有计时轮次均超过 10 秒。已卸载 CIFS、删除本次 4 个文件、停止 ksmbd、卸载测试卷并关闭两台虚拟机。补测最后加载的是父提交模块，清理日志中磁盘模块摘要为目标版，运行中 Build ID 为父提交。两份临时模块副本已删除，源码恢复到原分支，构建目录保留最后一次编译的目标版产物。

QEMU 关机后网络清理脚本 `/etc/qemu-ifdown` 返回 256。各次启动后均核实网络地址和挂载，所有计时轮次的 CIFS 重连增量均为 0。
