# 复测 CIFS 短 SET_INFO 和 QUERY_INFO

两台专用 x86-64 Fedora QEMU，qemu99 运行 Linux CIFS，qemu98 运行 ksmbd。脚本和日志放在两端都能访问的 NFS 工作目录，不在被测共享上。需要 Bash、GCC、cifs-utils、util-linux、hyperfine、jq、awk、binutils 和 Python 3.10 或更高版本。要求 `CONFIG_CIFS=m` 和 `CONFIG_CIFS_STATS2=y`。

| 构建标签 | 提交 | 测什么 |
| --- | --- | --- |
| set | `b624dc8dfa9f7d2b09e8670a2ef0018892396822` | SET_INFO 目标版 |
| query | `e584cd5e4f724e7333b1ebd597de107d85943001` | SET_INFO 父版、QUERY_INFO 目标版 |
| base | `12049d4c57a30936eacf2918f61091a2f3d9b6ff` | QUERY_INFO 父版 |

每次只比相邻两版的同一操作、同一挂载。先依次分开启动三版以验证路径，再在第三次开机中交替换客户端模块。后者为主结果。

## 1. 准备和构建

分别在三个独立终端运行 `bash ~/ssh-from-ai.sh 1`、`bash ~/ssh-from-ai.sh 2`、`bash ~/ssh-from-ai.sh 3`，对应 ai-build、qemu99、qemu98。确认会话空闲，执行 `printf '%s@%s\n' "$(id -un)" "$(hostname)"` 核对环境。下列构建命令在 ai-build 的 `chenxiaosong@workspace-fedora` 执行。使用新工作目录，不覆盖原始结果。

```bash
src=/home/chenxiaosong/code/tmp/gnu-linux/smb/test/optimization/cifs-info-request
work=$(mktemp -d "$src/../cifs-run.XXXXXX") &&
mkdir "$work/results" &&
cp "$src"/*.sh "$src"/{info.c,summarize.py} "$work/" &&
echo "$work" &&
cd /home/chenxiaosong/code/kernel-for-ai &&
orig_branch=$(git symbolic-ref --short HEAD) &&
orig_head=$(git rev-parse HEAD) &&
target=$(git rev-parse --verify 'b624dc8dfa9f7d2b09e8670a2ef0018892396822^{commit}') &&
parent=$(git rev-parse --verify "$target^1") &&
base=$(git rev-parse --verify "$parent^1") &&
test "$parent" = e584cd5e4f724e7333b1ebd597de107d85943001 &&
test "$base" = 12049d4c57a30936eacf2918f61091a2f3d9b6ff &&
git diff --quiet && git diff --cached --quiet &&
git checkout --detach "$target" && tag=set
```

每版在同一构建终端执行。检查 `olddefconfig`、`bzImage`、`modules`、`modules_install` 日志，遇到失败标记或 make 错误立即停止。构建脚本的最后一条命令可能掩盖错误。

```bash
log=$(mktemp)
bash ../x86_64-build.sh all > "$log" 2>&1
rc=$?
echo "build_rc=$rc"
grep -Ei 'fail|error:|warning:|\*\*\*|^Kernel:|MODPOST|DEPMOD|configuration written|No change to' "$log"
bash "$work/record-build.sh" "$tag" "$log" "$rc"
```

[record-build.sh](record-build.sh) 在 `results/` 保存摘要，将安装好的 `cifs.ko` 复制为 `modules/$tag.ko`。每版构建核验通过后再启动。保留这三个模块到第 5 节完成。

## 2. 启动并固定测试文件

两个 QEMU 终端先确认当前是 `root@workspace-fedora`。如果已有旧虚拟机，仅在确认处于空闲的 `root@gnu` 后执行 `poweroff`，等 QEMU 退出并重新核实 Docker 身份。每次构建后都重新启动两端。宿主机 CPU 16～23 分属不同物理核心，复测时可先用 `lscpu -e=CPU,CORE,SOCKET,NODE` 核对。

```bash
# qemu99
cd /home/chenxiaosong/qemu-kernel/vm/99.fedora/ && taskset -c 16-19 bash start.sh
# qemu98
cd /home/chenxiaosong/qemu-kernel/vm/98.fedora/ && taskset -c 20-23 bash start.sh
```

两端进入 `root@gnu` 后均执行以下命令。将 `v` 设为本次构建标签，输入第 1 节的工作目录。确保运行内核 notes 摘要匹配，NFS 已挂载，网络就绪。

```bash
printf '%s@%s\n' "$(id -un)" "$(hostname)"
uname -r
sha256sum /sys/kernel/notes
ip -br -4 addr show dev ens2
findmnt -M /home/chenxiaosong
set -o pipefail
read -r -p 'work=' work
cd "$work"
v=set   # 依次为 set、query、base
```

在 qemu98 检查 `lsblk -f`、`systemctl is-active ksmbd` 和 `/usr/local/etc/ksmbd/ksmbd.conf`。确认服务未启动、卷空闲且 `[test]` 路径为 `/tmp/s_test`。本机的 `~/ksmbd-svr-setup.sh` 会格式化两块盘，复用已有卷时直接启动服务。以下命令只在专用测试机上运行。

```bash
uuid=159fd87e-6ac3-4d44-b803-3345f43a6f15
mkdir /tmp/s_test &&
mount -t ext4 -U "$uuid" /tmp/s_test &&
systemctl start ksmbd &&
systemctl is-active ksmbd
if [[ $v == set ]]; then bash server.sh create > "results/$v-before.log"; fi
bash server.sh check | tee "results/$v-start.log"
```

[server.sh](server.sh) 首次用 `mktemp` 在共享根目录创建 5 字节的 `hello` 文件，文件名保存在工作目录的 `name` 中。后续一直复用该文件。确认服务器配置和模块摘要、运行中的 ksmbd Build ID、卷 UUID、文件名、inode、大小及内容一致。检查时要求服务器无连接和打开文件。

## 3. 三次开机各自测量

按下表依次执行每个操作。两台机器都设置同一个 `op`。第二次开机测完 `set` 后，保持两端运行，改为 `op=query` 再做一次。每个操作先跑 10 次不计时的功能检查，再用同一配置预热和计时。

| 开机 | v | op |
| --- | --- | --- |
| 1 | set | set |
| 2 | query | 先 set 再 query |
| 3 | base | query |

```bash
# qemu99，每次开机一次，使用 qemu98 实际 IP
server=192.168.53.107
read -rs -p 'SMB password ' PASSWD
echo
export PASSWD

# qemu99，每个操作一次
op=set   # 依上表选定
bash client.sh "$server" control "$op" "$v" | tee "results/$v-$op-control.log"

# qemu98，客户端显示 complete control 并卸载后，op 同上
op=set
bash server.sh check > "results/$v-$op-preboot.log"

# qemu99
bash client.sh "$server" boot "$op" "$v" | tee "results/$v-$op-boot.log"
mountpoint /mnt

# qemu98，客户端显示 complete boot 并卸载后
bash server.sh check > "results/$v-$op-postboot.log"
```

[client.sh](client.sh) 先核对模块 SHA-256、运行中 Build ID 和内核 notes，编译 [info.c](info.c) 到客户端临时目录。每次先测 `nounix` 再测 `posix`，用 `findmnt` 检查实际协商结果，两次挂载之间卸载。下列命令展示核心步骤，完整检查、卸载与清理由脚本执行。

```bash
mount -t cifs "//$server/test" /mnt \
    -o "username=root,vers=3.1.1,$mode,actimeo=3600,nohandlecache,closetimeo=0,nostrictsync"
if [[ $op == set ]]; then
    exec 9<>"/mnt/$(cat name)"
else
    exec 9<"/mnt/$(cat name)"
fi
# 在已编译好 info 的客户端临时目录执行，每轮用独立的 hyperfine 进程。
env -u PASSWD taskset -c 1 hyperfine --shell=none --runs 1 --style none \
    --export-json run.json "./info $op 180000"
```

- SET_INFO 预先读写打开文件，循环 `ftruncate(9, 6 - (i & 1))`，大小在 6 和 5 字节间交替，每轮结束仍为 `hello`。这条路径发送单向量的文件结束位置更新（96 B 头和 8 B 数据）。`nostrictsync` 避免额外的 SMB FLUSH，逐轮检查 `Flushes` 增量。
- QUERY_INFO 预先只读打开文件，循环 `statx(9, "", AT_EMPTY_PATH | AT_STATX_FORCE_SYNC, STATX_SIZE, &st)`。每次检查返回掩码和大小 5。即使 `actimeo=3600`，强制同步也必须触发查询。非 POSIX 查询 `FILE_ALL_INFORMATION`，POSIX 查询 `SMB_FIND_FILE_POSIX_INFO`，两者都没有输入数据，均可使用小池。
- 计时包含一次进程启动、18 万次串行系统调用、网络往返、服务端处理和返回值检查。挂载、打开文件、前后读 `/proc/fs/cifs/Stats`、轮外强制查大小、关闭和卸载都在计时外。第 0 轮完整预热，第 1 轮留作参考。脚本要求计时和预热每轮都大于 10 秒。若复测机器更快，在开始正式对比前统一提高 `client.sh` 和 `summarize.py` 的计数，使用偶数，整组重测。
- 日志的 `sample` 行依次是挂载、轮号、次数、秒数、SetInfos、QueryInfos、Creates、Closes、Flushes、其余命令合计（含这三项）、失败、重连、大池、小池、SMBs。计数均为增量。每轮只允许目标命令增加 180,000，失败和重连必须为 0。

## 4. 切换版本

第 1、2 次开机在本版操作完成后执行下列步骤。第 3 次开机暂不关机，直接进入第 5 节。

```bash
# qemu99
unset PASSWD
mountpoint /mnt   # 确认已卸载
# qemu98，保留测试文件与 name
grep -E '^clients:[[:space:]]+0$' /proc/fs/ksmbd/server &&
systemctl stop ksmbd && umount /tmp/s_test && rmdir /tmp/s_test

# 两端分别检查内核日志，确认均为 root@gnu 后关机
cd ~
printf '%s@%s\n' "$(id -un)" "$(hostname)"
# 在 root@gnu 内
poweroff
```

等两端回到 Docker，重新核对身份。拿到当前版本的原始结果后，在原 ai-build 终端只执行相应一行，再重复第 1 节的构建命令及第 2、3 节。

```bash
# set 测完
git diff --quiet && git diff --cached --quiet && git checkout --detach "$parent" && tag=query
# query 的两个操作均测完
git diff --quiet && git diff --cached --quiet && git checkout --detach "$base" && tag=base
```

## 5. 保持两台虚拟机运行，交替加载客户端模块

在第 3 次开机原地继续，保留 ksmbd、测试文件、网络和两台虚拟机。先确认三个构建记录的配置、bzImage、内核 notes、ksmbd 模块哈希完全一致。客户端仍保留 `PASSWD`，无其他 CIFS 用户。此步骤在专用机上会卸载空闲的 `cifs` 模块。

```bash
# qemu98
bash server.sh check > results/base-set-prepair.log
# qemu99
bash paired.sh "$server" set | tee results/order-set.log

# 看到 finished set 后，在 qemu98 执行
bash server.sh check > results/base-set-postpair.log
bash server.sh check > results/base-query-prepair.log
# qemu99
bash paired.sh "$server" query | tee results/order-query.log

# 看到 finished query 后，在 qemu98 执行
bash server.sh check > results/base-query-postpair.log
```

[paired.sh](paired.sh) 每次都等上一组挂载卸载，执行 `rmmod cifs`，再用 `insmod` 加载指定模块并检查运行中的 Build ID。即使连续两次使用相同版本也完整重载。依次测两个挂载，各跑一轮。每对包含相邻的两个版本。第 0 对为环境预热，不计入统计。第 1、3、5 对先目标后父版，第 2、4、6 对先父版后目标。整个过程不编译内核、不重启服务。每轮仍会重新挂载及在计时前检查大小。

为判断计时外的 ksmbd 状态计数是否与挂载有关，可以补做空挂载对照。在第 3 次启动的交替测试结束后，保持当前模块，先设 `mode=nounix`，再设 `mode=posix`，逐一执行。每次只挂载、检查选项、卸载，不打开测试文件。在服务端按相同顺序记录快照。

```bash
# qemu99
mode=nounix
(
    set -eu
    if mountpoint -q /mnt; then exit 1; fi
    mount -t cifs "//$server/test" /mnt \
        -o "username=root,vers=3.1.1,$mode,actimeo=3600,nohandlecache,closetimeo=0,nostrictsync"
    trap 'umount /mnt' EXIT
    findmnt -rn -M /mnt -t cifs -o SOURCE,TARGET,OPTIONS
    printf 'cifs ID '
    od -An -tx1 -j16 /sys/module/cifs/notes/.note.gnu.build-id | tr -d ' \n'
    echo
) > "results/mount-$mode.log"

# qemu98，确认客户端已卸载，mode 同上
mode=nounix
bash server.sh check > "results/base-mount-$mode.log"
```

## 6. 验证、复算和恢复

在工作目录运行以下命令。也可直接在本目录对已保留的原始日志复算，无需虚拟机或临时模块。

```bash
set -o pipefail
python3 -B summarize.py | tee results/verification.log
```

[summarize.py](summarize.py) 核验构建、启动和模块身份、文件、挂载、计时、请求与分配计数，输出逐轮的 `samples.tsv`、逐对的 `pairs.tsv` 和汇总 `summary.tsv`。用同一挂载同一对的父版时间减目标版时间，再除以该对父版时间得出降幅。分别取秒数差、降幅的中位数，并列出平均差、最小差、最大差和较快对数。另将 6 轮正式时间按版本求和，总降幅按两版合计之差除以父版合计计算。正值表示省时，负值表示耗时增加。每个版本单独取中位数再相减与配对中位差可能不同。

```bash
# qemu99，确认 /mnt 已卸载
mountpoint /mnt
unset PASSWD
# qemu98，确认文件大小、内容和无客户端后，只删本次文件及 name
bash server.sh cleanup | tee results/cleanup.log
systemctl stop ksmbd && umount /tmp/s_test && rmdir /tmp/s_test
```

两端检查 `dmesg` 中的内核错误和时钟源提示，回到家目录，核实为 `root@gnu` 后分别关机。等 QEMU 退出，再在原 ai-build 终端恢复源码。

```bash
git diff --quiet && git diff --cached --quiet &&
git checkout "$orig_branch" &&
test "$(git branch --show-current)" = "$orig_branch" &&
test "$(git rev-parse HEAD)" = "$orig_head"
rm -- "$work"/modules/{set,query,base}.ko && rmdir "$work/modules"
```

若中途失败，保留原始日志，卸载本次挂载、清理测试文件、停止本次启动的服务并尝试恢复源码。不要强制切换或覆盖其他改动。切回原分支不会改变最后一次编译的产物。
