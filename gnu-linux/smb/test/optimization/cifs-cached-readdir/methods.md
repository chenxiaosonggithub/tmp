# CIFS 热目录遍历的双机测试

## 版本和模块

复测基线为 `for-ai` 上的 `2ba58319eaad939f161ea9440199a12d88225cae`。原始测量使用 `efbf1cac6a6d`，两者的源码树相同，仅提交说明不同。[复测基线](results/base.txt)与[实测基线](results/tested-base.txt)分别记录，原始日志保持不变。已包含上一轮的 ksmbd 后缀匹配优化。本轮两组都使用这一个服务端。客户端对照只改变 [client.patch](client.patch)，在[第四轮原型](history/mutex/client.patch)上调整首次构建的结束条件、遍历时的锁范围和恢复位置。

复现时从独立的干净基线工作区开始，先应用 diff，保证它是唯一的工作区改动。脚本假定当前目录为内核树根目录，`d` 为本次资料路径。用新的结果目录保存每次复测数据。

```bash
d=/home/chenxiaosong/code/tmp/gnu-linux/smb/test/optimization/cifs-cached-readdir
r=$(mktemp -d "$d/retest.XXXXXXXX")
echo "$r"
git apply --check "$d/client.patch" && git apply "$d/client.patch"
```

按 `build-test-kernel` 的要求在 `ai-build` 中确认身份为 `chenxiaosong@workspace-fedora`，进入同一工作区，填入上面的 `d` 和 `r`。每一步检查成功后再继续。

```bash
set -o pipefail
bash ../x86_64-build.sh all 2>&1 | tee "$r/kernel.log"
printf 'build_rc=%s\n' "$?" | tee "$r/kernel.rc"
bash "$d/scripts/modules.sh" >"$r/modules.log" 2>&1
printf 'modules_rc=%s\n' "$?"
cat "$r/modules.log"
```

核对 [kernel.log](results/kernel.log) 中的配置、bzImage、CIFS 模块编译、安装和 depmod。[modules.sh](scripts/modules.sh) 从同一 HEAD 的两份归档构建外部 cifs.ko，优化版再应用目标 diff，逐文件核对与工作区的一致性。使用同一 LLVM 和内核输出目录。额外比较优化版和内核树内的 readdir.o、cached_dir.o 代码段，在两个模块源码目录各构建一个仅供测量类型大小的 layout.o。服务端用本次内核构建的 ksmbd.ko。详见 [modules.log](results/modules.log)。

在本地 x86-64 内核根目录，按构建日志创建共用的测试工具。

```bash
stage=$(sed -n 's/^STAGE=//p' "$r/modules.log" | tail -1)
bash "$d/scripts/prepare.sh" "$stage" >"$r/tools.log"
bash "$d/scripts/confirm.sh" "$stage" >"$r/repeat-tools.log"
bash "$d/scripts/single.sh" "$stage" >"$r/single-tools.log"
basename "$stage"
```

## 运行

按技能流程检查两台的 `start.sh` 和镜像，启动后确认 root@gnu、内核和 9p。两台均为 4 vCPU 的 Fedora，内核 `7.4.0-rc6+`。进入 `/tmp/9p/` 下与 stage 同名的目录，记下打印级别并临时降低控制台输出量。

```bash
uname -r
nproc
findmnt -M /tmp/9p -t 9p
ip -br a show ens2
old=$(awk '{print $1}' /proc/sys/kernel/printk)
dmesg -n 3
```

下面提供全新复测流程。本轮实际复用了第四轮的两台来宾和只读测试数据，并核对镜像和模块。qemu98 服务端的已有 test 共享指向 /tmp/s_test。确认原服务未运行、目录不存在且 /tmp 为 tmpfs，在专用虚拟机中运行。只用新建的临时目录，保持已有 ksmbd 配置，跳过会初始化磁盘的脚本。

```bash
( source common.sh
  mkdir /tmp/s_test
  guest_log server
  python3 -B fixture.py create
  load_variant server-fixed
  uname -r
) >logs/server.log 2>&1
```

qemu99 客户端确认 /mnt 空闲且无其他 CIFS 挂载。按实际情况设置服务端地址和来宾共享口令。本次服务端为 192.168.53.107，客户端为 192.168.53.108。由测试脚本逐次挂载并核对共享及参数，失败即停止。各组顺序执行，不在测量期间做跟踪。

```bash
export SMB_SERVER=192.168.53.107
read -rs -p 'Test share password ' PASSWD
export PASSWD
bash functional.sh >logs/functional.log 2>&1
bash run.sh ls && bash run.sh direct && bash repeat.sh confirm
bash one.sh single
bash trace.sh >logs/trace.log 2>&1
unset PASSWD
```

[plan.py](scripts/plan.py) 使用固定种子生成 [ls 顺序](results/ls.plan) 和 [getdents64 顺序](results/direct.plan)。每对样本内，两个版本按相同顺序运行各场景。下一对交换版本顺序，每四次装载形成一个 ABBA 或 BAAB 块。每次装载先卸载上个版本，核对 srcversion 和模块 SHA-256，重新挂载，列一次目录填充缓存。新的样本间不复用上一个版本的挂载。

五种 ls 场景和四种直接读取场景均测 6 对。因为上一版的 4 个进程普通 ls 存在 P99 上升现象，单独再测普通和不排序 ls 各 4 对，开测前固定[复测顺序](results/confirm.plan)。使用不同的随机种子，二进制保持一致，[confirm.sh](scripts/confirm.sh) 仅调整启动脚本允许的计划名称。单进程普通 ls 在前五对中有一对慢约 3%，按额外确定的[单进程计划](results/single.plan)再测 4 对。复测结果独立列出，合并统计包含主测和复测的所有样本。

## 单轮如何计时

* [scan.c](scripts/scan.c) 为每个读者创建独立进程。每个进程先预热两次，所有进程到达同一个管道屏障后一起开始。每个进程独自循环至少 11 秒，完成当前扫描后停止。所有进程共同运行的时间也必须大于 10 秒。未把预热、挂载、正确性检查或跨进程等待启动的时间计入测量。
* 每次真实 ls 都创建一个新的 GNU coreutils 9.4 进程，运行 `/usr/bin/ls /mnt/mf-bench` 或 `/usr/bin/ls -U /mnt/mf-bench`，LC_ALL=C，标准输出重定向到 /dev/null，等待并检查子进程退出状态。包括启动、遍历、选择排序模式、输出和退出。并发进程打开同一个目录，各自拥有独立文件描述符。
* 直接遍历每次执行 open、循环 SYS_getdents64 直到 EOF、close。时间内每次检查记录长度和返回条目总数。常规缓冲 32 KiB。另测 4 个进程均使用 1 MiB，对应跟踪中 GNU ls 使用的缓冲大小。混合组的 8 个读者分别用 4、8、12、16、24、32、48 和 64 KiB 缓冲，增加错开位置的机会。每种场景独立计时。
* 总吞吐取所有进程的完整遍历次数除以从第一个进程开始到最后一个进程结束的墙钟秒数。单次延迟是每个读者完成一次独立遍历的耗时，P95、P99 的样本取该轮所有读者的单次延迟。CPU 包括各读者及其回收的 ls 子进程的用户和内核时间，不含服务端和其他内核线程。

## 统计和复核

[summary.py](scripts/summary.py) 逐条核对模块、计划、输出和原始数据，重算每次测试的并发时间、计数及总吞吐。按以下口径解读 [summary.csv](results/summary.csv)。

* 同一组内的两个版本组成一对。主效应为每对优化版与基线的吞吐比取几何平均，转成百分比。区间用配对对数比的均值和 Student t 分布计算双侧 95% 置信区间，再反变换。[stats.py](scripts/stats.py) 提供分位数自检。分位延迟和每次遍历的 CPU 用时也按相同方法比较，正值表示增加。
* 每个试验轮次才算一次独立观测。几千个子进程的完成时间只用于计算当轮的 P50、P95、P99。最慢读者为该轮完成速率最低的工作进程，混合缓冲组中每个进程的任务量本来就不同。
* 表中另列分别计算的两版速率中位数、每千次遍历所需的归一化秒数中位数，以及二者各自的比值。由于每轮按时长运行，完成的次数会有差别。每千次耗时为 1000 除以当轮每秒总遍历数，不是实际计时窗口或某个进程的延迟。
* `base_first_pct`、`resume_first_pct` 分别对先跑两个版本的样本计算配对结果。`block_*` 用同一 ABBA 或 BAAB 块中两对的对数比均值重算区间，便于评估相邻轮次的相关性。`*_lower_one_sided` 是单侧 95% 下界。多项指标的区间只作诊断使用，未作多重比较校正。保留全部完成轮次，没有剔除离群值。

## 确认缓存和正确性

挂载选项为 `vers=3.1.1,username=root,nosharesock,cache=none`。这里的 `cache=none` 仍允许目录项缓存。每次装载都在 /proc/fs/cifs/open_dirs 确认 32,768 个目录项有效。每个计时样本前后检查 /proc/fs/cifs/Stats 中 QueryDirectories 计数不变且无失败，检查缓存内容仍有效。只记录过滤后的状态，不保存租约密钥。

[verify.py](scripts/verify.py) 在每次装载的一组测试前后校验 32,768 个名称、排序结果、原始顺序和摘要。每组第一对另用 [interleave.c](scripts/interleave.c) 启动 8 个独立读者，分别使用 512 B 到 32 KiB 的缓冲区，对照参考扫描比对文件名、d_off、inode、类型。涵盖从不同位置读取、点项、末项、重复 EOF、小缓冲 EINVAL 后重试、回绕、完整复扫。每次装载完成测量后用 [change.py](scripts/change.py) 在独立临时目录验证空目录、创建、重命名和删除后的结果。所有这些均为功能检查，不作为计时样本。

[functional.sh](scripts/functional.sh) 在性能测试之前另做一轮两版的功能检查。[changes_parallel.py](scripts/changes_parallel.py) 创建一个独立的临时目录，预热 512 个常驻文件。4 个读者同时遍历，写者在同一目录连续创建、改名和删除另外一个文件，持续至少 11 秒。目录正在变化时只检查错误、意外的空结果和非法文件名，不要求每次遍历提供原子快照。停止变更后，所有读者各做 3 次完整核对，随后删除该临时目录。

## 收尾与复算

确认客户端 /mnt 已卸载后卸载测试 cifs 模块。服务端停止本次 ksmbd 服务并卸载模块，执行 `python3 -B fixture.py remove && rmdir /tmp/s_test`。两台都恢复 `dmesg -n "$old"` 并检查内核告警。来宾退出共用目录后，在本地内核根目录收集数据。

```bash
cp -r "$stage/logs" "$r/"
cp "$stage"/*.plan "$r/"
python3 -B "$d/scripts/stats.py"
python3 -B "$d/scripts/summary.py" "$r"
python3 -B "$d/scripts/tables.py" "$r" >"$r/tables.md"
python3 -B "$d/scripts/message.py" "$r" >"$r/commit.txt"
```

收集后再清理本次新建的 stage，按原状态关机并分离 tmux。仅复算已保存结果时运行 `python3 -B "$d/scripts/summary.py"`。

已归档的环境检查还可用 `python3 -B "$d/scripts/extra_checks.py"` 复算，读取本轮实际保存的功能、跟踪和来宾收尾日志。

## 4 KiB 独立补测

本节可以独立复测。两个场景均使用 `scan dir4`，每个进程向 `getdents64` 提供 4,096 字节用户缓冲区。单进程与 4 进程各测 6 轮，每轮每进程至少 11 秒。每次重新装载模块并挂载后先预热，连续测两个场景，奇数轮先单进程，偶数轮先 4 进程。复用上文的目录、程序、挂载选项和完整性检查。

### 分别构建和启动

本次实测[目标版本](results/4k/resume-build.txt)为 `591d6f8bf5ad`，修改提交说明后源码树不变。基线为[第一父提交](results/4k/base-build.txt) `efbf1cac6a6d`。在干净内核仓库、原分支上记录 `orig_branch`、`orig_head`，将 `target` 设为归档的最新提交。每次复测使用新目录。以下命令在内核根目录执行。

```bash
d=/home/chenxiaosong/code/tmp/gnu-linux/smb/test/optimization/cifs-cached-readdir
target=$(cat "$d/results/head.txt")
parent=$(git rev-parse "$target^1")
orig_branch=$(git branch --show-current)
orig_head=$(git rev-parse HEAD)
r=$(mktemp -d "$d/retest4k.XXXXXXXX")
mkdir -p "$PWD/x86_64-build"
stage=$(mktemp -d "$PWD/x86_64-build/smb-dir.XXXXXXXX")
printf '%s\n' "$r" "$stage"
```

在 ai-build 终端设置同样的路径及提交变量。先设 `tag=resume`、`rev=$target`，完成该版本的所有测量并关机后才改用 `tag=base`、`rev=$parent`。每版都执行以下步骤。

```bash
set -o pipefail
git diff --quiet && git diff --cached --quiet &&
git checkout --detach "$rev" &&
bash ../x86_64-build.sh all 2>&1 | tee "$r/$tag-build.log"
printf 'build_rc=%s\n' "$?" | tee "$r/$tag-build.rc"
```

逐项核对配置、镜像、模块和安装日志，成功后在本地同一个内核目录设置对应的 `tag` 并执行以下命令。[准备脚本](scripts/prepare4k.sh)校验补丁和父提交，直接取本轮内核树内的模块。第二版复用相同的测试程序，逐字节比较内核配置及 ksmbd。两个版本各自的[优化版计划](results/4k/dir4-resume.plan)和[基线计划](results/4k/dir4-base.plan)按相同顺序执行。

```bash
set -o pipefail
bash "$d/scripts/prepare4k.sh" "$stage" "$tag" | tee "$r/$tag-build.txt" &&
cp "$stage/dir4-$tag.plan" "$r/"
```

### 每版双机运行

按上文检查两台 start.sh、镜像、来宾身份和 9p。进入两台来宾的 `/tmp/9p/smb-dir.XXXXXXXX`，使用本轮 stage 的实际目录名，设置相同的 `tag`，记录原打印级别 `old`。仅在专用测试来宾上执行，确认原服务未运行、/tmp 为 tmpfs、无同名目录或挂载冲突。

```bash
# qemu98
( source common.sh
  mkdir /tmp/s_test
  guest_log server
  python3 -B fixture.py create
  load_variant server-fixed
  uname -r
) >"logs/server-$tag.log" 2>&1

# qemu99，服务端就绪后执行
export SMB_SERVER=192.168.53.107
read -rs -p 'Test share password ' PASSWD
export PASSWD
bash run.sh "dir4-$tag"
unset PASSWD
tail -1 "logs/dir4-$tag/client.log"   # exit=0
```

先确认客户端已卸载 /mnt 且无其他 CIFS 挂载。下面的收尾命令在每台来宾上各执行一次，先在客户端设 `role=client`，再在服务端设 `role=server`。检查收尾日志，遇到告警先检查原因。

```bash
( set -eo pipefail
  if [[ $role == client ]]; then
      rmmod cifs
      echo unloaded
  elif [[ $role == server ]]; then
      systemctl stop ksmbd
      rmmod ksmbd
      sha256sum /usr/local/etc/ksmbd/ksmbd.conf
      python3 -B fixture.py remove
      rmdir /tmp/s_test
  else
      exit 2
  fi
  uname -r
  dmesg | awk '/WARNING:|BUG:|Oops:|general protection fault|KASAN:|hung task|soft lockup|kernel panic|CIFS: VFS:.*(fail|error)/ {print; n++} END{print "kernel warning matches=" n+0}'
  echo done
) >"logs/cleanup-$role-$tag.log" 2>&1
cat "logs/cleanup-$role-$tag.log"
dmesg -n "$old"
cd ~
```

完成两版后，在本地复制日志和复算。核对结果后在原编译终端执行 `git checkout "$orig_branch"` 并确认分支和 `orig_head` 均已恢复。

```bash
cp -r "$stage/logs" "$r/"
python3 -B "$d/scripts/summary4k.py" "$r" | tee "$r/check.log"
```

[复算程序](scripts/summary4k.py)检查两版模块、目录项顺序、查询计数、每个读者的缓冲区和起止时间。提交说明按每轮所有读者完成的遍历总数除以实际秒数，分别取两版各 6 轮的吞吐中位数，再按两版中位数之比计算增幅。两个版本按固定顺序分别启动，不使用原 66 对交替测试的置信区间。归档的 4 KiB 数据单独保存在 [results/4k](results/4k/) 下，`message.py` 读取主测试结果目录下的 `4k/` 子目录合并生成提交说明。

将本次补测并入一次新主测时，将 `main` 设为主测结果目录，确认其中还没有 `4k/`。使用完整副本以保留原始数据。

```bash
test -f "$main/summary.csv" && test ! -e "$main/4k" &&
cp -r "$r" "$main/4k" &&
python3 -B "$d/scripts/message.py" "$main" >"$main/commit.txt"
```
