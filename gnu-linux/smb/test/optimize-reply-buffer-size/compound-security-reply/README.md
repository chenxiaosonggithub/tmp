# 03 · 安全描述符查询

## 本轮复测 · `3db7489f1ca1` 对比第一父提交 `a842426e7138`

先测目标，再测父提交。每种模式预热后各测 5 轮，最短一轮 12.195 秒。表中为每轮耗时中位数，节省和降幅按未舍入值计算。

| 负载 | 模式 | 每轮次数 | 父版 (s) | 目标 (s) | 节省 (s) | 降幅 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 复合安全查询 | nounix | 140,000 | 41.032 | 13.784 | 27.248 | 66.41% |
| 复合安全查询 | posix | 140,000 | 40.822 | 13.289 | 27.533 | 67.45% |

计时结束后单独跟踪主响应缓冲区的申请量。两种模式下的字节数和降幅都与提交说明一致。

| 请求 | 父版 (B) | 目标 (B) | 降幅 |
| --- | ---: | ---: | ---: |
| CREATE + QUERY_INFO + CLOSE | 4,194,756 | 17,476 | 99.58% |
| CREATE + QUERY_INFO | 4,194,756 | 1,020 | 99.98% |

[总报告](../retest/report.md#p12) · [复测步骤](../retest/README.md) · [计时原始记录](../retest/results/12-timing.zip) · [调试原始记录](../retest/results/12-memory.zip)

---

以下为历史记录及原有复测步骤。

**Subject** `smb/server: bound compound replies for security queries` · [补丁索引](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/README.md)

[复测步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/compound-security-reply/methods.md) · [配置](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/compound-security-reply/case.conf) · [客户端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/compound-security-reply/client.sh) · [服务端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/compound-security-reply/server.sh) · [测试程序](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/compound-security-reply/query.c) · [汇总脚本](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/compound-security-reply/summarize.py) · [全部用例](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/README.md)

每轮 N = 155,000 次。类型 3，附加信息 7，输出上限 16 KiB，检查 owner、group、DACL 的偏移和返回字节。

## 历史耗时

在两台 Fedora QEMU 上按原用例 04 对比了目标提交和父提交。下表沿用重排前的记录，本次整理未重新计时。两种挂载下，目标版最慢一轮均快于父提交最快一轮。

| SMB 3.1.1 挂载 | 父提交中位数（秒） | 目标版中位数（秒） | 节省（秒） | 耗时降幅 | 三轮区间 |
| --- | ---: | ---: | ---: | ---: | --- |
| 非 POSIX（`nounix`） | 45.722 | 15.413 | +30.309 | +66.29% | 分离 |
| POSIX（`posix`） | 46.936 | 14.903 | +32.033 | +68.25% | 分离 |

节省为父提交中位数减去目标版中位数，降幅为节省除以父提交中位数。按原始纳秒值计算，负值表示变慢。每版仅启动一次，实测区间分离也不能证明统计显著。

| 挂载 | 版本 | 第 1 轮（秒） | 第 2 轮（秒） | 第 3 轮（秒） |
| --- | --- | ---: | ---: | ---: |
| `nounix` | 父提交 | 45.721996825 | 46.971882357 | 45.614308831 |
| `nounix` | 目标版 | 16.362761455 | 15.413457770 | 14.070050153 |
| `posix` | 父提交 | 45.482992468 | 47.048024664 | 46.935728339 |
| `posix` | 目标版 | 14.902883940 | 14.778238684 | 15.630788734 |

## 单次内存申请

安全描述符，含 DACL，上限 16 KiB。复合请求的主响应缓冲区从 **4,194,756 B 降至 17,476 B**，少申请 4,177,280 B（99.58%）。16 KiB 上限、含 DACL 且后接 CLOSE 时为 `1,020 + 72 + 16,384 = 17,476`。

描述符本身单独分配。安全查询位于末项时无需为下一个头预留描述符长度，CREATE + 安全查询仅需 1,020 B。 [内存统计口径](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/memory.md)

## 测试范围

使用对应版本的原生 CIFS 模块，挂载 `test`。 通过 `CIFS_QUERY_INFO` 发送包含 CREATE、QUERY_INFO 或 IOCTL、CLOSE 的复合请求。
