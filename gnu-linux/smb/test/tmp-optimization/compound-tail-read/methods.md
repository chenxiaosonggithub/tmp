# 08 · 复合请求末项 READ · 复测步骤

[结果和内存分析](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/compound-tail-read/README.md) · [完整双机命令](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/methods.md) · [参数](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/compound-tail-read/case.conf)

| 项目 | 值 |
| --- | --- |
| 目标补丁 Subject | `ksmbd: skip the payload reservation for a final compound READ` |
| 对照版本 | 父提交 |
| 每轮操作 | `compound qread256 180000` |
| 工作负载 | `FILE_BASIC_INFORMATION + READ 256 KiB` |
| 固定次数 N | 180,000 |

`order=8` 是用例表中的顺序，`caseid=6` 是程序选择请求的固定编号。定长 FILE_BASIC_INFORMATION 后接 256 KiB READ。检查末项短读返回完整的 4,096 个 A。只减少主响应预留，另行分配的数据缓冲区不计入节省量。

挂载 `test`。两版加载同一份[复合请求测试模块](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/compound-tail-read/compound-client.diff)，只在 `/mnt/smb-compound-bench` 上构造指定组合。普通文件操作难以固定发出相同的请求链。

## 准备本例

在构建终端设置[路径变量](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/methods.md#路径变量)，确认两台客机都能通过 9p 访问 `x86_64-build/`，再执行以下命令。每次复测只需准备一次。

```bash
cd "$KERNEL_SRC" &&
src="$SMB_TEST_DIR/tmp-optimization/compound-tail-read" &&
work=$(mktemp -d "$PWD/x86_64-build/smb.XXXXXXXX") &&
d="$work/case" &&
bash "$src/prepare.sh" "$d" &&
echo "guest=$GUEST_BUILD_DIR/${work##*/}/case"
```

## 执行与核对

1. 从[选择内核](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/methods.md#选择内核)开始，按双机步骤准备本例所需模块，启动 smb server 和 smb client，设置 `tag`、`ip` 及 `PASSWD`。
2. 只检查脚本时用 `tag=smoke`。smb server 执行 `bash server.sh "$tag" create`，smb client 执行 `bash client.sh "$ip" "$tag" smoke`。两种挂载各跑 4 次，检查 `PASS smoke 6`，再按[清理步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/methods.md#每版清理和关机)执行 `cleanup`。
3. 正式复测使用新工作目录，按[双机步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/methods.md)保留两端日志。先测 `target` 再测 `parent`。两版分别用 `create` 和 `reuse`，保持相同的文件和挂载参数。关闭跟踪后执行 `bash client.sh "$ip" "$tag" test > "results/$tag.log" 2>&1`。每种挂载预检 12 次、预热 4,096 次，正式测 3 轮，每轮都必须超过 10 秒。
4. 两版完成后，在构建终端运行 `python3 "$d/summarize.py"` 和 `python3 "$d/report.py"`。确认 `results/samples.tsv` 有 12 条正式记录，`results/summary.tsv` 有两行结果，并恢复原分支。

可在内核根目录另跑 `bash "$src/../../optimization/common/check-local.sh" sizing`。覆盖范围见[局部检查](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/methods.md#局部检查)。
