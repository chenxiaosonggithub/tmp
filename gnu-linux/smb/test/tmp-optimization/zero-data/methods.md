# 14 · 4 KiB 清零 · 复测步骤

[结果和内存分析](README.md) · [完整双机命令](../../optimization/common/methods.md) · [参数](case.conf)

| 项目 | 值 |
| --- | --- |
| 目标补丁 Subject | `ksmbd: size the zero buffer to the FSCTL_SET_ZERO_DATA range` |
| 对照版本 | 父提交 |
| 每轮操作 | `vfs 10 /mnt/smb-zero 165000` |
| 工作负载 | `FSCTL_SET_ZERO_DATA` |
| 固定次数 N | 165,000 |

`order=14` 是用例表中的顺序，`caseid=10` 是程序选择请求的固定编号。对已分配的普通 8 KiB 文件执行 FSCTL_SET_ZERO_DATA，范围 [0,4096)。前半段预置为零，后半段全 Z，复测不改变字节内容。

使用对应版本的原生 CIFS 模块，挂载 `test`。 通过 `CIFS_QUERY_INFO` 发送包含 CREATE、QUERY_INFO 或 IOCTL、CLOSE 的复合请求。

## 准备本例

在 ai-build 终端执行一次。先确认 `x86_64-build` 已存在。工作目录通过 9p 与两台客机共享。

```bash
cd /home/chenxiaosong/code/kernel-for-ai
src=/home/chenxiaosong/code/tmp/gnu-linux/smb/test/tmp-optimization/zero-data
work=$(mktemp -d "$PWD/x86_64-build/smb.XXXXXXXX") && d="$work/case"
bash "$src/prepare.sh" "$d" && echo "/tmp/9p/${work##*/}/case"
```

## 执行与核对

1. 从[选择内核](../../optimization/common/methods.md#选择内核)开始，按双机步骤准备本例所需模块，启动 smb server 和 smb client，设置 `tag`、`ip` 及 `PASSWD`。
2. 只检查脚本时用 `tag=smoke`。smb server 执行 `bash server.sh "$tag" create`，smb client 执行 `bash client.sh "$ip" "$tag" smoke`。两种挂载各跑 4 次，检查 `PASS smoke 10`，再按[清理步骤](../../optimization/common/methods.md#每版清理和关机)执行 `cleanup`。
3. 正式复测使用新工作目录，按[双机步骤](../../optimization/common/methods.md)保留两端日志。先测 `target` 再测 `parent`。两版分别用 `create` 和 `reuse`，保持相同的文件和挂载参数。关闭跟踪后执行 `bash client.sh "$ip" "$tag" test > "results/$tag.log" 2>&1`。每种挂载预检 12 次、预热 4,096 次，正式测 3 轮，每轮都必须超过 10 秒。
4. 两版完成后，在 ai-build 运行 `python3 "$d/summarize.py"` 和 `python3 "$d/report.py"`。确认 `results/samples.tsv` 有 12 条正式记录，`results/summary.tsv` 有两行结果，并恢复原分支。

可在内核根目录另跑 `bash "$src/../../optimization/common/check-local.sh" zero`。覆盖范围见[局部检查](../../optimization/common/methods.md#局部检查)。
