# 14 · 4 KiB 清零

**Subject** `ksmbd: size the zero buffer to the FSCTL_SET_ZERO_DATA range` · [补丁索引](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/README.md)

[复测步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/zero-data/methods.md) · [配置](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/zero-data/case.conf) · [客户端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/zero-data/client.sh) · [服务端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/zero-data/server.sh) · [测试程序](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/zero-data/vfs.c) · [汇总脚本](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/zero-data/summarize.py) · [全部用例](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/README.md)

每轮 N = 165,000 次。对已分配的普通 8 KiB 文件执行 FSCTL_SET_ZERO_DATA，范围 [0,4096)。前半段预置为零，后半段全 Z，复测不改变字节内容。

## 历史耗时

在两台 Fedora QEMU 上按原用例 10 对比了目标提交和父提交。下表沿用重排前的记录，本次整理未重新计时。两种挂载的中位数变化方向相反，不能认定两种挂载都稳定提速。

| SMB 3.1.1 挂载 | 父提交中位数（秒） | 目标版中位数（秒） | 节省（秒） | 耗时降幅 | 三轮区间 |
| --- | ---: | ---: | ---: | ---: | --- |
| 非 POSIX（`nounix`） | 15.344 | 16.461 | -1.117 | -7.28% | 重叠 |
| POSIX（`posix`） | 16.919 | 15.949 | +0.970 | +5.73% | 分离 |

节省为父提交中位数减去目标版中位数，降幅为节省除以父提交中位数。按原始纳秒值计算，负值表示变慢。每版仅启动一次，实测区间分离也不能证明统计显著。

| 挂载 | 版本 | 第 1 轮（秒） | 第 2 轮（秒） | 第 3 轮（秒） |
| --- | --- | ---: | ---: | ---: |
| `nounix` | 父提交 | 15.343572564 | 14.772394529 | 17.178287826 |
| `nounix` | 目标版 | 16.539755385 | 16.460556199 | 15.700021571 |
| `posix` | 父提交 | 16.871771341 | 16.919145362 | 17.931973555 |
| `posix` | 目标版 | 14.921619013 | 15.949023179 | 16.856430176 |

## 单次内存申请

非稀疏文件清零 4 KiB，清零缓冲。本例指定的单块缓冲区从 **65,536 B 降至 4,096 B**，少申请 61,440 B（93.75%）。`fs/smb/server/vfs.c:1064`，`ksmbd_vfs_zero_data()` 把范围裁到 EOF，再取 `min(有效长度, 64 KiB)`。

有效范围达到 64 KiB 时大小不变。稀疏文件打洞走另一条路径。 [内存统计口径](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/memory.md)

## 测试范围

使用对应版本的原生 CIFS 模块，挂载 `test`。 通过 `CIFS_QUERY_INFO` 发送包含 CREATE、QUERY_INFO 或 IOCTL、CLOSE 的复合请求。
