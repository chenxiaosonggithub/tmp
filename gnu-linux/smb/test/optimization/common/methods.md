# 在两台 Fedora QEMU 上复测单个 SMB 补丁

[补丁目录](README.md)中的每个 `methods.md` 都给出了自己的 `src`、请求和校验条件。从中选一项，按下面的步骤运行。只检查脚本用 `smoke`，不会切换提交、重编内核或计时。正式对照才依次使用 `target` 和 `parent`。

## 环境和工作目录

在三个独立终端分别执行 `bash ~/ssh-from-ai.sh 1`（ai-build）、`bash ~/ssh-from-ai.sh 2`（smb client）、`bash ~/ssh-from-ai.sh 3`（smb server）。先确认终端空闲，并用 `printf '%s@%s\n' "$(id -un)" "$(hostname)"` 核对身份。编译终端应为 `chenxiaosong@workspace-fedora`，两台 QEMU 终端在 Docker 中应为 `root@workspace-fedora`，在虚拟机中为 `root@gnu`。只在确认是虚拟机时执行 `poweroff`，退出后核对 Docker 身份。更换镜像之前先关掉两台旧虚拟机。

在 ai-build 终端执行本例 `methods.md` 中的准备命令，得到 `d` 和客机可见的路径。以下是第 01 项的示例，准备命令只执行一次。

```bash
cd /home/chenxiaosong/code/kernel-for-ai
src=/home/chenxiaosong/code/tmp/gnu-linux/smb/test/optimization/short-name-reply
work=$(mktemp -d "$PWD/x86_64-build/smb.XXXXXXXX") && d="$work/case"
bash "$src/prepare.sh" "$d" && echo "/tmp/9p/${work##*/}/case"
```

[prepare.sh](prepare.sh) 将软链接解引用，复制该用例的源码、脚本、配置和[用例表](cases.tsv)。生成 Markdown 报告时，`report.py` 按固定的用例编号 `caseid` 在表中查找对应的 Subject。不要把旧的日志、模块或汇总表拷入工作目录。两台虚拟机均应能读写该目录。以下命令按终端分段执行，检查每步返回值，失败先排查，避免带着上轮的结果继续。

## 选择内核

**只检查脚本**时，在内核根目录使用现有的 `x86_64-build`。确认已有内核和已安装的模块与测试代码兼容。只有 04、06、08 和 13 需要编译专用 CIFS 测试模块。

```bash
bash "$d/record-build.sh" smoke
if [[ -f "$d/test-modules.sh" ]]; then bash "$d/test-modules.sh"; fi
```

**正式对照**使用另一个新工作目录。先保存当前分支和提交，再核对 [case.conf](../short-name-reply/case.conf) 中的目标提交与父提交的关系。以下变量来自所选补丁的工作目录。

```bash
orig_branch=$(git symbolic-ref --short HEAD) && orig_head=$(git rev-parse HEAD)
source "$d/case.conf"
test "$(git rev-parse --verify "$target^1")" = "$parent"
git diff --quiet && git diff --cached --quiet
tag=target
```

先构建并完成 `target` 的双机测试，关掉两台虚拟机后，将 `tag` 改为 `parent`，重复下面这个代码块和后面的双机流程。不要再次创建工作目录或重编专用测试模块。

```bash
ref=${!tag}
log="$d/results/$tag-compile.log"
git diff --quiet && git diff --cached --quiet &&
    git checkout --detach "$ref" &&
    bash ../x86_64-build.sh all > "$log" 2>&1
rc=$?
printf 'build_rc=%s\n' "$rc"
grep -Ei 'fail|error:|warning:|\*\*\*|^Kernel:|MODPOST|DEPMOD|configuration written|No change to' "$log"
bash "$d/record-build.sh" "$tag" "$log" "$rc"
if [[ $tag == target && -f "$d/test-modules.sh" ]]; then bash "$d/test-modules.sh"; fi
```

核对配置、bzImage、模块编译和安装四个阶段。[test-modules.sh](test-modules.sh) 先检查本对提交的客户端代码一致，再从父提交提取代码，在临时目录应用测试用 diff。两端对照使用同一个客户端模块文件。其他用例直接使用各版安装的模块。

## 启动两台虚拟机

在两个 Docker 终端中，将 `SMB_CLIENT_VM_DIR` 和 `SMB_SERVER_VM_DIR` 分别设为 smb client 和 smb server 的虚拟机启动目录。每个终端只执行对应的命令。

```bash
# smb client
cd "$SMB_CLIENT_VM_DIR" && taskset -c 16-19 bash start.sh
# smb server
cd "$SMB_SERVER_VM_DIR" && taskset -c 20-23 bash start.sh
```

登录后，两端分别执行。用准备步骤打印的实际路径替换 `XXXXXXXX`。`tag` 在两端必须一致，正式对照依次为 `target`、`parent`。

```bash
printf '%s@%s\n' "$(id -un)" "$(hostname)"
uname -r
ip -br -4 addr show dev ens2
cd /tmp/9p/smb.XXXXXXXX/case
tag=smoke
set -o pipefail
dmesg -n 3
```

smb server 检查 `lsblk -f`、`systemctl is-active ksmbd` 和 `/usr/local/etc/ksmbd/ksmbd.conf`。服务应未运行。使用已有的专用 ext4 测试卷，UUID 见 [server.sh](server.sh)，无需格式化。`test` 对应 `/tmp/s_test`，只有命名流用例还会绑定到 `/tmp/s_test3`，要求 `test3` 启用 `streams_xattr`。换环境时先核对卷、挂载点和共享配置。脚本拒绝覆盖同名测试文件。

```bash
# smb server
op=create
if [[ $tag == parent ]]; then op=reuse; fi
bash server.sh "$tag" "$op" > "results/$tag-server.log" 2>&1 && cat "results/$tag-server.log"
```

smb client 确认没有其他 CIFS 挂载，`/mnt` 空闲。使用 smb server 的实际 IPv4 地址。脚本会重新加载 CIFS 模块，依次挂载 `nounix` 和 `posix`，两次均核对实际选项并卸载。

```bash
# smb client
ip=192.168.53.107
read -rs -p 'SMB password ' PASSWD
export PASSWD
```

公共挂载选项为 `vers=3.1.1,username=root,actimeo=3600,nohandlecache,closetimeo=0,nosharesock`，额外选项见相应补丁的 `methods.md`。两台客机都检查内核 notes 及对应模块 Build ID，单看 `uname -r` 无法区分这些构建。

## 短检查和跟踪

按以下顺序在两个终端切换。每种挂载只运行 4 次操作，日志中应有 `MODE nounix`、`MODE posix`、两条 `ns=null` 的数据和末尾的 `PASS`。即使客户端失败也应停止服务端跟踪。跟踪结果保存在 `results/$tag.trace`。

```bash
# smb server
bash trace.sh "$tag" start
# smb client
bash client.sh "$ip" "$tag" smoke > "results/$tag.probe" 2>&1 && tail -1 "results/$tag.probe"
# smb server
bash trace.sh "$tag" stop
```

仅 13 号还可按[命名流步骤](../../tmp-optimization/stream-read/methods.md)核对 READ 的请求长度。只检查脚本时跳过正式计时，直接做本版清理。

## 正式计时

只在 `target`、`parent` 上执行。每轮次数取自本例 `case.conf` 的 `iterations`。换机器时可先在目标版运行 `bash client.sh "$ip" "$tag" probe 1000` 估算，按较快的挂载方式留足余量。改次数只需修改工作目录中的 `case.conf`，两版沿用同一文件。任一正式轮不超过 10 秒，增大次数后重跑整对。

```bash
# smb client
bash client.sh "$ip" "$tag" test > "results/$tag.log" 2>&1 && tail -1 "results/$tag.log"
```

[measure.py](measure.py) 固定在客户机 CPU 1。每种挂载预检 12 次，预热 4,096 次（压缩写 48 次），正式计时 3 轮。`perf_counter_ns()` 覆盖启动本地程序、打开、循环请求、检查结果和关闭。编译、挂载、跟踪、预热、读取 `/proc/fs/cifs/Stats` 和卸载都在计时外。核对请求增量和重连计数。

## 每版清理和关机

```bash
# smb client
unset PASSWD
! mountpoint -q /mnt && ! findmnt -rn -t cifs,smb3
# smb server
op=cleanup
if [[ $tag == target ]]; then op=stop; fi
bash server.sh "$tag" "$op" > "results/$tag-stop.log" 2>&1 && cat "results/$tag-stop.log"
```

`stop` 停止服务并卸载，保留文件供下一版 `reuse`。`cleanup` 还会在校验 inode 和文件内容后删除本例的文件。两台虚拟机分别确认 `root@gnu` 后再 `poweroff`，等返回 Docker 并核对身份。只检查脚本到此结束。正式对照做完目标版后回到 ai-build，设 `tag=parent` 再构建和测试父提交。

## 正式结果汇总和恢复

两版完成后，在原 ai-build 终端执行。出现错误也要保留日志，确认工作区状态并恢复原分支。

```bash
python3 "$d/summarize.py" && python3 "$d/report.py" > "$d/results/report.md"
git checkout "$orig_branch" &&
    test "$(git branch --show-current)" = "$orig_branch" &&
    test "$(git rev-parse HEAD)" = "$orig_head"
```

[summarize.py](summarize.py) 核对父提交、两端重启、`7.4.0-rc6+`、内核及配置摘要、模块 Build ID、服务端配置、同一测试文件、挂载选项、客户端程序和各轮请求数。输出 `results/samples.tsv` 和 `results/summary.tsv`。[report.py](report.py) 直接检查同一批日志并输出 Markdown。若需恢复分支顶端的构建产物，恢复源码后在 ai-build 重新执行 `bash ../x86_64-build.sh all` 并检查四阶段日志。空闲 Docker 终端使用 `tmux det` 分离。

## 局部检查

在内核仓库根目录执行 `bash /home/chenxiaosong/code/tmp/gnu-linux/smb/test/optimization/common/check-local.sh`，也可追加 `sizing`、`names`、`zero`、`compress` 或 `stream`。需要 Git、make、GCC、Python 3、ASan、UBSan 和内核生成头文件所需的构建工具。`sizing` 比较整组基线和顶端，`names` 验证顶端，其他检查读取对应的父提交和目标提交。测试使用替身模拟分配和文件操作，临时产物在脚本结束时清除。
