# 10 · 读取扩展属性

**Subject** `ksmbd: read extended attribute values directly into the reply` · [补丁索引](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/README.md)

[复测步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/ea-value/methods.md) · [配置](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/ea-value/case.conf) · [客户端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/ea-value/client.sh) · [服务端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/ea-value/server.sh) · [测试程序](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/ea-value/query.c) · [汇总脚本](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/ea-value/summarize.py) · [全部用例](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/README.md)

每轮 N = 165,000 次。每次 fgetxattr 读取 user.bench 的 3,072 个 E。检查内容和服务端 QUERY_INFO 请求数。

## 历史耗时

在两台 Fedora QEMU 上按原用例 14 对比了目标提交和父提交。下表沿用重排前的记录，本次整理未重新计时。两种挂载的中位数变化方向相反，不能认定两种挂载都稳定提速。

| SMB 3.1.1 挂载 | 父提交中位数（秒） | 目标版中位数（秒） | 节省（秒） | 耗时降幅 | 三轮区间 |
| --- | ---: | ---: | ---: | ---: | --- |
| 非 POSIX（`nounix`） | 16.450 | 14.602 | +1.848 | +11.23% | 重叠 |
| POSIX（`posix`） | 14.209 | 14.297 | -0.088 | -0.62% | 重叠 |

节省为父提交中位数减去目标版中位数，降幅为节省除以父提交中位数。按原始纳秒值计算，负值表示变慢。每版仅启动一次，实测区间分离也不能证明统计显著。

| 挂载 | 版本 | 第 1 轮（秒） | 第 2 轮（秒） | 第 3 轮（秒） |
| --- | --- | ---: | ---: | ---: |
| `nounix` | 父提交 | 14.335385185 | 16.551532325 | 16.450284804 |
| `nounix` | 目标版 | 14.557956778 | 15.464625596 | 14.602215381 |
| `posix` | 父提交 | 15.095996765 | 14.163620183 | 14.209436869 |
| `posix` | 目标版 | 15.022536735 | 13.892066861 | 14.297071706 |

## 单次内存申请

读 3 KiB 扩展属性，单个值的临时缓冲。本例指定的单块缓冲区从 **3,073 B 降至 0 B**，少申请 3,073 B（100.00%）。`fs/smb/server/smb2pdu.c:7474`，`smb2_get_ea()` 查长度后直接读入回复，省去每个属性值的 `长度 + 1` 字节临时分配及拷贝。

本例两版均有 16,476 B 主响应和属性名列表。多属性依次处理，累计申请量与同时占用量应分开计算。 [内存统计口径](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/memory.md)

## 测试范围

使用对应版本的原生 CIFS 模块，挂载 `test`。
