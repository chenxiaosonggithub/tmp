# 04 · 双 FLUSH

## 本轮复测 · `caddd1395411` 对比第一父提交 `3db7489f1ca1`

先测目标，再测父提交。每种模式预热后各测 5 轮，最短一轮 15.067 秒。表中为每轮耗时中位数，节省和降幅按未舍入值计算。

| 负载 | 模式 | 每轮次数 | 父版 (s) | 目标 (s) | 节省 (s) | 降幅 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 双 FLUSH | nounix | 120,000 | 38.224 | 15.810 | 22.414 | 58.64% |
| 双 FLUSH | posix | 120,000 | 38.291 | 15.624 | 22.667 | 59.20% |

计时结束后单独跟踪主响应缓冲区的申请量。两种模式下的字节数和降幅都与提交说明一致。

| 请求 | 父版 (B) | 目标 (B) | 降幅 |
| --- | ---: | ---: | ---: |
| FLUSH + FLUSH | 4,194,756 | 900 | 99.98% |

[总报告](../retest/report.md#p13) · [复测步骤](../retest/README.md) · [计时原始记录](../retest/results/13-timing.zip) · [调试原始记录](../retest/results/13-memory.zip)

---

以下为历史记录及原有复测步骤。

**Subject** `smb/server: reserve small buffers for fixed-size replies in compounds` · [补丁索引](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/README.md)

[复测步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/fixed-compound-reply/methods.md) · [配置](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/fixed-compound-reply/case.conf) · [客户端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/fixed-compound-reply/client.sh) · [服务端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/fixed-compound-reply/server.sh) · [测试程序](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/fixed-compound-reply/compound.c) · [汇总脚本](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/fixed-compound-reply/summarize.py) · [全部用例](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/README.md)

每轮 N = 105,000 次。对同一打开句柄发送两项 FLUSH，检查两个响应和 2 × N 次 Flushes。

## 历史耗时

在两台 Fedora QEMU 上按原用例 05 对比了目标提交和父提交。下表沿用重排前的记录，本次整理未重新计时。两种挂载下，目标版最慢一轮均快于父提交最快一轮。

| SMB 3.1.1 挂载 | 父提交中位数（秒） | 目标版中位数（秒） | 节省（秒） | 耗时降幅 | 三轮区间 |
| --- | ---: | ---: | ---: | ---: | --- |
| 非 POSIX（`nounix`） | 33.606 | 12.580 | +21.026 | +62.57% | 分离 |
| POSIX（`posix`） | 33.195 | 13.058 | +20.136 | +60.66% | 分离 |

节省为父提交中位数减去目标版中位数，降幅为节省除以父提交中位数。按原始纳秒值计算，负值表示变慢。每版仅启动一次，实测区间分离也不能证明统计显著。

| 挂载 | 版本 | 第 1 轮（秒） | 第 2 轮（秒） | 第 3 轮（秒） |
| --- | --- | ---: | ---: | ---: |
| `nounix` | 父提交 | 34.378539024 | 33.606162502 | 33.118133664 |
| `nounix` | 目标版 | 13.637535381 | 12.579805583 | 12.259697516 |
| `posix` | 父提交 | 33.194565294 | 32.096418612 | 33.376046919 |
| `posix` | 目标版 | 12.851489257 | 13.058216162 | 13.468572620 |

## 单次内存申请

固定响应命令，测 FLUSH + FLUSH。复合请求的主响应缓冲区从 **4,194,756 B 降至 900 B**，少申请 4,193,856 B（99.98%）。`smb2_rsp_bound()` 识别 FLUSH 等定长回复，双 FLUSH 为 `4 + 2 × 448 = 900`。

多加一项小响应再增加 448 B。 [内存统计口径](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/memory.md)

## 测试范围

挂载 `test`。两版加载同一份[复合请求测试模块](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/fixed-compound-reply/compound-client.diff)，只在 `/mnt/smb-compound-bench` 上构造指定组合。普通文件操作难以固定发出相同的请求链。
