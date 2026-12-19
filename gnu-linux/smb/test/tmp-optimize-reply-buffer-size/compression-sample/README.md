# 11 · 4 MiB 压缩写

**Subject** `cifs: size the compression sample buffer for alternate blocks` · [补丁索引](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/README.md)

[复测步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/compression-sample/methods.md) · [配置](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/compression-sample/case.conf) · [客户端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/compression-sample/client.sh) · [服务端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/compression-sample/server.sh) · [测试程序](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/compression-sample/compress.c) · [汇总脚本](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/compression-sample/summarize.py) · [全部用例](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/README.md)

每轮 N = 2,900 次。在同一位置直接写 4 MiB 的 00 至 ff 重复串，核对 LZ77 协商、N 次 WRITE、4 MiB × N 逻辑写入量及网卡发送量。

## 历史耗时

在两台 Fedora QEMU 上按原用例 12 对比了目标提交和父提交。下表沿用重排前的记录，本次整理未重新计时。两组中位数均缩短，其中一组的实测区间重叠。

| SMB 3.1.1 挂载 | 父提交中位数（秒） | 目标版中位数（秒） | 节省（秒） | 耗时降幅 | 三轮区间 |
| --- | ---: | ---: | ---: | ---: | --- |
| 非 POSIX（`nounix`） | 15.007 | 14.146 | +0.860 | +5.73% | 分离 |
| POSIX（`posix`） | 14.741 | 14.239 | +0.502 | +3.41% | 重叠 |

节省为父提交中位数减去目标版中位数，降幅为节省除以父提交中位数。按原始纳秒值计算，负值表示变慢。每版仅启动一次，实测区间分离也不能证明统计显著。

| 挂载 | 版本 | 第 1 轮（秒） | 第 2 轮（秒） | 第 3 轮（秒） |
| --- | --- | ---: | ---: | ---: |
| `nounix` | 父提交 | 14.759509380 | 15.008569071 | 15.006584818 |
| `nounix` | 目标版 | 14.146209729 | 13.675800751 | 14.650325291 |
| `posix` | 父提交 | 14.740675028 | 14.424313020 | 14.897026355 |
| `posix` | 目标版 | 14.238613986 | 14.234989153 | 14.434587850 |

## 单次内存申请

CIFS 写入 4 MiB，压缩采样缓冲。本例指定的单块缓冲区从 **4,194,304 B 降至 2,097,152 B**，少申请 2,097,152 B（50.00%）。`fs/smb/client/compress.c:164` 起，每隔一个完整 2 KiB 块采一个。写入长度 L 时，新容量为 `min(4 MiB, 2048 × ceil(floor(L / 2048) / 2))`，并将 `kvzalloc` 换成 `kvmalloc`。

仅采样区减半，后续压缩仍需其他缓冲。L 达 8 MiB 时新旧采样区均为 4 MiB。该项用源码及局部采样测试核对。 [内存统计口径](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/memory.md)

## 测试范围

使用对应版本的原生 CIFS 模块，挂载 `test`。增加 `cache=none,compress,wsize=4194304`。确认两次挂载均协商 LZ77。此项核对两版 ksmbd 模块相同，原生 CIFS 模块不同。
