# 05 · 不支持的 FSCTL

## 本轮复测 · `fd22359be93e` 对比第一父提交 `caddd1395411`

先测目标，再测父提交。每种模式预热后各测 5 轮，最短一轮 13.245 秒。表中为每轮耗时中位数，节省和降幅按未舍入值计算。

| 负载 | 模式 | 每轮次数 | 父版 (s) | 目标 (s) | 节省 (s) | 降幅 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 不支持的 FSCTL | nounix | 150,000 | 42.837 | 15.079 | 27.758 | 64.80% |
| 不支持的 FSCTL | posix | 150,000 | 42.450 | 13.829 | 28.621 | 67.42% |

计时结束后单独跟踪主响应缓冲区的申请量。两种模式下的字节数和降幅都与提交说明一致。

| 请求 | 父版 (B) | 目标 (B) | 降幅 |
| --- | ---: | ---: | ---: |
| CREATE + IOCTL + CLOSE | 4,194,756 | 1,468 | 99.97% |
| IOCTL | 4,194,752 | 448 | 99.99% |

[总报告](../retest/report.md#p14) · [复测步骤](../retest/README.md) · [计时原始记录](../retest/results/14-timing.zip) · [调试原始记录](../retest/results/14-memory.zip)

---

以下为历史记录及原有复测步骤。

**Subject** `smb/server: use small error replies for unsupported FSCTLs` · [补丁索引](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/README.md)

[复测步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/unsupported-fsctl-reply/methods.md) · [配置](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/unsupported-fsctl-reply/case.conf) · [客户端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/unsupported-fsctl-reply/client.sh) · [服务端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/unsupported-fsctl-reply/server.sh) · [测试程序](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/unsupported-fsctl-reply/query.c) · [汇总脚本](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/unsupported-fsctl-reply/summarize.py) · [全部用例](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/README.md)

每轮 N = 165,000 次。FSCTL_LMR_REQUEST_RESILIENCY，每次得到预期的 EOPNOTSUPP。测的是拒绝请求的开销。

## 历史耗时

在两台 Fedora QEMU 上按原用例 08 对比了目标提交和父提交。下表沿用重排前的记录，本次整理未重新计时。本例只测错误响应，不能据此推断成功请求的性能。

| SMB 3.1.1 挂载 | 父提交中位数（秒） | 目标版中位数（秒） | 节省（秒） | 耗时降幅 | 三轮区间 |
| --- | ---: | ---: | ---: | ---: | --- |
| 非 POSIX（`nounix`） | 47.208 | 14.644 | +32.564 | +68.98% | 分离 |
| POSIX（`posix`） | 49.029 | 15.099 | +33.930 | +69.20% | 分离 |

节省为父提交中位数减去目标版中位数，降幅为节省除以父提交中位数。按原始纳秒值计算，负值表示变慢。每版仅启动一次，实测区间分离也不能证明统计显著。

| 挂载 | 版本 | 第 1 轮（秒） | 第 2 轮（秒） | 第 3 轮（秒） |
| --- | --- | ---: | ---: | ---: |
| `nounix` | 父提交 | 46.235703492 | 47.801315143 | 47.207803885 |
| `nounix` | 目标版 | 14.643633904 | 15.050748661 | 14.568411733 |
| `posix` | 父提交 | 47.651368669 | 49.029089845 | 50.020233289 |
| `posix` | 目标版 | 15.772112669 | 15.098902330 | 13.781633674 |

## 单次内存申请

错误响应，测 FSCTL_LMR_REQUEST_RESILIENCY。复合请求的主响应缓冲区从 **4,194,756 B 降至 1,468 B**，少申请 4,193,288 B（99.97%）。`smb2_ioctl_rsp_bound()` 识别明确只返回错误的控制码，按小响应预留。

本次测 FSCTL_LMR_REQUEST_RESILIENCY。未识别的控制码仍可能回退。 [内存统计口径](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/memory.md)

## 测试范围

使用对应版本的原生 CIFS 模块，挂载 `test`。 通过 `CIFS_QUERY_INFO` 发送包含 CREATE、QUERY_INFO 或 IOCTL、CLOSE 的复合请求。
