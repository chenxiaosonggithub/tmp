# ksmbd 按 MaxOutputResponse 分配 IOCTL 响应的耗时对比

## 本轮复测 · `7a691f5f760b` 对比第一父提交 `b47f50a3713a`

先测目标，再测父提交。每种模式预热后各测 5 轮，最短一轮 13.483 秒。表中为每轮耗时中位数，节省和降幅按未舍入值计算。

| 负载 | 模式 | 每轮次数 | 父版 (s) | 目标 (s) | 节省 (s) | 降幅 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| SEEK_DATA / HOLE | nounix | 45,000 | 24.676 | 14.145 | 10.531 | 42.68% |
| SEEK_DATA / HOLE | posix | 45,000 | 25.079 | 16.667 | 8.411 | 33.54% |
| FIEMAP | nounix | 170,000 | 47.480 | 16.535 | 30.944 | 65.17% |
| FIEMAP | posix | 170,000 | 47.011 | 15.940 | 31.071 | 66.09% |

计时结束后单独跟踪主响应缓冲区的申请量。两种模式下的字节数和降幅都与提交说明一致。

| 请求 | 父版 (B) | 目标 (B) | 降幅 |
| --- | ---: | ---: | ---: |
| IOCTL (16 B) | 4,194,752 | 448 | 99.99% |
| CREATE + IOCTL (16 B) + CLOSE | 4,194,756 | 1,468 | 99.97% |
| IOCTL (16 KiB) | 4,194,752 | 16,500 | 99.61% |
| CREATE + IOCTL (16 KiB) + CLOSE | 4,194,756 | 17,516 | 99.58% |

[总报告](../retest/report.md#p07) · [复测步骤](../retest/README.md) · [计时原始记录](../retest/results/07-timing.zip) · [调试原始记录](../retest/results/07-memory.zip)

---

以下为历史记录及原有复测步骤。

**Subject** `smb/server: bound variable IOCTL replies by MaxOutputResponse` · [补丁索引](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/README.md)

在本次两台 Fedora QEMU 虚拟机上，该补丁使 **SEEK_DATA 和 SEEK_HOLE 成对查询的中位耗时降低约 32%，FIEMAP 降低 52%～56%**。两种 SMB 3.1.1 挂载下，每组目标版最慢的一轮都快于对应父提交最快的一轮。

[完整 Shell 步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/ioctl-reply/methods.md) · [客户端脚本](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/ioctl-reply/client.sh)

## 每轮节省多少时间

先测目标提交，再测父提交。每个版本、每种挂载、每个用例完整预热 1 轮，正式计时 5 轮。40 轮正式计时为 16.262～42.368 秒，8 轮预热最短 17.265 秒。

| 挂载方式 | 每轮工作量 | 父提交中位数 | 目标版中位数 | 每轮节省 | 耗时降幅 |
| --- | --- | ---: | ---: | ---: | ---: |
| 非 POSIX（nounix） | 37,500 对 seek | 26.834 s | 18.105 s | 8.728 s | 32.53% |
| POSIX（posix） | 37,500 对 seek | 27.708 s | 18.852 s | 8.856 s | 31.96% |
| 非 POSIX（nounix） | 135,000 次 FIEMAP | 38.114 s | 18.167 s | 19.947 s | 52.34% |
| POSIX（posix） | 135,000 次 FIEMAP | 40.014 s | 17.648 s | 22.365 s | 55.89% |

节省时间为父提交减目标版，降幅为节省时间除以父提交耗时。差值与百分比使用未舍入的原始值计算。不同用例的每轮请求数不同，只在同一行内比较。

| 挂载方式 | 用例 | 父提交均值 | 目标版均值 | 每轮节省 | 耗时降幅 |
| --- | --- | ---: | ---: | ---: | ---: |
| nounix | seek | 26.754 s | 17.598 s | 9.156 s | 34.22% |
| posix | seek | 27.817 s | 18.612 s | 9.205 s | 33.09% |
| nounix | FIEMAP | 37.669 s | 17.791 s | 19.877 s | 52.77% |
| posix | FIEMAP | 40.292 s | 17.363 s | 22.929 s | 56.91% |

## 怎样测

smb client（192.168.53.108）挂载 smb server（192.168.53.107）的 ksmbd 共享 `//192.168.53.107/test`。两版均先挂载 `nounix`，后挂载 `posix`，其余选项为 `username=root,vers=3.1.1,nohandlecache,closetimeo=0`。两版的实际挂载选项逐项相同。

每次使用同一个 3 MiB 文件。首尾各 1 MiB 是空洞，中间 1 MiB 是数据。两版复用同一个 ext4 卷和 inode 139266，内容 SHA-256 相同。`filefrag -v` 均只报告一个数据区间。每轮启动一个只读的 xfs_io，从客户端 tmpfs 读取预先生成的命令列表。hyperfine 记录整个进程耗时，输出也写入 tmpfs，计时结束后用 cmp 逐字节核对。

- **seek** 用 `seek -d 0`。xfs_io 6.5.0 会先调用 `SEEK_DATA(0)` 返回 1 MiB，再调用 `SEEK_HOLE(1 MiB)` 返回 2 MiB。第二次调用不会打印在命令输出中，已用系统调用跟踪核实。每轮 75,000 次 IOCTL，还伴随约 75,000 次 QUERY_INFO，耗时包含对文件属性的重验。
- **FIEMAP** 用 `fiemap -n 8 0 3m`。每轮 135,000 次 IOCTL，只伴随 3 次 QUERY_INFO。范围查询在这组操作中占比更高，观察到的耗时降幅也更大。若只选一个用例复测，建议优先测这一组。

先准备两版内核和服务端，再在客户端的独立工作目录运行下列命令。首次新建文件，重启后父提交复用。完整的构建、启动、跟踪和清理顺序见[复测步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/ioctl-reply/methods.md)。

```bash
set -o pipefail
server=192.168.53.107
v=target    # 测父提交时改为 parent
read -rs -p 'SMB password ' PASSWD
echo
export PASSWD
if [[ $v == target ]]; then
    bash client.sh "$server" "$v" create
fi
bash client.sh "$server" "$v" bench 2>&1 | tee "$v-bench.log"
```

## 确认命中补丁

在正式计时后为每种挂载单独跟踪 10 对 seek 和 10 次 FIEMAP。服务端在同一工作线程中依次观察到 `smb2_allocate_rsp_buf()`、分配事件、`smb2_ioctl()` 和 `fsctl_query_allocated_ranges()`。两种挂载下均得到下表中的结果。数值来自 `kmem:kmalloc` 的 `bytes_req`，表示服务端主响应缓冲区的单次申请量，不代表网络传输量或实际常驻内存。

| 操作 | 每次 SMB 请求的 MaxOutputResponse | 父提交申请量 | 目标版申请量 |
| --- | ---: | ---: | ---: |
| SEEK_DATA 或 SEEK_HOLE | 16 B | 4,194,752 B | 448 B |
| FIEMAP | 16,384 B | 4,194,752 B | 16,500 B |

共 48 轮，客户端每轮的 IOCTL 增量均符合预期，合计 5,040,000 次，无 IOCTL 或 QUERY_INFO 失败、重连及额外 FLUSH。两版服务端包含预检和挂载的窗口各增加 2,520,016 次 IOCTL。每版的 `warning` 增加 900,006 次，`error` 增加 4 次。

- 单个 seek 只请求一个范围。返回中间的数据段后，查询区间仍有尾部空洞。`ksmbd_vfs_query_allocated_ranges()` 在已填满一个范围且未到末尾时返回 `-E2BIG`，服务端用 `STATUS_BUFFER_OVERFLOW` 返回该范围，客户端 `smb3_llseek()` 接受这个结果。每个跟踪窗口的 20 次 seek 和 10 次 FIEMAP 恰好增加 20 次 warning、0 次 error。完整计时每版含预热共 900,000 次 seek，另有 6 次预检 warning。
- 每版仅挂载再卸载两种模式的对照也增加 4 次 error，分类均为 other。四个抽查窗口内 error 增量均为 0。两版未更改 ksmbd 配置。

## 复算和环境记录

若已将两版的汇总数据和跟踪日志放入 `results/`，可执行以下命令复核耗时及 4 个跟踪窗口。逐轮表的第 0 轮是预热，统计只取第 1～5 轮。

```bash
cd results
bash ../summarize.sh && bash ../check-trace.sh
```

两版均通过内核和模块编译、安装检查。两台虚拟机每版均重启，`uname -r` 均为 `7.4.0-rc6+`。两版构建配置、bzImage 和 cifs.ko 的 SHA-256 一致，运行时 ksmbd Build ID 分别与构建产物匹配。

两版各启动一次，顺序固定。调度和缓存状态可能影响绝对耗时。时钟源均为 kvm-clock。两版服务端在计时前、目标版客户端在首轮预热期间各出现一次时钟看门狗超时，正式轮次未发现同类提示。关机时 QEMU 报告 qemu-ifdown 返回 256，重启后地址、挂载、数据和计数均通过检查。

测试完成后已删除共享中的测试数据、卸载 CIFS 和测试卷、停止 ksmbd 并恢复源码到原分支。两台虚拟机及构建产物仍对应父提交。
