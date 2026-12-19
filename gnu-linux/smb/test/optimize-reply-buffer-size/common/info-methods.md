# 独立运行一个 CIFS 用例

| 用例入口 | Subject | 负载 |
| --- | --- | --- |
| [set-info](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/set-info/methods.md) | `cifs: use small request buffers for short SMB2 SET_INFO` | 已打开的读写句柄上执行 `ftruncate` |
| [query-info](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/query-info/methods.md) | `cifs: use small request buffers for short SMB2 QUERY_INFO` | 已打开的只读句柄上执行强制同步 `statx` |

请从上表对应的用例目录进入。短检查按第 1～3 节执行，使用已有构建，两种挂载各运行 10 次，不计时。正式复测按第 1 节准备工作目录，跳到第 4 节。

## 1. 准备独立工作目录

分别为构建机、smb client 和 smb server 打开终端。确认各终端空闲，并用 `printf '%s@%s\n' "$(id -un)" "$(hostname)"` 核对身份。

在构建终端设置[路径变量](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/methods.md#路径变量)，再执行 [set-info 的准备命令](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/set-info/methods.md#准备本例)或 [query-info 的准备命令](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/query-info/methods.md#准备本例)。保留当前终端中的 `d` 变量，并将打印的 `guest` 路径用于两台虚拟机。用例目录中的 [prepare.sh](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/info-prepare.sh) 通过相对软链接复制本例的实际文件，工作副本可以独立运行。

短检查再执行以下命令，记录现有镜像、内核 notes 和模块摘要，复制已安装的 `cifs.ko`。不会切换源码或编译内核。要求 `CONFIG_CIFS=m`、`CONFIG_CIFS_STATS2=y`、`CONFIG_SMB_SERVER=m`。使用新工作目录可避免覆盖已保存的构建和运行记录。

```bash
bash "$d/record-build.sh" smoke
```

## 2. 启动客户端与服务端

若旧虚拟机仍在运行，先确认当前终端位于空闲的测试虚拟机内，再执行 `poweroff`。退出后核对宿主机身份。正式对照时固定两台 QEMU 的 CPU 范围，例如在下列两条 `bash start.sh` 前分别加 `taskset -c 16-19` 和 `taskset -c 20-23`。

在各自的终端中，将 `SMB_CLIENT_VM_DIR` 和 `SMB_SERVER_VM_DIR` 分别设为 smb client 和 smb server 的虚拟机启动目录。每个终端只执行对应的命令。

```bash
# smb client
cd "$SMB_CLIENT_VM_DIR" && bash start.sh
# smb server
cd "$SMB_SERVER_VM_DIR" && bash start.sh
```

登录后两端均执行，输入第 1 节打印的 `guest` 路径。工作目录来自 9p，共享卷独立于被测 CIFS。客户端需有 GCC、util-linux、cifs-utils、awk、hyperfine 和 jq。

```bash
printf '%s@%s\n' "$(id -un)" "$(hostname)"
uname -r
ip -br -4 addr show dev ens2
sha256sum /sys/kernel/notes
read -r -p 'guest=' guest
cd "$guest" && source ./case.conf
set -o pipefail
```

smb server 检查 `lsblk -f`、`systemctl is-active ksmbd`、`/usr/local/etc/ksmbd/ksmbd.conf`。确认下列专用 ext4 卷空闲、服务未启动、`[test]` 指向 `/tmp/s_test`。直接挂载已有卷，保留盘上数据。

```bash
# smb server
mkdir /tmp/s_test &&
mount -t ext4 -U 159fd87e-6ac3-4d44-b803-3345f43a6f15 /tmp/s_test &&
systemctl start ksmbd && systemctl is-active ksmbd

# smb client，ip 使用 smb server 的实际地址，确认 /mnt 和 CIFS 客户端空闲
ip=192.168.53.107
mountpoint /mnt
findmnt -t cifs,smb3
read -rs -p 'SMB password ' PASSWD
echo
export PASSWD
```

## 3. 只检查脚本和清理

按下列顺序运行。每步确认成功后继续。两次挂载前后分别检查来源、实际协商选项、目标命令数、失败与重连。短检查应看到 `PASS smoke set` 或 `PASS smoke query`。每个 `sample` 行的第 5 列为 `-`，表示未计时。

```bash
# smb server
bash server.sh create | tee results/smoke-create.log

# smb client
bash client.sh "$ip" smoke | tee results/smoke-client.log
mountpoint /mnt    # 应已卸载
unset PASSWD

# smb server，无连接后检查 5 字节 hello 并仅删除本例文件
bash server.sh check | tee results/smoke-check.log
bash server.sh cleanup | tee results/smoke-cleanup.log
```

停止服务时，在 smb server 执行下列命令。两端回到家目录后，仅在确认当前终端位于测试虚拟机内时执行 `poweroff`，等待退出。若还要短检查另一个用例，可保留两端和服务，换到另一个用例的新工作目录，重新设置客户端 `PASSWD` 并重复本节。

```bash
grep -E '^clients:[[:space:]]+0$' /proc/fs/ksmbd/server &&
systemctl stop ksmbd && umount /tmp/s_test && rmdir /tmp/s_test
```

## 4. 可选的单补丁复测

本节仅在需要性能数据时使用。第 1 节另建独立工作目录，跳过 `record-build.sh smoke`。在构建终端的 `$KERNEL_SRC` 目录中保存原分支和 HEAD，核对目标提交与父提交的关系。

```bash
source "$d/case.conf"
orig_branch=$(git symbolic-ref --short HEAD) &&
orig_head=$(git rev-parse HEAD) &&
test "$(git rev-parse --verify "$target^1")" = "$parent" &&
git diff --quiet && git diff --cached --quiet
tag=target
```

先用 `tag=target` 构建并完成两台虚拟机上的本版测试。拿到目标版日志、停止服务并关机后再改成 `tag=parent`，按相同流程运行。两版共用同一工作目录和文件。若出现已跟踪改动、切换或编译失败，保留现场，停止并尝试恢复原分支。

```bash
log="$d/results/$tag-compile.log"
git diff --quiet && git diff --cached --quiet &&
git checkout --detach "${!tag}" && (
    export LC_ALL=C LLVM=1
    make O=x86_64-build olddefconfig &&
    make O=x86_64-build -j"$(nproc)" bzImage modules &&
    make O=x86_64-build INSTALL_MOD_PATH="$PWD/x86_64-build/mod" modules_install
) > "$log" 2>&1
rc=$?
printf 'build_rc=%s\n' "$rc"
grep -Ei 'fail|error:|warning:|\*\*\*|^Kernel:|MODPOST|DEPMOD|configuration written|No change to' "$log"
bash "$d/record-build.sh" "$tag" "$log" "$rc"
```

构建成功后，将本次生成的内核和模块部署到两台测试机，按第 2 节重启两端。两端的 `tag` 与构建端一致，`op` 从 `case.conf` 读取。按顺序执行，每步核对退出状态。只在目标版创建一次测试文件。

```bash
# 两端
tag=target   # 第二次开机改为 parent
source ./case.conf

# smb server
if [[ $tag == target ]]; then bash server.sh create > results/target-create.log; fi
bash server.sh check > "results/$tag-start.log"
# smb client
bash client.sh "$ip" "$tag" control > "results/$tag-$op-control.log"
# smb server
bash server.sh check > "results/$tag-$op-preboot.log"
# smb client
bash client.sh "$ip" "$tag" boot > "results/$tag-$op-boot.log"
# smb server
bash server.sh check > "results/$tag-$op-postboot.log"
```

每种挂载预热一轮、正式计时一轮。每轮在 vCPU 1 上执行 180,000 次操作，含预热都要超过 10 秒。如果太快，在两版开测前统一增大本例 `case.conf` 里的 `iterations`，使用偶数并重新测完整组。每轮的程序启动、请求往返和返回值检查计入耗时，文件准备、挂载、打开、检查计数及卸载在计时外。客户端 `sample` 行从第 6 列起依次是 SetInfos、QueryInfos、Creates、Closes、Flushes、其他命令合计（含前三种非目标命令）、失败、重连、Large、Small、SMBs 的增量。

**测完目标提交后**保留 `name` 和共享文件，按第 3 节停止服务并关机。**测完父提交后**可直接在构建终端执行 `python3 -B "$d/summarize.py" --boot-only`，输出 `results/boot-*.tsv`。如需交替加载模块，保持两台机器和服务运行，在专用客户端执行以下流程。

```bash
# smb server
bash server.sh check > "results/parent-$op-prepair.log"
# smb client
bash paired.sh "$ip" | tee "results/order-$op.log"
# smb server，确认客户端输出 finished 后执行
bash server.sh check > "results/parent-$op-postpair.log"
```

[paired.sh](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/info-paired.sh) 每次完整卸载、加载客户端模块，复核 Build ID，固定先测 `nounix` 再测 `posix`。第 0 对预热，正式 6 对轮流先测目标提交和父提交。结束后在 smb client 确认已卸载并执行 `unset PASSWD`，smb server 执行 `bash server.sh cleanup | tee results/cleanup.log`，再按第 3 节停止服务和关机。

在构建终端执行下列命令。未做交替测试时，汇总命令加 `--boot-only`。用 Python 3.10 或以上版本。正值表示节省，百分比以父提交为基线。单补丁工作目录只读取本例的两版日志。要复算历史数据，在 `set-info/` 或 `query-info/` 目录执行 `python3 -B summarize.py --history`，从本例的 `results/history/` 读取日志。

```bash
python3 -B "$d/summarize.py"
git diff --quiet && git diff --cached --quiet &&
git checkout "$orig_branch" &&
test "$(git branch --show-current)" = "$orig_branch" &&
test "$(git rev-parse HEAD)" = "$orig_head"
```

切回分支仅恢复源码。确认不再需要工作副本后，可以删除本次工作目录内的临时模块，保留日志和源码以便复算。
