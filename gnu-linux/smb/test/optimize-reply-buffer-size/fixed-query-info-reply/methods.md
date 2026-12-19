# 复测定长 QUERY_INFO 的耗时

使用两台 x86-64 Fedora QEMU 虚拟机，smb client 运行 Linux CIFS，smb server 运行 ksmbd。先测目标提交，再测父提交。每版先挂载 `nounix`，再挂载 `posix`。每次挂载依次测容量和文件基本属性。每组完整预热 1 轮、正式计时 5 轮，每轮串行查询同一文件 120,000 次。

## 1. 准备工作目录和内核

下列命令在测试目录旁新建工作目录，复制脚本和查询程序，按 Subject 定位目标提交并解析父提交。`sed` 只更新 `summarize.py` 副本中的预期版本。确保构建机和两台虚拟机都能访问该目录，且目录位于被测 SMB 共享之外。需要 Bash、GCC、cifs-utils、util-linux、coreutils、awk、hyperfine、jq、Python 3 和支持函数跟踪及 kmem 事件的 tracefs。

在构建终端按[路径变量](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/methods.md#路径变量)说明设置 `KERNEL_SRC` 和 `SMB_TEST_DIR`，确认当前内核分支包含该补丁。确认 Git 检查与切换成功后继续。

```bash
src="$SMB_TEST_DIR/optimization/fixed-query-info-reply" &&
work=$(mktemp -d "$src/../fixed-query-run.XXXXXX") &&
mkdir "$work/results" &&
cp "$src"/*.sh "$src"/query.c "$src"/summarize.py "$work/" &&
echo "work=$work" &&
cd "$KERNEL_SRC" &&
orig_branch=$(git symbolic-ref --short HEAD) &&
orig_head=$(git rev-parse HEAD) &&
subject='smb/server: bound compound replies for fixed-size QUERY_INFO classes' &&
target=$(git log -1 --format=%H --fixed-strings --grep="$subject" HEAD) &&
test -n "$target" && test "$(git show -s --format=%s "$target")" = "$subject" &&
parent=$(git rev-parse --verify "$target^1") &&
git diff --quiet && git diff --cached --quiet &&
git diff --stat "$parent" "$target" &&
sed -E -i -e "s/(\"target\": \")[0-9a-f]{40}/\1$target/" \
          -e "s/(\"parent\": \")[0-9a-f]{40}/\1$parent/" "$work/summarize.py" &&
git checkout --detach "$target" &&
v=target
```

两版使用相同的内核配置和工具链，分别保存构建摘要。构建失败时停止测试。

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
    git diff --stat "$parent" "$target"
    printf 'build_rc=%s\n' "$rc"
    grep -Ei 'fail!|error:|\*\*\*|warning:|^Kernel:|ksmbd\.ko|DEPMOD|configuration written|No change to|^real|MODPOST' "$log"
    grep CONFIG_KASAN x86_64-build/.config
    sha256sum x86_64-build/{.config,arch/x86/boot/bzImage,mod/lib/modules/*/kernel/fs/smb/{client/cifs,server/ksmbd}.ko}
    for f in x86_64-build/{vmlinux,fs/smb/{client/cifs,server/ksmbd}.ko}; do
        echo "$f"
        readelf -n "$f" | grep 'Build ID'
    done
    note=$(mktemp) &&
    objcopy -O binary -j .notes x86_64-build/vmlinux "$note" &&
    sha256sum < "$note" | sed 's/  -$/  vmlinux.notes/' &&
    rm -- "$note"
} | tee "$work/results/$v-build.log"
```

编译通过后，将内核和模块部署到两台虚拟机。在两个终端分别进入 smb client 和 smb server 的虚拟机启动目录，执行 `bash start.sh`。两台虚拟机都以 root 登录，核实地址、版本与内核 notes。两次构建的版本字符串相同，还要核实已加载模块的 Build ID。

```bash
# 两台虚拟机都执行，父提交改为 v=parent
v=target
set -o pipefail
read -r -p 'work=' work
cd "$work" && uname -r && ip -4 -br addr show dev ens2 && sha256sum /sys/kernel/notes
```

## 2. 固定服务端与数据

在 smb server 上用 `lsblk -f` 检查原有 ext4 测试卷，确认没有挂载、ksmbd 未运行，且 `/usr/local/etc/ksmbd/ksmbd.conf` 的 `[test]` 共享指向 `/tmp/s_test`。这里使用实测的测试盘 UUID。不要重新格式化。两版都未改配置。

```bash
uuid=159fd87e-6ac3-4d44-b803-3345f43a6f15
mkdir /tmp/s_test &&
mount -t ext4 -U "$uuid" /tmp/s_test &&
systemctl start ksmbd &&
systemctl is-active ksmbd
```

仅首次准备时执行 `bash server.sh create | tee results/target-prepare.log`。它用 mktemp 创建一个空文件，将随机文件名保存到工作目录的 `name`。本次在正式启动前完成了准备和工作量预检，随后重启了两台虚拟机。预检数据不参与统计。复用同一文件，保留 inode、时间和文件系统可用空间。测试期间不向该卷写入其他数据。

两版正式测试前均在 smb server 执行下列命令，要求 `clients` 为 0。

```bash
bash server.sh reuse | tee "results/$v-verify.log" &&
cat /proc/fs/ksmbd/server > "results/$v-ctrl.before"
```

## 3. 检查两种挂载，再计时

在 smb client 确认 `/mnt` 空闲、无其他 CIFS 挂载。使用 smb server 的实际地址。密码由 mount.cifs 读取，计时进程不继承密码。

```bash
# smb client
server=192.168.53.107
read -rs -p 'SMB password ' PASSWD
echo
export PASSWD
bash client.sh "$server" control > "results/$v-control.log" 2>&1 &&
tail -1 "results/$v-control.log"
```

看到 `complete control` 后，确认两种挂载和返回数据正确。对照按同一顺序挂载、打开文件，每种查询只执行一次，然后关闭文件并卸载。对照用于区分挂载等固定开销和批量查询的状态计数。

```bash
# smb server
cat /proc/fs/ksmbd/server > "results/$v-ctrl.after"
cat /proc/fs/ksmbd/server > "results/$v.before"

# smb client
bash client.sh "$server" bench > "results/$v-bench.log" 2>&1 &&
tail -3 "results/$v-bench.log"
mountpoint /mnt

# 仅在 smb client 已显示 complete bench 并卸载后，在 smb server 执行
cat /proc/fs/ksmbd/server > "results/$v.after"
```

[client.sh](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/fixed-query-info-reply/client.sh) 核对实际挂载参数，将测试文件只读打开为文件描述符 9，保持到本次挂载的全部轮次结束。脚本在客户端临时目录中编译 [query.c](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/fixed-query-info-reply/query.c)，逐轮执行与以下命令等价的操作。每轮只启动一个查询进程。

```bash
# 已在临时目录编译 query，且文件描述符 9 已打开
env -u PASSWD hyperfine --shell=none --runs 1 --style none \
    --output ./out --export-json run.json "./query fullsize 120000"
# 文件基本属性用 ./query basic 120000
```

- 两种查询都走 `fs/smb/client/smb2ops.c` 的 `smb2_ioctl_query_info()`，以 `PASSTHRU_QUERY_INFO` 发送三条命令组成的复合请求。每次为返回内容提供 64 字节空间，将实际返回长度与期望值比较，并逐字节核对本轮所有返回值。容量查询使用 InfoType 2、Class 7，期望 32 字节。文件基本属性使用 InfoType 1、Class 4，期望 40 字节。
- 计时包含进程启动、循环、系统调用、完整 SMB 往返、逐次校验和每轮一行输出。挂载、编译、打开本地文件描述符、读取统计和服务端跟踪均在计时外。用 `/proc/fs/cifs/Stats` 核对每轮的三类请求各增加 120,000 次，失败和重连增量为 0。
- 包含预热在内的每一轮均须超过 10 秒。若在更快的机器上无法达标，同步增大 `client.sh` 的 `count` 和 `summarize.py` 的 `N`，重新跑两版全套测试。不要按秒数动态停止，也不要只重跑较快的轮次。

## 4. 计时外核验分配量

先在 smb client 执行以下命令。脚本会重新挂载并打开同一个文件。

```bash
bash client.sh "$server" trace 2>&1 | tee "results/$v-trace-client.log"
unset PASSWD
```

看到 `READY nounix` 后，在 smb server 执行以下命令。

```bash
mode=nounix
bash trace-server.sh 2>&1 | tee "results/$v-$mode-trace.log"
```

1. 看到 `TRACING` 后在 smb client 按回车。客户端依次发出 10 次容量查询和 10 次文件基本属性查询。
2. 看到 `DONE nounix` 后在 smb server 按回车。等待跟踪脚本结束，再在 smb client 按回车。
3. 看到 `READY posix` 时，在 smb server 将 `mode` 改为 `posix` 并重复上述流程。最终确认 smb client 已显示 `complete trace` 且 `/mnt` 已卸载。

[trace-server.sh](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/fixed-query-info-reply/trace-server.sh) 仅在独立 tracefs 实例中启用函数跟踪与 `kmem:kmalloc` 事件。检查每次分配及后续三条命令都落在同一工作线程上，后十次还须进入 `get_file_basic_info()`。跟踪窗口不含挂载和本地文件描述符的打开与关闭。

## 5. 切换到父提交、清理和复算

在 smb server 确认无其他连接。目标版结束时保留测试文件和 `name`。父提交全部完成，核对数据无误后才清理它们。两版都停止服务并卸载测试卷。

```bash
if [[ $v == parent ]]; then
    bash server.sh cleanup | tee results/cleanup.log
fi
grep -E '^clients:[[:space:]]+0$' /proc/fs/ksmbd/server &&
systemctl stop ksmbd &&
umount /tmp/s_test &&
rmdir /tmp/s_test
```

确认两个终端都在测试虚拟机内后分别关机。拿到目标版结果后，在原构建终端切换到父提交。

```bash
git diff --quiet && git diff --cached --quiet &&
git checkout --detach "$parent" &&
v=parent
```

按步骤 1 的同一方法编译并检查父提交。重新启动相同的两台虚拟机，设 `v=parent`，重复步骤 2～5。父提交只复用文件。

在原构建终端执行以下命令。复算历史日志时，使用原脚本和对应的日志。脚本核验构建和运行中的模块、挂载选项、测试文件、逐轮返回值、CIFS 计数、服务端计数及跟踪结果。服务端附加计数和文件属性预期值来自本次环境，其他环境须先检查对照日志。

```bash
set -o pipefail
(cd "$work/results" && python3 ../summarize.py | tee verification.log)
```

`samples.tsv` 中第 0 轮为预热，第 1～5 轮参与统计。仅在挂载方式和查询类别均相同的组合内比较。节省秒数为父提交减目标版，降幅为节省秒数除以父提交耗时再乘 100%。

完成对比后，在原构建终端恢复分支。构建产物仍对应父提交。

```bash
git checkout "$orig_branch" &&
test "$(git branch --show-current)" = "$orig_branch" &&
test "$(git rev-parse HEAD)" = "$orig_head"
```
