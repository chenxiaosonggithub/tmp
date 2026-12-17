# 09 · 快照枚举

**Subject** `ksmbd: use small replies for snapshot and reparse point queries` · [补丁索引](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/README.md)

[复测步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/snapshot-reparse-reply/methods.md) · [配置](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/snapshot-reparse-reply/case.conf) · [客户端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/snapshot-reparse-reply/client.sh) · [服务端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/snapshot-reparse-reply/server.sh) · [测试程序](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/snapshot-reparse-reply/query.c) · [汇总脚本](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/snapshot-reparse-reply/summarize.py) · [全部用例](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/README.md)

每轮 N = 175,000 次。FSCTL_SRV_ENUM_SNAPS 返回 16 字节的空快照列表。

## 历史耗时

在两台 Fedora QEMU 上按原用例 07 对比了目标提交和父提交。下表沿用重排前的记录，本次整理未重新计时。两组中位数均缩短，其中一组的实测区间重叠。

| SMB 3.1.1 挂载 | 父提交中位数（秒） | 目标版中位数（秒） | 节省（秒） | 耗时降幅 | 三轮区间 |
| --- | ---: | ---: | ---: | ---: | --- |
| 非 POSIX（`nounix`） | 18.217 | 16.722 | +1.495 | +8.21% | 重叠 |
| POSIX（`posix`） | 18.105 | 16.766 | +1.339 | +7.40% | 分离 |

节省为父提交中位数减去目标版中位数，降幅为节省除以父提交中位数。按原始纳秒值计算，负值表示变慢。每版仅启动一次，实测区间分离也不能证明统计显著。

| 挂载 | 版本 | 第 1 轮（秒） | 第 2 轮（秒） | 第 3 轮（秒） |
| --- | --- | ---: | ---: | ---: |
| `nounix` | 父提交 | 17.109576358 | 18.217341909 | 18.231749213 |
| `nounix` | 目标版 | 17.114363384 | 16.722231348 | 15.142501614 |
| `posix` | 父提交 | 18.269168866 | 18.104668517 | 17.752142091 |
| `posix` | 目标版 | 16.765537932 | 16.950956877 | 16.619836839 |

## 单次内存申请

快照或重解析点，测枚举快照。复合请求的主响应缓冲区从 **16,516 B 降至 1,468 B**，少申请 15,048 B（91.11%）。客户端实际传入 `MaxOutputResponse = 16,384 - 880 - 124 = 15,380`。父提交为 `1,020 + ALIGN(112 + 15,380, 8) = 16,516`，新版的固定结果放得进小响应。

见 `fs/smb/client/smb2ops.c:1721`。用户态输出容量和线上 IOCTL 上限不同。 [内存统计口径](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/memory.md)

## 测试范围

使用对应版本的原生 CIFS 模块，挂载 `test`。 通过 `CIFS_QUERY_INFO` 发送包含 CREATE、QUERY_INFO 或 IOCTL、CLOSE 的复合请求。
