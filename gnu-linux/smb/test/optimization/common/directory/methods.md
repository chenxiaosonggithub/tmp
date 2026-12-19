# 双虚拟机复测步骤

从 `for-ai` 上的 `fcecfcd6597b15c01e1f1c8bea6b93135b863273` 开始。两个候选都是相对于它的独立 diff。六个参考提交的祖先检查见[原始环境记录摘录](results/ancestors.txt)。建议用新的空结果目录，避免覆盖本轮数据。下文中的 `stage` 指 [build.sh](scripts/build.sh) 最后一行打印的目录。

## 编译

按 `build-test-kernel` 的步骤，在专用 `ai-build` 终端确认身份是 `chenxiaosong@workspace-fedora`，工作区干净。以下命令分步执行，确认每步成功再继续。本轮在同一内核上单独加载四个外部模块，未切换分支或覆盖安装目录中的模块。检查 [kernel.log](results/kernel.log) 中的配置、bzImage、模块、安装阶段和 [modules.log](results/modules.log) 的四次构建输出。脚本对补丁做 `git apply --check` 和严格 checkpatch 检查。

```bash
cd /home/chenxiaosong/code/kernel-for-ai
d=/home/chenxiaosong/code/tmp/gnu-linux/smb/test/optimization/common/directory
r=$(mktemp -d "$d/retest.XXXXXXXX")
echo "$r"
bash ../x86_64-build.sh all > "$r/kernel.log" 2>&1
printf 'build_rc=%s\n' "$?" | tee "$r/kernel.rc"
cat "$r/kernel.log"
bash "$d/scripts/build.sh" > "$r/modules.log" 2>&1
printf 'modules_rc=%s\n' "$?"
cat "$r/modules.log"
```

本地 x86_64 终端在同一内核根目录使用上面的 `d` 和 `r`，按实际输出填入 `r`。复用了既有的 `libsmb2-dev_6.2+dfsg-3_amd64.deb` 解包目录，脚本核对静态库哈希。

```bash
stage=$(sed -n 's/^STAGE=//p' "$r/modules.log" | tail -1)
usr=x86_64-build/pair.8weOYfrU/memory/06/libsmb2/deps/usr
bash "$d/scripts/prepare.sh" "$stage" "$usr" > "$r/tools.log"
basename "$stage"
```

## 虚拟机

使用空闲的 qemu98 服务端和 qemu99 客户端。按技能核对两台的 `start.sh` 和 bzImage，再启动、登录。两台都核对身份、内核、9p 和地址，进入 `/tmp/9p/` 下与 `stage` 同名的目录。在当前环境中是 `7.4.0-rc6+`，两台各 4 vCPU。脚本只适用于可以停止 ksmbd 和卸载测试模块的专用空闲虚拟机。

```bash
printf '%s@%s\n' "$(id -un)" "$(hostname)"
uname -r
findmnt -M /tmp/9p -t 9p
ip -br a show ens2
```

qemu98 确认原服务未运行，原共享 `test` 指向 `/tmp/s_test`，目录尚不存在，`/tmp` 为 tmpfs。仅使用新建的临时目录。现成的 ksmbd 配置不用改。默认环境初始化脚本包含格式化测试盘的操作，本次直接启动已有服务。

```bash
mkdir /tmp/s_test && python3 fixture.py create >logs/fixture.log
( source ./common.sh; guest_log server; load_variant server-base ) >logs/client-backend.log 2>&1
```

qemu99 核对 `/mnt` 空闲，无其他 CIFS 挂载。将 `SMB_SERVER` 设为 qemu98 实际地址。通过环境变量传入已有测试共享的口令，不把它写入脚本和结果。屏蔽控制台调试输出，保留原级别。

```bash
old=$(awk '{print $1}' /proc/sys/kernel/printk)
dmesg -n 3
export SMB_SERVER=192.168.53.107
read -rs -p 'Test share password ' PASSWD
export PASSWD
bash client.sh client-pilot 1 1 32768
bash client.sh client-confirm 6 5 32768
bash client.sh client-control 2 1 4096
```

客户端计时脚本每次挂载、核对文件数和缓存状态，运行后核对查询计数，再卸载。服务端测试通过 libsmb2 直接发请求，无需挂载。按行依次执行两个终端的命令，先启动 qemu98 一侧，90 秒内启动 qemu99 一侧，等两边都成功返回再执行下一行。每组都有独立日志和同步目录，重复执行要换新目录。

| qemu98 | qemu99 |
|---|---|
| `bash server.sh server server-pilot 1 2 checks` | `bash server.sh client server-pilot 1 2 checks` |
| `bash server.sh server server-confirm 6 6 main` | `bash server.sh client server-confirm 6 6 main` |
| `bash server.sh server server-control 4 2 control` | `bash server.sh client server-control 4 2 control` |
| `bash ext4.sh server-ext4 4 4` | `bash server.sh client server-ext4 4 4 checks` |
| `bash server.sh server server-full 6 6 full` | `bash server.sh client server-full 6 6 full` |

[ext4.sh](scripts/ext4.sh) 只对新建的 192 MiB 稀疏文件创建 ext4，使用 loop 挂载。它将相同的 20,000 个文件名放入新目录，临时 bind 到共享内的 `docs`。退出时停止服务、解除挂载并删除临时镜像。其余目录仍在 tmpfs 上。

最后在 qemu98 重新加载基线，在 qemu99 做实际命令和目录变更检查。此处的 200 为每个样本执行的命令数。

```bash
# qemu98
( source ./common.sh; load_variant server-base ) >logs/ls-backend.log 2>&1
# qemu99
bash client.sh client-ls 4 200 ls
bash trace-ls.sh >logs/ls-syscalls.log 2>&1
# 客户端已卸载，再成对执行下面两行
# qemu98
bash server.sh server server-aa 6 6 same
# qemu99
bash server.sh client server-aa 6 6 same
unset PASSWD
dmesg -n "$old"
```

[trace-ls.sh](scripts/trace-ls.sh) 使用独立 tracefs 实例记录一次热缓存 ls 的 getdents64 请求大小，完成即删除。最后一组 `same` 是 A/A 对照，其中 `repeat` 与 `base` 两个标签均加载 `server-base.ko`，保持相同的顺序切换及服务重启流程。每对六秒乘两次，与 `server-full` 相同。

## 收尾和统计

确认客户端已卸载，卸载测试 cifs。服务端停止实验服务、卸载 ksmbd，确认临时挂载已经清理，再在 qemu98 执行 `python3 fixture.py remove && rmdir /tmp/s_test`。清理脚本逐目录比对预期文件名，只删除本次生成的数据。核对内核告警、配置摘要和退出码。在本地内核目录收集日志并复算。

```bash
python3 -B "$d/scripts/collect.py" "$stage" "$r"
python3 -B "$d/scripts/summary.py" "$r"
```

[collect.py](scripts/collect.py) 保留日志与 JSON，将逐项文件名输出无损压缩为 `logs/names.zip`，跳过空的同步文件。[summary.py](scripts/summary.py) 核对模块 SHA-256、运行时版本、加载顺序、时间、返回项数、目录查询计数、跨版本名字与顺序，再生成三个 CSV。直接复核本次记录可执行 `python3 -B "$d/scripts/summary.py"`。确认收集完整后，清理本次新建的 9p 暂存目录，按启动前状态恢复虚拟机和 tmux 会话。
