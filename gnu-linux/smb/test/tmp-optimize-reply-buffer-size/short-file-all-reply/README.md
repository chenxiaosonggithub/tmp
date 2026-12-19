# 12 · 完整文件信息查询

**Subject** `ksmbd: limit compound FILE_ALL_INFORMATION replies to the output size` · [补丁索引](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/README.md)

[复测步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/short-file-all-reply/methods.md) · [配置](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/short-file-all-reply/case.conf) · [客户端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/short-file-all-reply/client.sh) · [服务端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/short-file-all-reply/server.sh) · [测试程序](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/short-file-all-reply/query.c) · [汇总脚本](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/short-file-all-reply/summarize.py) · [全部用例](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/README.md)

每轮 N = 170,000 次。类型 1、类 18、上限 256，核对 FILE_ALL_INFORMATION 的名字、前导反斜线和长度。截断的长名另用 `check-local.sh names` 检查。

## 历史耗时

在两台 Fedora QEMU 上按原用例 03 对比了目标提交和父提交。下表沿用重排前的记录，本次整理未重新计时。两种挂载的中位数变化方向相反，不能认定两种挂载都稳定提速。

| SMB 3.1.1 挂载 | 父提交中位数（秒） | 目标版中位数（秒） | 节省（秒） | 耗时降幅 | 三轮区间 |
| --- | ---: | ---: | ---: | ---: | --- |
| 非 POSIX（`nounix`） | 17.523 | 15.619 | +1.904 | +10.87% | 重叠 |
| POSIX（`posix`） | 16.797 | 17.534 | -0.737 | -4.39% | 重叠 |

节省为父提交中位数减去目标版中位数，降幅为节省除以父提交中位数。按原始纳秒值计算，负值表示变慢。每版仅启动一次，实测区间分离也不能证明统计显著。

| 挂载 | 版本 | 第 1 轮（秒） | 第 2 轮（秒） | 第 3 轮（秒） |
| --- | --- | ---: | ---: | ---: |
| `nounix` | 父提交 | 17.522895422 | 16.653072068 | 17.675009261 |
| `nounix` | 目标版 | 14.624592309 | 15.618927104 | 16.769996478 |
| `posix` | 父提交 | 16.796543638 | 16.530205880 | 17.139305946 |
| `posix` | 目标版 | 15.677263619 | 17.533679256 | 18.239988607 |

## 单次内存申请

FILE_ALL_INFORMATION，上限 256 B。复合请求的主响应缓冲区从 **9,388 B 降至 1,468 B**，少申请 7,920 B（84.36%）。父提交为 `1,020 + ALIGN(72 + 100 + 8,192, 8) = 9,388`。新版将其中的 `100 + 8,192` 限制在输出上限内。

本次上限 256 B。上限达到 8,292 B 后该链的预留量与父提交相同。02、12 的长名称转换仍可能申请临时 UTF-16 缓冲。 长名称截断后，补丁会清零复合响应的对齐填充。 [内存统计口径](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/memory.md)

## 测试范围

使用对应版本的原生 CIFS 模块，挂载 `test`。 通过 `CIFS_QUERY_INFO` 发送包含 CREATE、QUERY_INFO 或 IOCTL、CLOSE 的复合请求。
