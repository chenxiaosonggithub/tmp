# 15 · 取消稀疏标志

**Subject** `ksmbd: defer zero buffer allocation until the first hole` · [补丁索引](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/README.md)

[复测步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/zero-holes/methods.md) · [配置](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/zero-holes/case.conf) · [客户端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/zero-holes/client.sh) · [服务端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/zero-holes/server.sh) · [测试程序](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/zero-holes/vfs.c) · [汇总脚本](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/zero-holes/summarize.py) · [全部用例](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/README.md)

每轮 N = 70,000 次。对已分配且无洞的 8 KiB 文件先设置再取消稀疏属性，每次 2 个 FSCTL_SET_SPARSE。用 SEEK_HOLE 和文件摘要复核。

## 历史耗时

在两台 Fedora QEMU 上按原用例 11 对比了目标提交和父提交。下表沿用重排前的记录，本次整理未重新计时。两种挂载的中位数变化方向相反，不能认定两种挂载都稳定提速。

| SMB 3.1.1 挂载 | 父提交中位数（秒） | 目标版中位数（秒） | 节省（秒） | 耗时降幅 | 三轮区间 |
| --- | ---: | ---: | ---: | ---: | --- |
| 非 POSIX（`nounix`） | 13.096 | 14.261 | -1.165 | -8.90% | 重叠 |
| POSIX（`posix`） | 14.193 | 14.056 | +0.137 | +0.97% | 重叠 |

节省为父提交中位数减去目标版中位数，降幅为节省除以父提交中位数。按原始纳秒值计算，负值表示变慢。每版仅启动一次，实测区间分离也不能证明统计显著。

| 挂载 | 版本 | 第 1 轮（秒） | 第 2 轮（秒） | 第 3 轮（秒） |
| --- | --- | ---: | ---: | ---: |
| `nounix` | 父提交 | 13.459913214 | 13.095827903 | 12.841928910 |
| `nounix` | 目标版 | 13.386278640 | 14.261220274 | 15.002859713 |
| `posix` | 父提交 | 14.385563423 | 14.193426718 | 12.826244119 |
| `posix` | 目标版 | 14.183703384 | 14.056247076 | 13.415616998 |

## 单次内存申请

无洞文件取消稀疏标志，清零缓冲。本例指定的单块缓冲区从 **65,536 B 降至 0 B**，少申请 65,536 B（100.00%）。`fs/smb/server/vfs.c:1139`，`ksmbd_vfs_zero_holes()` 发现首个洞才申请 `min(EOF - 首洞起点, 64 KiB)`，后续复用。

仅无洞路径完全省去清零缓冲。计算的是首洞起点至 EOF 的长度，与首洞长度可以不同。 [内存统计口径](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/memory.md)

## 测试范围

使用对应版本的原生 CIFS 模块，挂载 `test`。 通过 `CIFS_QUERY_INFO` 发送包含 CREATE、QUERY_INFO 或 IOCTL、CLOSE 的复合请求。
