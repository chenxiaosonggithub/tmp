# ksmbd 复合写请求耗时对比

## 本轮复测 · `b47f50a3713a` 对比第一父提交 `cc075a0cdc03`

先测目标，再测父提交。每种模式预热后各测 5 轮，最短一轮 15.331 秒。表中为每轮耗时中位数，节省和降幅按未舍入值计算。

| 负载 | 模式 | 每轮次数 | 父版 (s) | 目标 (s) | 节省 (s) | 降幅 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 复合 WRITE 1 KiB | nounix | 180,000 | 51.971 | 15.908 | 36.062 | 69.39% |
| 复合 WRITE 1 KiB | posix | 180,000 | 52.858 | 16.173 | 36.685 | 69.40% |

计时结束后单独跟踪主响应缓冲区的申请量。两种模式下的字节数和降幅都与提交说明一致。

| 请求 | 父版 (B) | 目标 (B) | 降幅 |
| --- | ---: | ---: | ---: |
| CREATE + WRITE + CLOSE | 4,194,756 | 1,468 | 99.97% |

本轮用 libsmb2 直连。单独运行直连脚本时，对计时和汇总均设置 `SMB_ROUNDS=5` 可复现本轮次数。默认仍为 10 轮。

[总报告](../retest/report.md#p06) · [复测步骤](../retest/README.md) · [计时原始记录](../retest/results/06-timing.zip) · [调试原始记录](../retest/results/06-memory.zip)

---

以下为历史记录及原有复测步骤。

**Subject** `smb/server: bound compound reply space for writes` · [补丁索引](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/README.md)

## libsmb2 直连对比（无 CIFS 挂载）

**在相同的 `CREATE + WRITE + CLOSE` 负载下，该补丁使非 POSIX 和 POSIX 两组的每轮中位耗时分别减少了 29.248 秒（55.42%）和 29.579 秒（55.97%）。** 两组都由 libsmb2 直接发送复合请求。这个结果衡量 ksmbd 处理复合写时的收益，不能直接用于估算普通 Linux CIFS 挂载写入的提速。

| 扩展模式 | 每轮耗时 | 父提交 | 目标提交 | 节省时间 | 降幅 |
| --- | --- | ---: | ---: | ---: | ---: |
| `nounix` | 中位数 | 52.775 s | 23.526 s | 29.248 s | 55.42% |
| `nounix` | 均值 | 52.460 s | 23.414 s | 29.046 s | 55.37% |
| `posix` | 中位数 | 52.845 s | 23.266 s | 29.579 s | 55.97% |
| `posix` | 均值 | 52.750 s | 23.303 s | 29.446 s | 55.82% |

每轮连续发送 180,000 组复合请求。每个版本、每种模式预热 1 轮，正式计时 10 轮。40 轮正式样本最短 22.204 秒，4 轮预热最短 21.098 秒。节省时间和降幅按未舍入的数值计算，降幅为 `(父提交耗时 - 目标版耗时) / 父提交耗时`。复测脚本生成的 `summary.csv` 用负值表示耗时减少。

[直连复测步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/compound-write-reply/README.md#libsmb2-直连复测步骤)

<details>
<summary>每轮耗时（秒，预热不计入统计）</summary>

| 轮次 | 非 POSIX 父提交 | 非 POSIX 目标版 | POSIX 父提交 | POSIX 目标版 |
| --- | ---: | ---: | ---: | ---: |
| 预热 | 52.361684145 | 21.098262614 | 52.187948021 | 23.096020850 |
| 1 | 51.411489161 | 22.275636640 | 53.562068390 | 23.131216808 |
| 2 | 53.477201460 | 22.429322579 | 52.019963349 | 23.250400468 |
| 3 | 51.681987372 | 24.018044890 | 51.630832124 | 23.558356295 |
| 4 | 52.887453268 | 22.575297855 | 51.873075203 | 22.204174598 |
| 5 | 53.029818586 | 23.874526003 | 52.613724617 | 23.526641561 |
| 6 | 52.942962283 | 24.217957011 | 53.076503550 | 23.281662390 |
| 7 | 53.227347960 | 24.511927977 | 53.983300853 | 24.161219136 |
| 8 | 51.815511184 | 23.994286819 | 53.202960650 | 22.979596097 |
| 9 | 51.468332217 | 23.178031475 | 51.901160109 | 23.702229348 |
| 10 | 52.661702634 | 23.064542665 | 53.633326518 | 23.239415214 |

</details>

### 两组只切换一个参数

[client.sh](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/compound-write-reply/libsmb2/client.sh) 按相同顺序调用同一个 [client](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/compound-write-reply/libsmb2/client.c) 二进制文件。以下是脚本中计时部分的核心调用。

```bash
for mode in nounix posix; do
    ./client "$server" "$mode" bench
done
```

`nounix` 和 `posix` 是程序参数。两组均未执行 `mount.cifs`。`nounix` 不声明 SMB 3.1.1 POSIX 扩展，CREATE 不带 POSIX 上下文。`posix` 在 NEGOTIATE 时加入 `0x0100` 上下文，验证服务端返回的扩展标识，并在每条 CREATE 中携带 POSIX 上下文。程序逐次核对 CREATE 响应与所选模式一致。

两版均使用相同的两台 x86_64 QEMU/KVM 虚拟机，内核为 `7.4.0-rc6+`。两版使用相同的客户端程序、脚本和 ksmbd 配置，服务端复用同一 ext4 文件（inode 16385）。每次用 `FILE_OPEN` 打开已有文件，从偏移 0 覆盖写 1,024 个 `W` 并关闭。三条命令合在一个请求里，收到三个成功响应并确认写满 1,024 字节后才发下一组。本次先测目标版再测父提交，每版只启动一次，均先测 `nounix` 再测 `posix`。虚拟机调度和固定测试顺序可能影响数值。

### 如何验证两组都命中了补丁

计时结束后，各组单独跟踪 10 次。每次均观察到一次 `smb2_allocate_rsp_buf()`，随后同一工作线程依次执行 `smb2_open()`、`smb2_write()` 和 `smb2_close()`。两种模式下，单次复合请求的主响应缓冲区申请量（`kmalloc` 的 `bytes_req`）都从 **4,194,756 字节降至 1,468 字节**。只有 `posix` 组调用 `create_posix_rsp_buf()`，两版分别抽查的 10 次请求均命中。

每版的 `bench` 包括两种模式各 1 次计时外请求、1 轮预热和 10 轮正式样本。服务端 CREATE、WRITE、CLOSE 计数各增加 3,960,002，写入 4,055,042,048 字节。每版全局 `error` 计数增加 2，只建立和断开两个连接的对照也增加 2。四个跟踪窗口内各有 30 条命令成功，错误增量为 0。

两版都使用 `kvm-clock`。目标版两端在启动约 1.2 秒时、父提交服务端在约 9.2 秒时、父提交客户端在计时结束后的清理阶段，各出现一次时钟看门狗超时。切换版本关机时 QEMU 提示 `qemu-ifdown` 返回 256。重启后网络和两组试跑均通过，计时期间未观察到同类提示。

### libsmb2 直连复测步骤

**1. 准备程序和内核。** 把 [libsmb2](https://github.com/chenxiaosonggithub/tmp/tree/master/gnu-linux/smb/test/optimization/compound-write-reply/libsmb2) 下的源码、补丁和脚本复制到两台虚拟机都能访问的独立工作目录。客户端不需要挂载 SMB 共享。在 Ubuntu 上安装好 `wget`、`patch` 和 `dpkg-deb`，进入该目录，执行一次 [prepare.sh](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/compound-write-reply/libsmb2/prepare.sh)（`bash prepare.sh`）。脚本下载并校验 `libsmb2 6.2+dfsg-3` 的源码、发行版补丁和 amd64 开发包。smb client 需要 GCC、patch 和 krb5-devel。[build.sh](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/compound-write-reply/libsmb2/build.sh) 仅为测试程序编译带 [POSIX 协商支持](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/compound-write-reply/libsmb2/negotiate.patch) 的对象并与静态库链接，不替换系统库。

在构建终端按[路径变量](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/methods.md#路径变量)说明设置 `KERNEL_SRC`，记录当前分支和提交，按 Subject 切换到目标提交。

```bash
cd "$KERNEL_SRC" &&
orig_branch=$(git symbolic-ref --short HEAD) &&
orig_head=$(git rev-parse HEAD) &&
subject='smb/server: bound compound reply space for writes' &&
target=$(git log -1 --format=%H --fixed-strings --grep="$subject" HEAD) &&
test -n "$target" && test "$(git show -s --format=%s "$target")" = "$subject" &&
parent=$(git rev-parse "$target^1") &&
git diff --quiet && git diff --cached --quiet &&
git checkout --detach "$target"
```

先构建并部署目标提交的内核和模块，完成第 2 至 6 步并保留测试文件。再切换到父提交，重复构建、部署和测试步骤。

```bash
git checkout --detach "$parent"
```

每次构建都确认内核编译和模块安装成功。用 `readelf -n x86_64-build/fs/smb/server/ksmbd.ko | grep 'Build ID'` 记录模块标识，重启 smb client 和 smb server，核对 `uname -r` 和 `cat /proc/sys/kernel/random/boot_id`。启动服务后，确认 `server.sh` 输出的 `ksmbd ID` 与本次构建一致。

两台虚拟机均以 root 进入同一个工作目录，执行 `set -o pipefail`。测目标版时设置 `v=target`，测父提交时设置 `v=parent`。

**2. 在 smb server 准备同一个文件。** 保持原有的 ksmbd 配置，确认服务已停止、`test` 是指向 `/tmp/s_test` 的专用可写共享。以下 UUID 对应本次的服务端 ext4 卷。新一轮对比先用 `create` 独占创建文件，父提交用 `reuse` 复用。若准备阶段已生成专用测试文件，在确认它可以覆盖和删除后将 `stage` 设为 `reuse`。[server.sh](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/compound-write-reply/libsmb2/server.sh) 会先校验长度、内容和权限。本次沿用了准备阶段创建的文件，两版都执行 `reuse`。

```bash
uuid=159fd87e-6ac3-4d44-b803-3345f43a6f15
mkdir /tmp/s_test &&
mount -t ext4 -U "$uuid" /tmp/s_test &&
findmnt -rn -M /tmp/s_test -o SOURCE,UUID,FSTYPE &&
sha256sum /usr/local/etc/ksmbd/ksmbd.conf "$(modinfo -n ksmbd)"
stage=create
if [[ $v == parent ]]; then
    stage=reuse
fi
bash server.sh "$stage"
stats() {
    grep -E '^(clients|open_files|written_bytes|SMB2_(CREATE|WRITE|CLOSE|NEGOTIATE|SESSION_SETUP|TREE_CONNECT|TREE_DISCONNECT|LOGOFF)|success|error|other):' \
        /proc/fs/ksmbd/server
}
```

**3. 在 smb client 编译并试跑。** 每版只编译一次。两种模式各执行 2,001 组复合请求，任何一条命令失败、写入不足 1 KiB 或响应上下文不符合所选模式，程序都会退出。

```bash
server=192.168.53.107
read -rs -p 'SMB password ' PASSWD
echo
export PASSWD
bash build.sh 2>&1 | tee "$v-cc.log" &&
bash client.sh "$server" "$v" pilot 2>&1 | tee "$v-pilot.log"
```

**4. 计时。** 在 smb server 执行 `stats > "$v.before"`，确认没有其他客户端。在 smb client 运行下面一条命令，自动依次测完 `nounix` 和 `posix`。然后在 smb server 执行 `stats > "$v.after"` 和 `bash server.sh check`。

```bash
bash client.sh "$server" "$v" bench 2>&1 | tee "$v-bench.log"
```

计时程序使用 `CLOCK_MONOTONIC`。每个模式单独建立一条 SMB 3.1.1 连接，首次打开已有文件并提交一组请求，随后预热 1 轮，正式计时 10 轮。每轮包含组包、网络往返、服务端处理和客户端校验。连接、首组操作、输出、断开连接和跟踪均在计时外。

**5. 抽查分配和连接计数。** 在 smb client 执行 `bash client.sh "$server" "$v" trace`。每次客户端显示 `READY`，在 smb server 设置对应的 `mode=nounix` 或 `mode=posix` 并执行 `bash trace.sh | tee "$v-alloc-$mode.log"`。看到 `Tracing` 后在客户端按回车，看到 `DONE` 后在服务端按回车。等跟踪结束再在客户端按回车。每组只跟踪 10 次。[trace.sh](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/compound-write-reply/libsmb2/trace.sh) 使用独立的 ftrace 实例，退出时自动清理。

在 smb server 执行 `stats > "$v-ctrl.before"`，在 smb client 执行 `bash client.sh "$server" "$v" connect` 和 `unset PASSWD`。在 smb server 执行 `stats > "$v-ctrl.after"`。该对照只连接和断开两个会话，不发文件操作。按下列命令核对两段的计数增量。

```bash
paste "$v.before" "$v.after" "$v-ctrl.before" "$v-ctrl.after" |
    awk 'BEGIN { print "counter bench connect" } { print $1, $4-$2, $8-$6 }'
```

**6. 清理并汇总。** 在 smb server，目标版执行 `bash server.sh finish` 保留测试文件，父提交执行 `bash server.sh cleanup` 仅删除本次测试文件。两条命令都会检查无客户端连接、校验数据、停止服务并卸载测试卷。两版均完成后，在内核源码目录执行 `git checkout "$orig_branch"`，确认 `git rev-parse HEAD` 与保存的 `$orig_head` 相同。收集两端的日志后，在工作目录运行 [summarize.sh](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/compound-write-reply/libsmb2/summarize.sh) 和 [check-trace.sh](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/compound-write-reply/libsmb2/check-trace.sh)。

```bash
bash summarize.sh && bash check-trace.sh
```

`summarize.sh` 校验每轮耗时至少为 10 秒，输出逐轮数据 `samples.csv` 和统计表 `summary.csv`。`check-trace.sh` 检查每组 10 次复合请求的调用顺序、POSIX 响应次数、响应缓冲区申请量和服务端计数。
