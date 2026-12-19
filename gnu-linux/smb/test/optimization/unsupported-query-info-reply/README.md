# 07 · 不支持的 QUERY_INFO 类

## 本轮复测 · `1c742d48753f` 对比第一父提交 `9833b10ce661`

先测目标，再测父提交。每种模式预热后各测 5 轮，最短一轮 13.529 秒。表中为每轮耗时中位数，节省和降幅按未舍入值计算。

| 负载 | 模式 | 每轮次数 | 父版 (s) | 目标 (s) | 节省 (s) | 降幅 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 不支持的查询类 | nounix | 155,000 | 43.302 | 14.018 | 29.284 | 67.63% |
| 不支持的查询类 | posix | 155,000 | 43.700 | 13.913 | 29.786 | 68.16% |

计时结束后单独跟踪主响应缓冲区的申请量。两种模式下的字节数和降幅都与提交说明一致。

| 请求 | 父版 (B) | 目标 (B) | 降幅 |
| --- | ---: | ---: | ---: |
| CREATE + QUERY_INFO + CLOSE | 4,194,756 | 1,468 | 99.97% |

[总报告](../retest/report.md#p16) · [复测步骤](../retest/README.md) · [计时原始记录](../retest/results/16-timing.zip) · [调试原始记录](../retest/results/16-memory.zip)

---

以下为历史记录及原有复测步骤。

**Subject** `smb/server: shrink compound replies for unsupported QUERY_INFO classes` · [补丁索引](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/README.md)

[复测步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/unsupported-query-info-reply/methods.md) · [配置](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/unsupported-query-info-reply/case.conf) · [客户端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/unsupported-query-info-reply/client.sh) · [服务端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/unsupported-query-info-reply/server.sh) · [测试程序](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/unsupported-query-info-reply/query.c) · [汇总脚本](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/unsupported-query-info-reply/summarize.py) · [全部用例](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/README.md)

每轮 N = 150,000 次。以 64 字节上限请求类型 1、类 59。ksmbd 未实现该类，Linux 每次返回 EIO。只测此错误响应。

## 历史耗时

在两台 Fedora QEMU 上按原用例 15 对比了目标提交和父提交。下表沿用重排前的记录，本次整理未重新计时。本例只测错误响应，不能据此推断成功请求的性能。

| SMB 3.1.1 挂载 | 父提交中位数（秒） | 目标版中位数（秒） | 节省（秒） | 耗时降幅 | 三轮区间 |
| --- | ---: | ---: | ---: | ---: | --- |
| 非 POSIX（`nounix`） | 44.350 | 12.394 | +31.956 | +72.05% | 分离 |
| POSIX（`posix`） | 44.207 | 12.895 | +31.312 | +70.83% | 分离 |

节省为父提交中位数减去目标版中位数，降幅为节省除以父提交中位数。按原始纳秒值计算，负值表示变慢。每版仅启动一次，实测区间分离也不能证明统计显著。

| 挂载 | 版本 | 第 1 轮（秒） | 第 2 轮（秒） | 第 3 轮（秒） |
| --- | --- | ---: | ---: | ---: |
| `nounix` | 父提交 | 45.561551441 | 44.349585361 | 43.686829175 |
| `nounix` | 目标版 | 12.754706007 | 12.393791057 | 12.319392649 |
| `posix` | 父提交 | 44.240940508 | 44.207019827 | 44.201795181 |
| `posix` | 目标版 | 13.384076385 | 12.644633647 | 12.894628298 |

## 单次内存申请

不支持的查询类，测 FILE_ID_INFORMATION。复合请求的主响应缓冲区从 **4,194,756 B 降至 1,468 B**，少申请 4,193,288 B（99.97%）。`smb2_query_info_rsp_bound()` 对短结果或不支持的类采用小响应。

本例测错误响应。未知 SMB 命令仍可触发大缓冲区回退。 [内存统计口径](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/memory.md)

## 测试范围

使用对应版本的原生 CIFS 模块，挂载 `test`。 通过 `CIFS_QUERY_INFO` 发送包含 CREATE、QUERY_INFO 或 IOCTL、CLOSE 的复合请求。
