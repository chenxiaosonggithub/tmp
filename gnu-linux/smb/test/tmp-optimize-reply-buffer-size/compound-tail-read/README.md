# 08 · 复合请求末项 READ

**Subject** `ksmbd: skip the payload reservation for a final compound READ` · [补丁索引](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/README.md)

[复测步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/compound-tail-read/methods.md) · [配置](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/compound-tail-read/case.conf) · [客户端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/compound-tail-read/client.sh) · [服务端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/compound-tail-read/server.sh) · [测试程序](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/compound-tail-read/compound.c) · [汇总脚本](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/compound-tail-read/summarize.py) · [全部用例](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/README.md)

每轮 N = 180,000 次。定长 FILE_BASIC_INFORMATION 后接 256 KiB READ。检查末项短读返回完整的 4,096 个 A。只减少主响应预留，另行分配的数据缓冲区不计入节省量。

## 历史耗时

在两台 Fedora QEMU 上按原用例 06 对比了目标提交和父提交。下表沿用重排前的记录，本次整理未重新计时。两种挂载下，目标版最慢一轮均快于父提交最快一轮。

| SMB 3.1.1 挂载 | 父提交中位数（秒） | 目标版中位数（秒） | 节省（秒） | 耗时降幅 | 三轮区间 |
| --- | ---: | ---: | ---: | ---: | --- |
| 非 POSIX（`nounix`） | 16.572 | 14.115 | +2.457 | +14.83% | 分离 |
| POSIX（`posix`） | 16.124 | 14.113 | +2.011 | +12.47% | 分离 |

节省为父提交中位数减去目标版中位数，降幅为节省除以父提交中位数。按原始纳秒值计算，负值表示变慢。每版仅启动一次，实测区间分离也不能证明统计显著。

| 挂载 | 版本 | 第 1 轮（秒） | 第 2 轮（秒） | 第 3 轮（秒） |
| --- | --- | ---: | ---: | ---: |
| `nounix` | 父提交 | 16.727244458 | 16.022043330 | 16.572067639 |
| `nounix` | 目标版 | 14.276557119 | 14.114654171 | 13.894569171 |
| `posix` | 父提交 | 16.077920671 | 16.720704447 | 16.123825709 |
| `posix` | 目标版 | 14.396153975 | 13.827831663 | 14.113125334 |

## 单次内存申请

基本信息查询 + 末项 READ 256 KiB。复合请求的主响应缓冲区从 **262,676 B 降至 900 B**，少申请 261,776 B（99.66%）。父提交为 `4 + 448 + 80 + 262,144 = 262,676`，新版为 `4 + 448 + 448 = 900`。

末项 READ 的数据由单独的 iov 承载。本例两版都另配 256 KiB 数据缓冲。READ 后还有命令时要保留跨过数据的空间。 [内存统计口径](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/memory.md)

## 测试范围

挂载 `test`。两版加载同一份[复合请求测试模块](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/compound-tail-read/compound-client.diff)，只在 `/mnt/smb-compound-bench` 上构造指定组合。普通文件操作难以固定发出相同的请求链。
