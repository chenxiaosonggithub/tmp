# 复测步骤

本用例在同一条 SMB 3.1.1 连接中逐次发送相关联的 `CREATE + WRITE + CLOSE`。三条命令合成一个请求，收到三个成功响应并确认写入 1,024 字节后，才发送下一组。一次普通的 `write(2)` 或 `dd` 无法保证命中这个分支。Samba 自带的 `smb2.compound.create-write-close` 用于功能检查，另用 [client.c](client.c) 循环同类请求，避免反复启动进程、协商和登录。

## 1. 构建和重启

在 `kernel-for-ai` 的干净工作树上记录原分支、HEAD，先编译目标版。完整跑完以下步骤并清理后，再切到第一父提交编译，重复相同步骤。

```bash
orig_branch=$(git symbolic-ref --short HEAD) &&
orig_head=$(git rev-parse HEAD) &&
target=4b0f5654ccce7984db364f9ff0687a0d4329cf16 &&
parent=$(git rev-parse "$target^1") &&
git diff --quiet && git diff --cached --quiet &&
git checkout --detach "$target" &&
bash ../x86_64-build.sh all
```

完成目标版的第 2 至第 6 步后，再执行以下命令。

```bash
git checkout --detach "$parent" && bash ../x86_64-build.sh all
```

每次检查 `olddefconfig`、`bzImage`、`modules` 和 `modules_install` 均成功，记录 `readelf -n x86_64-build/fs/smb/server/ksmbd.ko | grep 'Build ID'`。重启 qemu99 和 qemu98，分别核对 `uname -r`、`cat /proc/sys/kernel/random/boot_id`。两版都显示 `7.4.0-rc6+`，还需在服务启动后核对实际加载的模块。

两台虚拟机均在包含本目录脚本的工作目录内以 root 执行。每台都设置 `v=target` 和 `set -o pipefail`，第二次重启后改用 `v=parent`。两轮使用同一份 ksmbd 配置、测试卷和客户端。下文所用 IP、卷 UUID 是此次环境的值。

## 2. qemu98 服务端

确认 ksmbd 初始为停止状态，`[test]` 是专用的可写共享，路径为 `/tmp/s_test`。按 UUID 挂载已有 ext4 卷。不要运行含 `mkfs` 的初始化脚本。Samba 功能用例会删除共享根目录下的 `compound_create_write_close.dat`，须先确认共享为空或仅含 `lost+found`。

```bash
uuid=159fd87e-6ac3-4d44-b803-3345f43a6f15
mkdir -p /tmp/s_test &&
! mountpoint -q /tmp/s_test &&
mount -t ext4 -U "$uuid" /tmp/s_test &&
findmnt -rn -M /tmp/s_test -o SOURCE,UUID,FSTYPE &&
ls -A /tmp/s_test

sha256sum /usr/local/etc/ksmbd/ksmbd.conf "$(modinfo -n ksmbd)"
systemctl start ksmbd && systemctl is-active ksmbd
od -An -tx1 -j16 /sys/module/ksmbd/notes/.note.gnu.build-id | tr -d ' \n'
echo
stats() {
    grep -E '^(clients|SMB2_(CREATE|WRITE|CLOSE)|success|error|other):' /proc/fs/ksmbd/server
}
```

## 3. qemu99 客户端

需 GCC、krb5-devel、cifs-utils、smbtorture 和 libsmb2 的头文件及静态库。此次使用 Ubuntu amd64 的 `libsmb2-dev 6.2+dfsg-3`。在 Ubuntu 上执行以下命令，把 `deps` 连同本目录提供给虚拟机。静态链接是因为该包的动态库没有导出 `smb2_cmd_write_async`。

```bash
mkdir -p deps
(cd deps && apt-get download libsmb2-dev=6.2+dfsg-3 &&
    dpkg-deb -x libsmb2-dev_6.2+dfsg-3_amd64.deb .)
```

在 qemu99 运行以下命令。先用内核 CIFS 挂载检查共享，随后卸载，功能用例和计时程序都直接访问共享。

```bash
server=192.168.53.107
read -rs -p 'SMB password ' PASSWD
echo
export PASSWD
! mountpoint -q /mnt &&
mount -t cifs "//$server/test" /mnt -o username=root,vers=3.1.1,nounix,nohandlecache &&
findmnt -rn -M /mnt -t cifs -o SOURCE,TARGET,OPTIONS &&
ls -A /mnt &&
test ! -e /mnt/compound_create_write_close.dat &&
test ! -L /mnt/compound_create_write_close.dat &&
umount /mnt &&
smbtorture "//$server/test" -Uroot --option='client min protocol=SMB3_11' \
    --option='client max protocol=SMB3_11' smb2.compound.create-write-close
```

确认输出 `success: create-write-close`。每次在客户端先编译并试跑，检查两次使用的程序 SHA-256 相同。试跑只验证 2,001 次复合请求的响应，不计时。

```bash
bash build.sh deps/usr | tee "$v-cc.log" &&
./client "$server" pilot 2>&1 | tee "$v-pilot.log"
```

## 4. 正式计时与计数

1. 服务端执行 `stats | tee "$v.before"`，确认没有其他客户端。
2. 客户端执行以下命令，退出码应为 0，末行应显示 `verified 1320001 CREATE+WRITE(1024)+CLOSE including setup`。
3. 服务端执行 `stats | tee "$v.after"`，核对三个命令的增量各为 1,320,001。

```bash
./client "$server" bench 2>&1 | tee "$v-client.log"
```

客户端先用 `FILE_CREATE` 独占新建测试文件并写一次，避免覆盖已有文件。随后用 `FILE_OPEN_IF` 打开同一文件，在偏移 0 处写入 1,024 个 `W` 并关闭。两版每轮固定执行 120,000 次，预热 1 轮后连续测 10 轮。每轮用 `CLOCK_MONOTONIC` 记录组包、请求往返、服务端处理和客户端校验的总耗时。进程启动、连接、首次创建、输出、断连和跟踪均在计时之外。预热记录为 `warmup 0 请求数 纳秒数`，正式轮次记录为 `sample 轮次 请求数 纳秒数`。

每轮至少 10 秒。汇总脚本逐条检查两版的 2 个预热值和 20 个正式样本。任一值低于 10,000,000,000 ns，脚本就会报错并停止。此时应统一调大 `client.c` 中 `bench` 的 `n` 和 `summarize.py` 中的 `OPS`，重新编译并重测两版，保留原始日志。两版的工作量始终相同。

## 5. 计时外核对申请大小

客户端执行 `./client "$server" trace`。出现 `READY` 后，在服务端执行 `bash trace.sh | tee "$v-trace.log"`。服务端显示 `Tracing` 后在客户端按回车。客户端显示 `DONE` 后先在服务端按回车，等脚本退出再在客户端按回车。最后在客户端执行 `unset PASSWD`。

[trace.sh](trace.sh) 只在独立 tracefs 实例中记录 `kmem:kmalloc`，按 `smb2_allocate_rsp_buf` 调用点汇总 `bytes_req >= 1000` 的事件。只覆盖 10 次复合请求，检查各命令计数增加 10，成功数增加 30，错误数不变。

如果需要复核服务端连接阶段的计数，在取消 `PASSWD` 前，另做一次只连接和断开的对照。服务端在这条命令前后各执行一次 `stats`。该程序在首次文件操作前断开，编译和执行均在正式计时之外。

```bash
sed '/^[[:space:]]*compound(ctx, path, 1);/i\
    if (smb2_disconnect_share(ctx)) return 1;\
    smb2_destroy_context(ctx);\
    return 0;' client.c |
    gcc -O2 -Wall -Wextra -Werror -Ideps/usr/include -x c - -x none \
        deps/usr/lib/x86_64-linux-gnu/libsmb2.a -lgssapi_krb5 -lkrb5 -o connect-only &&
./connect-only "$server" pilot
```

## 6. 清理与对比

每个版本完成计时和跟踪后，在服务端执行 `bash cleanup.sh`。脚本检查无客户端连接、逐字节校验三个测试文件，停止 ksmbd，仅删除本用例的三个文件并卸载测试卷。

两个版本完成后，把两份 `*-client.log` 放在同一目录，进入该目录运行 `python3 /path/to/compound-write-reply/summarize.py`。汇总脚本排除预热，按原始纳秒计算中位数、均值、差值及相对父提交的变化。可用 `(cd results && python3 ../summarize.py)` 复算本次数据。

对比后在原构建终端恢复源码。最后的构建产物仍对应父提交。

```bash
git checkout "$orig_branch" &&
test "$(git branch --show-current)" = "$orig_branch" &&
test "$(git rev-parse HEAD)" = "$orig_head"
```
