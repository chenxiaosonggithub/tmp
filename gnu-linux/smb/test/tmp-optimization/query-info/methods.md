# CIFS 短 QUERY_INFO 请求 · 复测步骤

**Subject** `cifs: use small request buffers for short SMB2 QUERY_INFO`

[历史结果](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/query-info/README.md#历史结果) · [配置](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/query-info/case.conf) · [完整双机命令](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/info-methods.md)

## 准备本例

先按[双机准备](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/info-methods.md#1-准备独立工作目录)打开三个终端。在构建终端设置[路径变量](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/methods.md#路径变量)后执行以下命令。[prepare.sh](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/query-info/prepare.sh) 会复制本例的配置、脚本和 [C 源码](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/query-info/info.c)，生成独立工作目录。记下打印的 `guest` 路径。

```bash
cd "$KERNEL_SRC" &&
src="$SMB_TEST_DIR/tmp-optimization/query-info" &&
work=$(mktemp -d "$PWD/x86_64-build/info.XXXXXXXX") &&
d="$work/query-info" &&
bash "$src/prepare.sh" "$d" &&
echo "guest=$GUEST_BUILD_DIR/${work##*/}/query-info"
```

## 只检查脚本

在构建终端使用已有内核和模块，执行以下命令。

```bash
bash "$d/record-build.sh" smoke
```

按[双机步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/info-methods.md#2-启动客户端与服务端)启动 ksmbd，两端进入上面打印的目录，在客户端设置 `ip` 和 `PASSWD`。按[检查和清理](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/info-methods.md#3-只检查脚本和清理)执行，确认客户端输出 `PASS smoke query`。两种挂载各执行 10 次，不计时。

## 单补丁复测

从[准备本例](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/query-info/methods.md#准备本例)新建工作目录，跳过短检查。按[单补丁复测步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/info-methods.md#4-可选的单补丁复测)依次构建本例的目标提交和父提交。每轮执行 180,000 次操作，分别核验 `nounix` 和 `posix` 的 QUERY_INFO 计数。交替加载模块时使用 [paired.sh](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/query-info/paired.sh)，两版完成后用 [summarize.py](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/query-info/summarize.py) 汇总。

仅复算已有日志时，在本目录执行 `python3 -B summarize.py --history`，详见[复算历史日志](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/query-info/README.md#复算历史日志)。
