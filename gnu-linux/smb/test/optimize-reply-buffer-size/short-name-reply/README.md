# 01 · 文件系统属性查询

## 本轮复测 · `53428764c8ee` 对比第一父提交 `7378bb9f81b1`

先测目标，再测父提交。每种模式预热后各测 5 轮，最短一轮 12.911 秒。表中为每轮耗时中位数，节省和降幅按未舍入值计算。

| 负载 | 模式 | 每轮次数 | 父版 (s) | 目标 (s) | 节省 (s) | 降幅 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 文件系统属性 | nounix | 150,000 | 41.979 | 14.200 | 27.779 | 66.17% |
| 文件系统属性 | posix | 150,000 | 43.091 | 13.403 | 29.688 | 68.90% |

计时结束后单独跟踪主响应缓冲区的申请量。两种模式下的字节数和降幅都与提交说明一致。

| 请求 | 父版 (B) | 目标 (B) | 降幅 |
| --- | ---: | ---: | ---: |
| CREATE + QUERY_INFO + CLOSE | 4,194,756 | 1,468 | 99.97% |

[总报告](../retest/report.md#p10) · [复测步骤](../retest/README.md) · [计时原始记录](../retest/results/10-timing.zip) · [调试原始记录](../retest/results/10-memory.zip)

---

以下为历史记录及原有复测步骤。

**Subject** `smb/server: use small compound replies for short name queries` · [补丁索引](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/README.md)

[复测步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/short-name-reply/methods.md) · [配置](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/short-name-reply/case.conf) · [客户端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/short-name-reply/client.sh) · [服务端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/short-name-reply/server.sh) · [测试程序](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/short-name-reply/query.c) · [汇总脚本](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/short-name-reply/summarize.py) · [全部用例](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/README.md)

每轮 N = 165,000 次。通过 CIFS_QUERY_INFO 发送文件系统类型 2、类 5、上限 64 的查询，校验 NTFS 及 20 字节结果。

## 历史耗时

在两台 Fedora QEMU 上按原用例 01 对比了目标提交和父提交。下表沿用重排前的记录，本次整理未重新计时。两种挂载下，目标版最慢一轮均快于父提交最快一轮。

| SMB 3.1.1 挂载 | 父提交中位数（秒） | 目标版中位数（秒） | 节省（秒） | 耗时降幅 | 三轮区间 |
| --- | ---: | ---: | ---: | ---: | --- |
| 非 POSIX（`nounix`） | 48.099 | 15.026 | +33.072 | +68.76% | 分离 |
| POSIX（`posix`） | 47.246 | 16.596 | +30.650 | +64.87% | 分离 |

节省为父提交中位数减去目标版中位数，降幅为节省除以父提交中位数。按原始纳秒值计算，负值表示变慢。每版仅启动一次，实测区间分离也不能证明统计显著。

| 挂载 | 版本 | 第 1 轮（秒） | 第 2 轮（秒） | 第 3 轮（秒） |
| --- | --- | ---: | ---: | ---: |
| `nounix` | 父提交 | 48.098589544 | 48.877646771 | 47.867464440 |
| `nounix` | 目标版 | 14.848119241 | 15.416895080 | 15.026255183 |
| `posix` | 父提交 | 47.962073847 | 47.245916183 | 42.527713744 |
| `posix` | 目标版 | 16.596217115 | 15.854017960 | 16.743493660 |

## 单次内存申请

文件系统属性、卷信息、短文件名，测 FS_ATTRIBUTE。复合请求的主响应缓冲区从 **4,194,756 B 降至 1,468 B**，少申请 4,193,288 B（99.97%）。`smb2_query_info_rsp_bound()` 对短结果或不支持的类采用小响应。

本例测文件系统属性。其他未知 SMB 命令仍可能触发大缓冲区回退。 [内存统计口径](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/memory.md)

## 测试范围

使用对应版本的原生 CIFS 模块，挂载 `test`。 通过 `CIFS_QUERY_INFO` 发送包含 CREATE、QUERY_INFO 或 IOCTL、CLOSE 的复合请求。
