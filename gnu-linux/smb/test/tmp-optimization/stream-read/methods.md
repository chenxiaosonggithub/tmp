# 13 · 命名流 READ · 复测步骤

[结果和内存分析](README.md) · [完整双机命令](../../optimization/common/methods.md) · [参数](case.conf)

| 项目 | 值 |
| --- | --- |
| 目标补丁 Subject | `ksmbd: reuse the stream xattr buffer for READ replies` |
| 对照版本 | 父提交 |
| 每轮操作 | `vfs 13 /mnt/smb-ads:bench 115000` |
| 工作负载 | `ADS read 4 MiB` |
| 固定次数 N | 115,000 |

`order=13` 是用例表中的顺序，`caseid=13` 是程序选择请求的固定编号。每次从偏移 0 直接请求 4 MiB。命名流只有 1,024 个 S。检查每次短读、N 次 READ 和累计字节数。

使用 `test3` 共享并启用 `streams_xattr`，增加 `nomapposix,noserverino,cache=none,rsize=4194304`。两版使用相同的[命名流测试模块](stream-client.diff)。POSIX 挂载仍正常协商，仅在该测试路径上采用 Windows 风格打开和路径查询并省略 POSIX CREATE 上下文，避免把冒号当作普通文件名的一部分。结果只适用于命名流。

## 准备本例

在 ai-build 终端执行一次。先确认 `x86_64-build` 已存在。工作目录通过 9p 与两台客机共享。

```bash
cd /home/chenxiaosong/code/kernel-for-ai
src=/home/chenxiaosong/code/tmp/gnu-linux/smb/test/tmp-optimization/stream-read
work=$(mktemp -d "$PWD/x86_64-build/smb.XXXXXXXX") && d="$work/case"
bash "$src/prepare.sh" "$d" && echo "/tmp/9p/${work##*/}/case"
```

## 执行与核对

1. 从[选择内核](../../optimization/common/methods.md#选择内核)开始，按双机步骤准备本例所需模块，启动 smb server 和 smb client，设置 `tag`、`ip` 及 `PASSWD`。
2. 只检查脚本时用 `tag=smoke`。smb server 执行 `bash server.sh "$tag" create`，smb client 执行 `bash client.sh "$ip" "$tag" smoke`。两种挂载各跑 4 次，检查 `PASS smoke 13`，再按[清理步骤](../../optimization/common/methods.md#每版清理和关机)执行 `cleanup`。
3. 正式复测使用新工作目录，按[双机步骤](../../optimization/common/methods.md)保留两端日志。先测 `target` 再测 `parent`。两版分别用 `create` 和 `reuse`，保持相同的文件和挂载参数。关闭跟踪后执行 `bash client.sh "$ip" "$tag" test > "results/$tag.log" 2>&1`。每种挂载预检 12 次、预热 4,096 次，正式测 3 轮，每轮都必须超过 10 秒。
4. 两版完成后，在 ai-build 运行 `python3 "$d/summarize.py"` 和 `python3 "$d/report.py"`。确认 `results/samples.tsv` 有 12 条正式记录，`results/summary.tsv` 有两行结果，并恢复原分支。

## 单独确认 READ 长度

在通用短检查停止跟踪后、卸载服务端测试卷前，按顺序在两个终端运行 [stream-probe.sh](stream-probe.sh)。两端沿用相同的 `tag`。该步骤不计时。

```bash
# smb server
bash stream-probe.sh "$tag" start
# smb client
bash stream-probe.sh "$tag" client "$ip"
# smb server
bash stream-probe.sh "$tag" stop
```

`results/$tag-stream-client.trace` 应合计 8 次 `offset=0x0 len=0x400000`。在 `results/$tag-stream-server.trace` 核对 `smb2_alloc_read_buf`。历史跟踪每版用了 40 次请求，父提交有 40 次 4 MiB 申请，目标版省去了这 40 次。

可在内核根目录另跑 `bash "$src/../../optimization/common/check-local.sh" stream`。覆盖范围见[局部检查](../../optimization/common/methods.md#局部检查)。
