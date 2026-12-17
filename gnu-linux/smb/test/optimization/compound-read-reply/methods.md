# 复测方法

## 内核和数据

在构建终端按[路径变量](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/methods.md#路径变量)说明设置 `KERNEL_SRC`，在包含该补丁的内核分支上查找目标提交。

```bash
cd "$KERNEL_SRC" &&
subject='smb/server: bound compound reply space for short reads' &&
target=$(git log -1 --format=%H --fixed-strings --grep="$subject" HEAD) &&
test -n "$target" && test "$(git show -s --format=%s "$target")" = "$subject"
```

- 使用两台 Fedora 40 x86_64 QEMU 虚拟机。smb client（192.168.53.108）使用 Linux CIFS，smb server（192.168.53.107）运行 ksmbd。将 Bash 脚本放入两台虚拟机可访问的空结果目录，与 SMB 共享分开。客户端使用 cifs-utils、coreutils、findutils、hyperfine 1.19 和 jq。
- 先测目标提交，再测父提交。在干净的源码树上执行 `git checkout --detach "$target"`，完成目标提交的测试后再用 `git checkout --detach "$target^1"` 切换到父提交。每次切换后，构建并部署内核和模块，再重启两台虚拟机。记录 boot_id，并用 /sys/kernel/notes 和 /sys/module 下的 Build ID 与构建结果核对。
- 在服务端将已有的 ext4 测试卷挂到 `/tmp/s_test`。首次执行 `bash server.sh create`，创建 5000 个 1067 字节的 MF 文件和空文件 `target`，核对每个文件的 SHA-256 后启动 ksmbd。使用 `server.sh` 指定的测试目录。切换内核时保留数据，确认无客户端再停止服务并卸载 ext4。第二次启动后挂载同一块卷，执行 `bash server.sh reuse` 校验原文件并启动服务。
- 两轮均使用原有的 ksmbd 配置。测试后客户端卸载共享，服务端确认无连接后执行 `bash server.sh cleanup`，再卸载测试卷。只移除这次创建的目标文件、MF 文件和空子目录。

## 客户端计时

在结果目录以 root 执行，第二版改用 `version=parent`。挂载前确认 `/mnt` 空闲。

```bash
set -o pipefail
version=target
server=192.168.53.107
read -rs -p 'SMB password ' PASSWD
echo
export PASSWD
bash client.sh "$server" "$version" pilot 1 2>&1 | tee "$version-pilot.log" &&
bash client.sh "$server" "$version" bench 12 2>&1 | tee "$version-bench.log"
unset PASSWD
```

两版都先挂载 `nounix`，再挂载 `posix`。用 findmnt 逐项核对 SMB 3.1.1、挂载模式、mfsymlinks、nohandlecache 和 actimeo=0。

1. 试跑时用独立的 tracefs 实例抽查一个链接的 `cifs:smb3_read_done`，删除该实例后再逐一核对全部 5000 个链接解析为 `target`。单遍预热 1 次、试跑 2 次。所有带 `pilot` 的结果都不计入正式耗时。
2. 在客户端本地 /tmp 生成重复 12 遍的文件名列表，使用 `hyperfine --shell=none --warmup 1 --runs 10` 测量 `xargs -a $list -n 5000 readlink --`。每轮启动 12 个串行的 readlink 进程，共执行 60000 次链接读取。计时包括进程启动和输出到 /dev/null，不包括生成列表、挂载、预热或跟踪。每组含预热应新增 660000 次 SMB READ。
3. 两版测试完成后，在结果目录执行 `bash summarize.sh` 核对每组 10 个计时样本、退出码、均值、中位数和 READ 计数，生成逐轮数据 `samples.csv` 和对比表 `summary.csv`。将每组耗时按升序排列，取第 5、6 项的平均值作为中位数。原始时间保留在 `*-bench-*.json` 中。

## 计时外抽样

在每版的两组正式测试结束后，在两台虚拟机的结果目录分别运行以下命令。两端使用相同的版本标记。控制台显示 WAIT 时，等另一端显示同名 DONE 后再回车，确保采样窗口与挂载、卸载互不重叠。同步逻辑在 `alloc-sync.sh` 中。

```bash
# smb server
bash alloc-server.sh "$version" | tee "$version-alloc-server.log"

# smb client
read -rs -p 'SMB password ' PASSWD
echo
export PASSWD
bash alloc-client.sh "$server" "$version" | tee "$version-alloc-client.log"
unset PASSWD
```

每种挂载先对普通空文件执行 10 次 stat，然后对 10 个 MF 链接执行 readlink。服务端在独立 tracefs 实例中用 `kmem:kmalloc` 记录 `smb2_allocate_rsp_buf()` 的申请大小，只保存 `bytes_req >= 1000` 的事件。各组申请序列见 `*.sizes`。
