# 06 · 五项复合请求 · 复测步骤

[结果和内存分析](README.md) · [完整双机命令](../common/methods.md) · [参数](case.conf)

| 项目 | 值 |
| --- | --- |
| 目标补丁 Subject | `smb/server: size five-command compounds for reparse point queries` |
| 对照版本 | 父提交 |
| 每轮操作 | `compound query5 180000` |
| 工作负载 | `5 x FILE_BASIC_INFORMATION` |
| 固定次数 N | 180,000 |

`order=6` 是用例表中的顺序，`caseid=9` 是程序选择请求的固定编号。一个包内发五项 FILE_BASIC_INFORMATION，检查所有响应及 5 × N 次查询。该用例隔离扫描上限，与重解析点五项链走同一分配分支。

挂载 `test`。两版加载同一份[复合请求测试模块](compound-client.diff)，只在 `/mnt/smb-compound-bench` 上构造指定组合。普通文件操作难以固定发出相同的请求链。

## 准备本例

在 ai-build 终端执行一次。先确认 `x86_64-build` 已存在。工作目录通过 9p 与两台客机共享。

```bash
cd /home/chenxiaosong/code/kernel-for-ai
src=/home/chenxiaosong/code/tmp/gnu-linux/smb/test/optimization/five-command-reply
work=$(mktemp -d "$PWD/x86_64-build/smb.XXXXXXXX") && d="$work/case"
bash "$src/prepare.sh" "$d" && echo "/tmp/9p/${work##*/}/case"
```

## 执行与核对

1. 从[选择内核](../common/methods.md#选择内核)开始，按双机步骤准备本例所需模块，启动 smb server 和 smb client，设置 `tag`、`ip` 及 `PASSWD`。
2. 只检查脚本时用 `tag=smoke`。smb server 执行 `bash server.sh "$tag" create`，smb client 执行 `bash client.sh "$ip" "$tag" smoke`。两种挂载各跑 4 次，检查 `PASS smoke 9`，再按[清理步骤](../common/methods.md#每版清理和关机)执行 `cleanup`。
3. 正式复测使用新工作目录，按[双机步骤](../common/methods.md)保留两端日志。先测 `target` 再测 `parent`。两版分别用 `create` 和 `reuse`，保持相同的文件和挂载参数。关闭跟踪后执行 `bash client.sh "$ip" "$tag" test > "results/$tag.log" 2>&1`。每种挂载预检 12 次、预热 4,096 次，正式测 3 轮，每轮都必须超过 10 秒。
4. 两版完成后，在 ai-build 运行 `python3 "$d/summarize.py"` 和 `python3 "$d/report.py"`。确认 `results/samples.tsv` 有 12 条正式记录，`results/summary.tsv` 有两行结果，并恢复原分支。

可在内核根目录另跑 `bash "$src/../common/check-local.sh" sizing`。覆盖范围见[局部检查](../common/methods.md#局部检查)。
