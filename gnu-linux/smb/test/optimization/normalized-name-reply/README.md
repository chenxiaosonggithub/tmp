# 02 · 规范化名称查询

## 本轮复测 · `a842426e7138` 对比第一父提交 `53428764c8ee`

先测目标，再测父提交。每种模式预热后各测 5 轮，最短一轮 12.294 秒。表中为每轮耗时中位数，节省和降幅按未舍入值计算。

| 负载 | 模式 | 每轮次数 | 父版 (s) | 目标 (s) | 节省 (s) | 降幅 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 规范化名称 | nounix | 145,000 | 41.478 | 13.077 | 28.400 | 68.47% |
| 规范化名称 | posix | 145,000 | 41.023 | 14.730 | 26.293 | 64.09% |

计时结束后单独跟踪主响应缓冲区的申请量。两种模式下的字节数和降幅都与提交说明一致。

| 请求 | 父版 (B) | 目标 (B) | 降幅 |
| --- | ---: | ---: | ---: |
| CREATE + QUERY_INFO + CLOSE | 4,194,756 | 1,468 | 99.97% |
| QUERY_INFO | 4,194,752 | 448 | 99.99% |

[总报告](../retest/report.md#p11) · [复测步骤](../retest/README.md) · [计时原始记录](../retest/results/11-timing.zip) · [调试原始记录](../retest/results/11-memory.zip)

---

以下为历史记录及原有复测步骤。

**Subject** `smb/server: bound normalized name replies by OutputBufferLength` · [补丁索引](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/README.md)

[复测步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/normalized-name-reply/methods.md) · [配置](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/normalized-name-reply/case.conf) · [客户端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/normalized-name-reply/client.sh) · [服务端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/normalized-name-reply/server.sh) · [测试程序](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/normalized-name-reply/query.c) · [汇总脚本](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/normalized-name-reply/summarize.py) · [全部用例](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/README.md)

每轮 N = 160,000 次。类型 1、类 48、上限 128，核对规范化文件名和 UTF-16 长度。

## 历史耗时

在两台 Fedora QEMU 上按原用例 02 对比了目标提交和父提交。下表沿用重排前的记录，本次整理未重新计时。两种挂载下，目标版最慢一轮均快于父提交最快一轮。

| SMB 3.1.1 挂载 | 父提交中位数（秒） | 目标版中位数（秒） | 节省（秒） | 耗时降幅 | 三轮区间 |
| --- | ---: | ---: | ---: | ---: | --- |
| 非 POSIX（`nounix`） | 47.068 | 16.703 | +30.365 | +64.51% | 分离 |
| POSIX（`posix`） | 46.659 | 15.431 | +31.229 | +66.93% | 分离 |

节省为父提交中位数减去目标版中位数，降幅为节省除以父提交中位数。按原始纳秒值计算，负值表示变慢。每版仅启动一次，实测区间分离也不能证明统计显著。

| 挂载 | 版本 | 第 1 轮（秒） | 第 2 轮（秒） | 第 3 轮（秒） |
| --- | --- | ---: | ---: | ---: |
| `nounix` | 父提交 | 47.817849845 | 47.068273939 | 46.016312054 |
| `nounix` | 目标版 | 14.914723648 | 17.926190320 | 16.703469032 |
| `posix` | 父提交 | 46.659249258 | 46.737208888 | 45.800487502 |
| `posix` | 目标版 | 15.749970192 | 15.430582071 | 13.783705859 |

## 单次内存申请

规范化名称，上限 128 B。复合请求的主响应缓冲区从 **4,194,756 B 降至 1,468 B**，少申请 4,193,288 B（99.97%）。中间项按 `72 + min(输出上限, 事务上限)` 计，再应用小响应下限和对齐。128 B 输出上限落到 448 B。

若输出上限为 16 KiB，整条链为 17,476 B。独立规范化名称查询的主缓冲由 4,194,752 B 降至 448 B。 [内存统计口径](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/memory.md)

## 测试范围

使用对应版本的原生 CIFS 模块，挂载 `test`。 通过 `CIFS_QUERY_INFO` 发送包含 CREATE、QUERY_INFO 或 IOCTL、CLOSE 的复合请求。
