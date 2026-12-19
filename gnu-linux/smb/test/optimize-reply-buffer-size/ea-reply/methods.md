# 复测 ksmbd 扩展属性查询耗时

用两台 Fedora x86_64 虚拟机。smb client 使用 Linux CIFS，smb server 运行 ksmbd。第 1 节的命令会在测试目录旁新建工作目录并复制脚本。确保构建机和两台虚拟机都能访问该目录，且目录位于被测 SMB 共享之外。两台虚拟机以 root 在该目录中执行命令。

依赖 Bash、attr、cifs-utils、util-linux、coreutils、awk、jq 和 hyperfine。汇总用 Python 3。计时外核验用 tracefs、函数跟踪、kmem 和系统调用事件。两版使用相同的虚拟机启动参数、网络、内核配置、客户端工具、服务配置与数据。目标版先测，父提交后测。

## 1. 编译并启动

在构建终端按[路径变量](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/methods.md#路径变量)说明设置 `KERNEL_SRC` 和 `SMB_TEST_DIR`，确认当前内核分支包含该补丁。以下命令记录原分支和 HEAD，按 Subject 查找目标提交并解析父提交。`sed` 只更新 `verify.sh` 副本中的预期版本。

```bash
src="$SMB_TEST_DIR/optimization/ea-reply" &&
work=$(mktemp -d "$src/../ea-run.XXXXXX") &&
out="$work/results" &&
mkdir "$out" &&
cp "$src"/*.sh "$work/" &&
echo "work=$work" &&
cd "$KERNEL_SRC" &&
orig_branch=$(git symbolic-ref --short HEAD) &&
orig_head=$(git rev-parse HEAD) &&
subject='smb/server: bound extended attribute replies by OutputBufferLength' &&
target=$(git log -1 --format=%H --fixed-strings --grep="$subject" HEAD) &&
test -n "$target" && test "$(git show -s --format=%s "$target")" = "$subject" &&
parent=$(git rev-parse --verify "$target^1") &&
git diff --quiet && git diff --cached --quiet &&
sed -i "s/^expected=.*/expected=($target $parent)/" "$work/verify.sh" &&
git checkout --detach "$target" &&
v=target
```

两版使用相同的内核配置和工具链。先设 `v=target`，切换父提交后改为 `v=parent`。构建失败时停止测试。

```bash
log=$(mktemp)
(
    export LC_ALL=C LLVM=1
    make O=x86_64-build olddefconfig &&
    make O=x86_64-build -j"$(nproc)" bzImage modules &&
    make O=x86_64-build INSTALL_MOD_PATH="$PWD/x86_64-build/mod" modules_install
) > "$log" 2>&1
rc=$?
{
    git rev-parse HEAD
    printf 'build_rc=%s\n' "$rc"
    grep -Ei 'fail!|error:|\*\*\*|warning:|^Kernel:|ksmbd.ko|DEPMOD|configuration written|No change to|^real' "$log"
    grep CONFIG_KASAN x86_64-build/.config
    sha256sum x86_64-build/{.config,arch/x86/boot/bzImage,mod/lib/modules/*/kernel/fs/smb/{client/cifs,server/ksmbd}.ko}
    for f in x86_64-build/{vmlinux,fs/smb/{client/cifs,server/ksmbd}.ko}; do
        echo "$f"
        readelf -n "$f" | grep 'Build ID'
    done
    note_file=$(mktemp) &&
    objcopy -O binary -j .notes x86_64-build/vmlinux "$note_file" &&
    sha256sum < "$note_file" | sed 's/  -$/  vmlinux.notes/' &&
    rm -- "$note_file"
} | tee "$out/$v-build.log"
```

每次编译通过后，将内核和模块部署到两台虚拟机。分别进入 smb client 和 smb server 的虚拟机启动目录，运行 `bash start.sh`。用构建时提取的 vmlinux .notes 摘要核对两台机器的 `/sys/kernel/notes`。确认登录的系统、`uname -r`、启动 ID 和地址，检查运行时模块 Build ID 与本次构建一致。两版内核版本字符串相同，单看 `uname -r` 无法区分。

## 2. 固定服务端和数据

两台虚拟机都设 `v=target` 和 `set -o pipefail`。父提交改成 `v=parent`。在 smb server 上确认 ksmbd 未运行、`[test]` 指向 `/tmp/s_test`，用 `lsblk -f` 核实已有测试盘。挂载同一个 ext4 卷，不重新格式化。保持 `/usr/local/etc/ksmbd/ksmbd.conf` 不变。

```bash
uuid=159fd87e-6ac3-4d44-b803-3345f43a6f15
mkdir /tmp/s_test &&
mount -t ext4 -U "$uuid" /tmp/s_test &&
systemctl start ksmbd &&
systemctl is-active ksmbd
ip -4 -br addr show dev ens2
```

用 [server.sh](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/ea-reply/server.sh) 只创建一次测试树。首次准备数据时运行 `bash server.sh create`。它把随机目录名写入工作目录的 `name`，在被测共享下创建两棵树。每棵树包括一个目录和 1,999 个空文件。`plain` 下无用户扩展属性，`attr` 下每个对象均有且仅有 `user.bench="abc"`。本次在预检阶段完成创建，正式测试前重新启动了两台虚拟机。

正式测试时两版都执行如下命令。脚本检查卷、文件数、大小和属性，打印文件相对路径与 inode 号组成的清单摘要。父提交不再创建或写入文件。确认无其他客户端和请求后再开始。

```bash
bash server.sh reuse | tee "results/$v-verify.log" &&
cat /proc/fs/ksmbd/server > "results/$v.before" &&
grep -E '^clients:[[:space:]]+0$' "results/$v.before"
```

## 3. 客户端计时

smb client 上检查 `/mnt` 空闲且无其他 CIFS 工作负载。使用 smb server 的实际 IP。密码通过环境变量传给 mount.cifs。

```bash
server=192.168.53.107
read -rs -p 'SMB password ' PASSWD
echo
export PASSWD
bash client.sh "$server" bench > "results/$v-bench.log" 2>&1
echo "bench_rc=$?"
tail -3 "results/$v-bench.log"
mountpoint /mnt
```

[client.sh](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/ea-reply/client.sh) 先挂载 `nounix`，卸载后再挂载 `posix`。每次都检查 `findmnt` 的来源、类型与实际选项。每种挂载依次测 `plain` 和 `attr`。如下为单轮的核心操作，已包含在脚本中，无需另跑。

```bash
# 挂载选项为 username=root,vers=3.1.1,$mode,actimeo=3600,nohandlecache,closetimeo=0
tmp=$(mktemp -d /dev/shm/ea.XXXXXX)
(
    cd "/mnt/$(cat name)" || exit 1
    # plain 扫 56 遍。测 attr 时改成 cmd=$(printf ' attr%.0s' {1..14})
    cmd=$(printf ' plain%.0s' {1..56})
    env -u PASSWD hyperfine --shell=none --runs 1 --style none \
        --output "$tmp/out" --export-json "$tmp/run.json" "getfattr -R -d$cmd"
)
rm -- "$tmp/out" "$tmp/run.json"
rmdir "$tmp"
```

- 每轮只启动一个 getfattr 进程，用重复的路径参数控制扫描次数。第 0 轮完整预热，第 1～5 轮统计。耗时包括进程启动、遍历、SMB 往返和向客户端 tmpfs 写出结果。准备数据、挂载、读取计数、校验结果及跟踪都在计时外。
- `actimeo=3600` 避免两版因运行时长不同而触发不同次数的普通属性重验。每轮前后读 `/proc/fs/cifs/Stats`，取增量核验实际请求量。`plain` 输出必须为空，`attr` 每轮须返回 28,000 组正确的路径和属性值。任何错误、重连或耗时不超过 10 秒均中止。若环境更快，须同步增加两版对应的扫描次数与脚本中的预期计数，整组重测。
- 预检用短扫描确定工作量。正式轮两版都以固定次数运行，不能按时间停止工作负载。不同目录树的遍历量和输出量不同，只在挂载方式与目录树均相同的两版之间计算差值。

计时完成后在 smb server 运行 `cat /proc/fs/ksmbd/server > "results/$v.after"`。此快照覆盖预热、正式轮、挂载与卸载。确认 smb client 的日志结尾为 `complete bench` 且已卸载，再进入下步。

## 4. 计时外跟踪与对照

先在 smb client 执行下列命令。脚本会重新挂载两种模式，并在每次挂载后等待输入。

```bash
bash client.sh "$server" trace 2>&1 | tee "results/$v-trace-client.log"
```

看到 `READY nounix` 时，在 smb server 执行下列命令。看到 `TRACING` 后在 smb client 按回车，等到 `DONE nounix` 后在 smb server 按回车。服务端退出跟踪后在 smb client 再按回车。看到 `READY posix` 时将 `mode` 改为 `posix`，重复操作。

```bash
mode=nounix
bash trace-server.sh 2>&1 | tee "results/$v-$mode-trace.log"
```

[trace-client.sh](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/ea-reply/trace-client.sh) 对每棵树中的 4 个文件执行 `getfattr -d`，记录列举属性与读取属性的系统调用次数。[trace-server.sh](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/ea-reply/trace-server.sh) 建立独立的 tracefs 实例，记录 ksmbd 函数调用和 `kmem:kmalloc` 事件。用 [check-trace.sh](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/ea-reply/check-trace.sh) 按工作线程核对 `smb2_allocate_rsp_buf → bytes_req → smb2_open → smb2_query_info → smb2_get_ea → smb2_close`，排除普通路径查询。

另做一次只挂载、卸载的对照，核实 ksmbd 状态计数。按下列顺序在对应虚拟机执行。

```bash
# smb server
cat /proc/fs/ksmbd/server > "results/$v-ctrl.before"
# smb client
bash client.sh "$server" control > "results/$v-control.log" 2>&1
unset PASSWD
mountpoint /mnt
# smb server
cat /proc/fs/ksmbd/server > "results/$v-ctrl.after"
```

## 5. 更换内核、清理及复算

在 smb server 确认客户端已断开。目标版保留测试树和 `name`，父提交完成全部测试后才删除本次创建的数据。两版均停止服务并卸载测试卷。

```bash
if [[ $v == parent ]]; then
    bash server.sh cleanup && rm -- name
fi
grep -Eq '^clients:[[:space:]]+0$' /proc/fs/ksmbd/server &&
systemctl stop ksmbd &&
umount /tmp/s_test &&
rmdir /tmp/s_test
```

完成目标版后在原构建终端执行 `git diff --quiet && git diff --cached --quiet && git checkout --detach "$parent" && v=parent`，用相同命令编译并部署。重启两台虚拟机，复用相同的数据盘与工作目录，重复第 2～5 步。

两版完成后，在原构建终端运行以下命令。复算历史日志时，使用原脚本和对应的日志，无需启动虚拟机。先核对构建、实际挂载及数据，再检查跟踪和逐轮计数。汇总按第 1～5 轮计算每组中位数和均值，差值为父提交减目标版，百分比为差值除以父提交乘 100。

```bash
(
    cd "$work/results" &&
    bash ../verify.sh &&
    bash ../check-trace.sh &&
    bash ../summarize.sh
)
```

比较完成后在原构建终端恢复分支。此操作保留父提交构建产物。

```bash
git checkout "$orig_branch" &&
test "$(git branch --show-current)" = "$orig_branch" &&
test "$(git rev-parse HEAD)" = "$orig_head"
```
