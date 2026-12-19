# 单次内存申请变化

对每个补丁，比较目标提交与父提交在同一测试请求中的内存申请量。单位为字节，`nounix` 和 `posix` 的计算相同。点击用例查看计算式及适用条件。

| 顺序 | 用例 | 缓冲区或测试路径 | 父提交 | 目标提交 | 少申请 | 降幅 |
| ---: | --- | --- | ---: | ---: | ---: | ---: |
| 01 | [文件系统属性查询](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/short-name-reply/README.md) | 文件系统属性、卷信息、短文件名，测 FS_ATTRIBUTE | 4,194,756 | 1,468 | 4,193,288 | 99.97% |
| 02 | [规范化名称查询](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/normalized-name-reply/README.md) | 规范化名称，上限 128 B | 4,194,756 | 1,468 | 4,193,288 | 99.97% |
| 03 | [安全描述符查询](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/compound-security-reply/README.md) | 安全描述符，含 DACL，上限 16 KiB | 4,194,756 | 17,476 | 4,177,280 | 99.58% |
| 04 | [双 FLUSH](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/fixed-compound-reply/README.md) | 固定响应命令，测 FLUSH + FLUSH | 4,194,756 | 900 | 4,193,856 | 99.98% |
| 05 | [不支持的 FSCTL](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/unsupported-fsctl-reply/README.md) | 错误响应，测 FSCTL_LMR_REQUEST_RESILIENCY | 4,194,756 | 1,468 | 4,193,288 | 99.97% |
| 06 | [五项复合请求](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/five-command-reply/README.md) | 五项复合请求，测五次基本信息查询 | 4,194,756 | 2,244 | 4,192,512 | 99.95% |
| 07 | [不支持的 QUERY_INFO 类](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/unsupported-query-info-reply/README.md) | 不支持的查询类，测 FILE_ID_INFORMATION | 4,194,756 | 1,468 | 4,193,288 | 99.97% |
| 08 | [复合请求末项 READ](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/compound-tail-read/README.md) | 基本信息查询 + 末项 READ 256 KiB | 262,676 | 900 | 261,776 | 99.66% |
| 09 | [快照枚举](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/snapshot-reparse-reply/README.md) | 快照或重解析点，测枚举快照 | 16,516 | 1,468 | 15,048 | 91.11% |
| 10 | [读取扩展属性](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/ea-value/README.md) | 读 3 KiB 扩展属性，单个值的临时缓冲 | 3,073 | 0 | 3,073 | 100.00% |
| 11 | [4 MiB 压缩写](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/compression-sample/README.md) | CIFS 写入 4 MiB，压缩采样缓冲 | 4,194,304 | 2,097,152 | 2,097,152 | 50.00% |
| 12 | [完整文件信息查询](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/short-file-all-reply/README.md) | FILE_ALL_INFORMATION，上限 256 B | 9,388 | 1,468 | 7,920 | 84.36% |
| 13 | [命名流 READ](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/stream-read/README.md) | 读 1 KiB 命名流，请求 4 MiB，额外 READ 缓冲 | 4,194,304 | 0 | 4,194,304 | 100.00% |
| 14 | [4 KiB 清零](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/zero-data/README.md) | 非稀疏文件清零 4 KiB，清零缓冲 | 65,536 | 4,096 | 61,440 | 93.75% |
| 15 | [取消稀疏标志](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/zero-holes/README.md) | 无洞文件取消稀疏标志，清零缓冲 | 65,536 | 0 | 65,536 | 100.00% |

## 计算口径

01～09、12 按整条复合请求主响应缓冲区计算。10、11、13～15 只计表中点名的缓冲区。0 表示该笔独立申请已省去。计算使用分配函数的参数和历史跟踪中的 `bytes_req`，不含分配器取整、对象生命周期、网络缓存和页缓存，不能推算整机峰值降幅。源码行号以应用全部补丁后的文件树为准。这棵文件树在重排前后相同。

- `fs/smb/server/smb2pdu.c` 中的 `smb2_compound_rsp_size()` 先计 4 B 前缀，各项响应上界按 8 B 对齐。小响应占 `ALIGN(448 - 4, 8) = 448` B。SMB 3.1.1 的 CREATE 占 568 B，见 `fs/smb/server/smb2ops.c` 中的 `SMB311_CREATE_RSP_SIZE`。
- `smb2_allocate_rsp_buf()` 在 4 MiB 事务上限下回退到 `4,194,304 + 448`，复合请求末尾再补 4 B，合计 4,194,756 B。独立请求没有这 4 B。
- 01、02、03、05、07、09、12 均为 CREATE + 查询或 IOCTL + CLOSE。固定部分为 `4 + 568 + 448 = 1,020` B。中间项降为小响应时整条链占 1,468 B。
- 原名称测试覆盖 11,408 个请求，其中 10,770 次截断，复合响应中非零对齐填充为 0。另有 120 个分配用例和每版 184 条复合链检查。局部检查不计入耗时。

[测试目录](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/README.md) · [局部检查](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/methods.md#局部检查)
