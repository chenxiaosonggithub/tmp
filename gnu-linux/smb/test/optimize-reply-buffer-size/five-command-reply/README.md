# 06 · 五项复合请求

## 本轮复测 · `9833b10ce661` 对比第一父提交 `fd22359be93e`

先测目标，再测父提交。每种模式预热后各测 5 轮，最短一轮 14.142 秒。表中为每轮耗时中位数，节省和降幅按未舍入值计算。

| 负载 | 模式 | 每轮次数 | 父版 (s) | 目标 (s) | 节省 (s) | 降幅 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 五次基本信息查询 | nounix | 160,000 | 43.778 | 14.946 | 28.832 | 65.86% |
| 五次基本信息查询 | posix | 160,000 | 43.214 | 14.473 | 28.741 | 66.51% |

计时结束后单独跟踪主响应缓冲区的申请量。两种模式下的字节数和降幅都与提交说明一致。

| 请求 | 父版 (B) | 目标 (B) | 降幅 |
| --- | ---: | ---: | ---: |
| Reparse point chain (16 KiB) | 4,194,756 | 26,332 | 99.37% |
| 5 x FILE_BASIC_INFORMATION | 4,194,756 | 2,244 | 99.95% |

[总报告](../retest/report.md#p15) · [复测步骤](../retest/README.md) · [计时原始记录](../retest/results/15-timing.zip) · [调试原始记录](../retest/results/15-memory.zip)

---

以下为历史记录及原有复测步骤。

**Subject** `smb/server: size five-command compounds for reparse point queries` · [补丁索引](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/README.md)

[复测步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/five-command-reply/methods.md) · [配置](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/five-command-reply/case.conf) · [客户端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/five-command-reply/client.sh) · [服务端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/five-command-reply/server.sh) · [测试程序](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/five-command-reply/compound.c) · [汇总脚本](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/five-command-reply/summarize.py) · [全部用例](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/README.md)

每轮 N = 180,000 次。一个包内发五项 FILE_BASIC_INFORMATION，检查所有响应及 5 × N 次查询。该用例隔离扫描上限，与重解析点五项链走同一分配分支。

## 历史耗时

在两台 Fedora QEMU 上按原用例 09 对比了目标提交和父提交。下表沿用重排前的记录，本次整理未重新计时。两种挂载下，目标版最慢一轮均快于父提交最快一轮。

| SMB 3.1.1 挂载 | 父提交中位数（秒） | 目标版中位数（秒） | 节省（秒） | 耗时降幅 | 三轮区间 |
| --- | ---: | ---: | ---: | ---: | --- |
| 非 POSIX（`nounix`） | 49.556 | 16.377 | +33.179 | +66.95% | 分离 |
| POSIX（`posix`） | 48.306 | 16.828 | +31.478 | +65.16% | 分离 |

节省为父提交中位数减去目标版中位数，降幅为节省除以父提交中位数。按原始纳秒值计算，负值表示变慢。每版仅启动一次，实测区间分离也不能证明统计显著。

| 挂载 | 版本 | 第 1 轮（秒） | 第 2 轮（秒） | 第 3 轮（秒） |
| --- | --- | ---: | ---: | ---: |
| `nounix` | 父提交 | 49.555670805 | 50.110765645 | 48.098483652 |
| `nounix` | 目标版 | 16.376502569 | 14.818730602 | 16.974068569 |
| `posix` | 父提交 | 47.704311150 | 49.577353065 | 48.306214783 |
| `posix` | 目标版 | 16.828402684 | 15.959442004 | 17.884244951 |

## 单次内存申请

五项复合请求，测五次基本信息查询。复合请求的主响应缓冲区从 **4,194,756 B 降至 2,244 B**，少申请 4,192,512 B（99.95%）。`KSMBD_COMPOUND_SCAN_LIMIT` 从 4 增至 5，五项基本信息查询为 `4 + 5 × 448 = 2,244`。

六项链仍会回退。若改用输出上限为 16 KiB 的五项重解析点链，按[用例表](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/README.md)的顺序，应用本补丁后申请 26,332 B，再应用[快照和重解析点查询补丁](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/snapshot-reparse-reply/README.md)后为 10,284 B。 [内存统计口径](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/memory.md)

## 测试范围

挂载 `test`。两版加载同一份[复合请求测试模块](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/five-command-reply/compound-client.diff)，只在 `/mnt/smb-compound-bench` 上构造指定组合。普通文件操作难以固定发出相同的请求链。
