# SMB 缓冲区补丁测试目录

下表按重排后的用例顺序列出 15 个补丁。01～07 位于 `optimization/`，两种挂载的历史耗时降幅都超过 50%。08～15 位于 `tmp-optimization/`，按两种挂载降幅的算术平均值降序排列。

点击用例查看每轮数据和内存申请量，点击“步骤”查看复测方法。[双机操作](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/methods.md) · [单次内存申请变化](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/memory.md) · [补丁与用例对照表](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/cases.tsv)

| 顺序 | 用例 | Subject | 原编号 | 每轮次数 | nounix 降幅 | posix 降幅 | 平均降幅 | 复测 |
| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| 01 | [文件系统属性查询](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/short-name-reply/README.md) | `smb/server: use small compound replies for short name queries` | 01 | 165,000 | 68.76% | 64.87% | 66.82% | [步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/short-name-reply/methods.md) |
| 02 | [规范化名称查询](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/normalized-name-reply/README.md) | `smb/server: bound normalized name replies by OutputBufferLength` | 02 | 160,000 | 64.51% | 66.93% | 65.72% | [步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/normalized-name-reply/methods.md) |
| 03 | [安全描述符查询](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/compound-security-reply/README.md) | `smb/server: bound compound replies for security queries` | 04 | 155,000 | 66.29% | 68.25% | 67.27% | [步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/compound-security-reply/methods.md) |
| 04 | [双 FLUSH](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/fixed-compound-reply/README.md) | `smb/server: reserve small buffers for fixed-size replies in compounds` | 05 | 105,000 | 62.57% | 60.66% | 61.61% | [步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/fixed-compound-reply/methods.md) |
| 05 | [不支持的 FSCTL](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/unsupported-fsctl-reply/README.md) | `smb/server: use small error replies for unsupported FSCTLs` | 08 | 165,000 | 68.98% | 69.20% | 69.09% | [步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/unsupported-fsctl-reply/methods.md) |
| 06 | [五项复合请求](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/five-command-reply/README.md) | `smb/server: size five-command compounds for reparse point queries` | 09 | 180,000 | 66.95% | 65.16% | 66.06% | [步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/five-command-reply/methods.md) |
| 07 | [不支持的 QUERY_INFO 类](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/unsupported-query-info-reply/README.md) | `smb/server: shrink compound replies for unsupported QUERY_INFO classes` | 15 | 150,000 | 72.05% | 70.83% | 71.44% | [步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/unsupported-query-info-reply/methods.md) |
| 08 | [复合请求末项 READ](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/compound-tail-read/README.md) | `ksmbd: skip the payload reservation for a final compound READ` | 06 | 180,000 | 14.83% | 12.47% | 13.65% | [步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/compound-tail-read/methods.md) |
| 09 | [快照枚举](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/snapshot-reparse-reply/README.md) | `ksmbd: use small replies for snapshot and reparse point queries` | 07 | 175,000 | 8.21% | 7.40% | 7.80% | [步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/snapshot-reparse-reply/methods.md) |
| 10 | [读取扩展属性](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/ea-value/README.md) | `ksmbd: read extended attribute values directly into the reply` | 14 | 165,000 | 11.23% | -0.62% | 5.31% | [步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/ea-value/methods.md) |
| 11 | [4 MiB 压缩写](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/compression-sample/README.md) | `cifs: size the compression sample buffer for alternate blocks` | 12 | 2,900 | 5.73% | 3.41% | 4.57% | [步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/compression-sample/methods.md) |
| 12 | [完整文件信息查询](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/short-file-all-reply/README.md) | `ksmbd: limit compound FILE_ALL_INFORMATION replies to the output size` | 03 | 170,000 | 10.87% | -4.39% | 3.24% | [步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/short-file-all-reply/methods.md) |
| 13 | [命名流 READ](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/stream-read/README.md) | `ksmbd: reuse the stream xattr buffer for READ replies` | 13 | 115,000 | 0.33% | -0.69% | -0.18% | [步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/stream-read/methods.md) |
| 14 | [4 KiB 清零](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/zero-data/README.md) | `ksmbd: size the zero buffer to the FSCTL_SET_ZERO_DATA range` | 10 | 165,000 | -7.28% | 5.73% | -0.77% | [步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/zero-data/methods.md) |
| 15 | [取消稀疏标志](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/zero-holes/README.md) | `ksmbd: defer zero buffer allocation until the first hole` | 11 | 70,000 | -8.90% | 0.97% | -3.97% | [步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/zero-holes/methods.md) |

## 怎样使用

- 表中的 Subject 与各用例 README 一致。01～07 的补丁后来改过标题，复测仍使用 `case.conf` 中记录的目标提交和父提交。
- 每个目录的 `case.conf` 还记录工作负载编号、次数和历史测试的版本信息。`client.sh`、`server.sh`、`prepare.sh`、`measure.py`、`summarize.py` 和共享 C 源码使用相对软链接。请从具体补丁目录调用 [prepare.sh](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/prepare.sh)，它会复制本例需要的实际文件。
- 04、06、08 通过 [compound-client.diff](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/compound-client.diff) 构造固定请求链。13 的专用模块和辅助跟踪脚本只放在命名流目录。05、07 只测不支持的请求。
- 本机历史原始日志按用例放在各自的 `results/history/`，文件名沿用原编号。`V-T.log` 是版本 V 跑原用例 T 的记录，`.probe` 和 `.trace` 是独立的短检查。通用历史记录放在 `common/results/history/`。这些文件无需随 Git 分发，复测不读取它们。

## 历史数据范围

以上数字来自按原编号顺序进行的测试，重排后没有重新计时。共 16 个构建，每次都重启两台 Fedora QEMU，核对 `7.4.0-rc6+` 内核 notes、CIFS 和 ksmbd Build ID。服务端使用同一块 ext4 测试卷和同一份 ksmbd 配置。每个补丁都与测试时的父提交比较，每种挂载分别取 3 轮中位数，180 轮耗时为 12.260～50.111 秒。

在两种挂载下，01～08 各用例中目标提交最慢的一轮也快于父提交最快的一轮。09、11 各有一组区间重叠。10、12～15 的两种挂载方向不一致。样本有限，测试顺序、调度及缓存可能影响结果。不同用例的耗时或内存节省量不能相加。

## CIFS 短请求

这两个用例在同次开机中交替加载模块，分别测了 6 对数据。结果单独列在[历史记录](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/info-history.md)中。

- [`cifs: use small request buffers for short SMB2 SET_INFO`](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/set-info/README.md)
- [`cifs: use small request buffers for short SMB2 QUERY_INFO`](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/query-info/README.md)

从对应的用例目录运行 `prepare.sh`。两个目录通过相对软链接共用本目录的 `info-*.sh`、`info-summarize.py` 和 `info.c`。
