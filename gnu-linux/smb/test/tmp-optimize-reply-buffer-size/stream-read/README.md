# 13 · 命名流 READ

**Subject** `ksmbd: reuse the stream xattr buffer for READ replies` · [补丁索引](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/README.md)

[复测步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/stream-read/methods.md) · [配置](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/stream-read/case.conf) · [客户端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/stream-read/client.sh) · [服务端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/stream-read/server.sh) · [测试程序](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/stream-read/vfs.c) · [汇总脚本](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/stream-read/summarize.py) · [全部用例](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/README.md)

每轮 N = 115,000 次。每次从偏移 0 直接请求 4 MiB。命名流只有 1,024 个 S。检查每次短读、N 次 READ 和累计字节数。

## 历史耗时

在两台 Fedora QEMU 上按原用例 13 对比了目标提交和父提交。下表沿用重排前的记录，本次整理未重新计时。两种挂载的中位数变化方向相反，不能认定两种挂载都稳定提速。

| SMB 3.1.1 挂载 | 父提交中位数（秒） | 目标版中位数（秒） | 节省（秒） | 耗时降幅 | 三轮区间 |
| --- | ---: | ---: | ---: | ---: | --- |
| 非 POSIX（`nounix`） | 13.976 | 13.930 | +0.046 | +0.33% | 重叠 |
| POSIX（`posix`） | 13.677 | 13.771 | -0.094 | -0.69% | 重叠 |

节省为父提交中位数减去目标版中位数，降幅为节省除以父提交中位数。按原始纳秒值计算，负值表示变慢。每版仅启动一次，实测区间分离也不能证明统计显著。

| 挂载 | 版本 | 第 1 轮（秒） | 第 2 轮（秒） | 第 3 轮（秒） |
| --- | --- | ---: | ---: | ---: |
| `nounix` | 父提交 | 13.840751603 | 13.976192364 | 14.569262862 |
| `nounix` | 目标版 | 13.687573024 | 13.930146080 | 15.060440879 |
| `posix` | 父提交 | 13.365687300 | 14.823550084 | 13.677128588 |
| `posix` | 目标版 | 13.518336981 | 14.383154201 | 13.770826665 |

## 单次内存申请

读 1 KiB 命名流，请求 4 MiB，额外 READ 缓冲。本例指定的单块缓冲区从 **4,194,304 B 降至 0 B**，少申请 4,194,304 B（100.00%）。`fs/smb/server/smb2pdu.c:10568` 和 `vfs.c:266`，命名流不再按请求长度另申请 READ 缓冲，复用读出的扩展属性值，按实际返回长度做 8 B 对齐的 `krealloc`。

历史客户端跟踪确认每次请求 4 MiB。两版均有 1,025 B 的 xattr 申请，目标版省去额外的 4 MiB。普通文件 READ 不受影响。 [内存统计口径](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/memory.md)

## 测试范围

使用 `test3` 共享并启用 `streams_xattr`，增加 `nomapposix,noserverino,cache=none,rsize=4194304`。两版使用相同的[命名流测试模块](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/stream-read/stream-client.diff)。POSIX 挂载仍正常协商，仅在该测试路径上采用 Windows 风格打开和路径查询并省略 POSIX CREATE 上下文，避免把冒号当作普通文件名的一部分。结果只适用于命名流。
