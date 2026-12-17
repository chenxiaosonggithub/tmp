# 15 个 SMB 补丁的单次内存申请变化

每个补丁与其第一父提交比较，使用[耗时测试](methods.md)中相同的 SMB 3.1.1 参数和请求组合。计量单位为字节。01～09、15 统计 ksmbd 的整条复合请求主响应缓冲区，10～14 只统计表中点名的那一块缓冲区。各行对应不同操作，不可累加。对相同请求，POSIX 和非 POSIX 挂载适用同一公式。

| 编号 | 提交 | 测试路径或缓冲区 | 父版 B | 补丁后 B | 少申请 B | 降幅 | 证据 |
|---|---|---|---:|---:|---:|---:|---|
| 01 | [`d9b7ad817dcd`](patches/0001-ksmbd-use-small-compound-replies-for-short-name-quer.patch) | 文件系统属性、卷信息、短文件名，测 FS_ATTRIBUTE | 4,194,756 | 1,468 | 4,193,288 | 99.97% | [父](results/0-1.trace) / [新](results/1-1.trace) |
| 02 | [`46fbd4683f55`](patches/0002-ksmbd-size-normalized-name-replies-for-the-requested.patch) | 规范化名称，上限 128 B | 4,194,756 | 1,468 | 4,193,288 | 99.97% | [父](results/1-2.trace) / [新](results/2-2.trace) |
| 03 | [`6bdaf692d7d4`](patches/0003-ksmbd-limit-compound-FILE_ALL_INFORMATION-replies-to.patch) | FILE_ALL_INFORMATION，上限 256 B | 9,388 | 1,468 | 7,920 | 84.36% | [父](results/2-3.trace) / [新](results/3-3.trace) |
| 04 | [`f9c67f56d490`](patches/0004-ksmbd-bound-compound-security-query-replies.patch) | 安全描述符，含 DACL，上限 16 KiB | 4,194,756 | 17,476 | 4,177,280 | 99.58% | [父](results/3-4.trace) / [新](results/4-4.trace) |
| 05 | [`1187f8602534`](patches/0005-ksmbd-use-small-compound-reservations-for-fixed-SMB2.patch) | 固定响应命令，测 FLUSH + FLUSH | 4,194,756 | 900 | 4,193,856 | 99.98% | [父](results/4-5.trace) / [新](results/5-5.trace) |
| 06 | [`75d9f15bd068`](patches/0006-ksmbd-skip-the-payload-reservation-for-a-final-compo.patch) | 基本信息查询 + 末项 READ 256 KiB | 262,676 | 900 | 261,776 | 99.66% | [父](results/5-6.trace) / [新](results/6-6.trace) |
| 07 | [`3476dea5b8d3`](patches/0007-ksmbd-use-small-replies-for-snapshot-and-reparse-poi.patch) | 快照或重解析点，测枚举快照 | 16,516 | 1,468 | 15,048 | 91.11% | [父](results/6-7.trace) / [新](results/7-7.trace) |
| 08 | [`39f0aa74f534`](patches/0008-ksmbd-avoid-large-error-buffers-for-unsupported-FSCT.patch) | 错误响应，测 FSCTL_LMR_REQUEST_RESILIENCY | 4,194,756 | 1,468 | 4,193,288 | 99.97% | [父](results/7-8.trace) / [新](results/8-8.trace) |
| 09 | [`0b6cf5acae8f`](patches/0009-ksmbd-size-five-command-reparse-point-compounds.patch) | 五项复合请求，测五次基本信息查询 | 4,194,756 | 2,244 | 4,192,512 | 99.95% | [父](results/8-9.trace) / [新](results/9-9.trace) |
| 10 | [`73a76972e605`](patches/0010-ksmbd-size-the-zero-buffer-to-the-FSCTL_SET_ZERO_DAT.patch) | 非稀疏文件清零 4 KiB，清零缓冲 | 65,536 | 4,096 | 61,440 | 93.75% | [父](results/9-10.trace) / [新](results/10-10.trace) |
| 11 | [`989b650576ee`](patches/0011-ksmbd-defer-zero-buffer-allocation-until-the-first-h.patch) | 无洞文件取消稀疏标志，清零缓冲 | 65,536 | 0 | 65,536 | 100.00% | [父](results/10-11.trace) / [新](results/11-11.trace) |
| 12 | [`a1f046b82dea`](patches/0012-cifs-size-the-compression-sample-buffer-for-alternat.patch) | CIFS 写入 4 MiB，压缩采样缓冲 | 4,194,304 | 2,097,152 | 2,097,152 | 50.00% | [采样对照](results/local.log) |
| 13 | [`9bddc66e0a79`](patches/0013-ksmbd-reuse-the-stream-xattr-buffer-for-READ-replies.patch) | 读 1 KiB 命名流，请求 4 MiB，额外 READ 缓冲 | 4,194,304 | 0 | 4,194,304 | 100.00% | [父](results/12x-stream-server.trace) / [新](results/13x-stream-server.trace) |
| 14 | [`8ddd8371c03b`](patches/0014-ksmbd-read-extended-attribute-values-directly-into-t.patch) | 读 3 KiB 扩展属性，单个值的临时缓冲 | 3,073 | 0 | 3,073 | 100.00% | [父](results/13-14.trace) / [新](results/14-14.trace) |
| 15 | [`e9220870f956`](patches/0015-ksmbd-use-small-compound-replies-for-unsupported-QUE.patch) | 不支持的查询类，测 FILE_ID_INFORMATION | 4,194,756 | 1,468 | 4,193,288 | 99.97% | [父](results/14-15.trace) / [新](results/15-15.trace) |

0 表示省去了该笔独立申请。上表按分配函数的大小参数和跟踪中的 `bytes_req` 计算，未将分配器的取整、临时对象的生命周期、网络缓存或页缓存计入。它不能直接代表进程、模块或整机的峰值内存降幅。

## 复合响应怎样计算

以下源码位置均以 `e9220870f956` 为准。01～09 和 15 已把对应测试参数代入父版、目标版各自的分配函数复算，并核对分配跟踪。

- `fs/smb/server/smb2pdu.c:1192` 的 `smb2_compound_rsp_size()` 先计 4 B 长度前缀，再逐项加上对齐到 8 B 的响应上界。普通小响应占 `ALIGN(448 - 4, 8) = 448` B。SMB 3.1.1 的 CREATE 占 568 B，见 `fs/smb/server/smb2ops.c` 的 `SMB311_CREATE_RSP_SIZE`。
- `smb2_allocate_rsp_buf()` 在本次 4 MiB 事务上限下，回退时先取 `4,194,304 + 448`，复合请求末尾再补 4 B，合计 **4,194,756 B**。独立请求没有这 4 B 尾部补齐。
- 01、02、03、04、07、08、15 均为 CREATE + 查询或 IOCTL + CLOSE。两端和前缀共 `4 + 568 + 448 = 1,020` B。中间项落到小响应时，总计 **1,468 B**。

| 编号 | 从代码推导变化 | 适用条件 |
|---|---|---|
| 01、15 | `smb2_query_info_rsp_bound()` 对短结果或不支持的类采用小响应。 | 15 测错误响应。未知 SMB 命令仍可触发大缓冲区回退。 |
| 02 | 中间项按 `72 + min(输出上限, 事务上限)` 计，再应用小响应下限和对齐。128 B 输出上限落到 448 B。 | 若输出上限为 16 KiB，整条链为 17,476 B。独立规范化名称查询的主缓冲由 4,194,752 B 降至 448 B。 |
| 03 | 父版为 `1,020 + ALIGN(72 + 100 + 8,192, 8) = 9,388`。新版将其中的 `100 + 8,192` 限制在输出上限内。 | 本次上限 256 B。上限达到 8,292 B 后该链的预留量与父版相同。02、03 的长名称转换仍可能申请临时 UTF-16 缓冲。 |
| 04 | 16 KiB 上限、含 DACL 且后接 CLOSE 时为 `1,020 + 72 + 16,384 = 17,476`。 | 描述符本身单独分配。安全查询位于末项时无需为下一个头预留描述符长度，CREATE + 安全查询仅需 1,020 B。 |
| 05 | `smb2_rsp_bound()` 识别 FLUSH 等定长回复，双 FLUSH 为 `4 + 2 × 448 = 900`。 | 多加一项小响应再增加 448 B。 |
| 06 | 父版为 `4 + 448 + 80 + 262,144 = 262,676`，新版为 `4 + 448 + 448 = 900`。 | 末项 READ 的数据由单独的 iov 承载。本例两版都另配 256 KiB 数据缓冲。READ 后还有命令时要保留跨过数据的空间。 |
| 07 | 客户端实际传入 `MaxOutputResponse = 16,384 - 880 - 124 = 15,380`。父版为 `1,020 + ALIGN(112 + 15,380, 8) = 16,516`，新版的固定结果放得进小响应。 | 见 `fs/smb/client/smb2ops.c:1721`。用户态输出容量和线上 IOCTL 上限不同。 |
| 08 | `smb2_ioctl_rsp_bound()` 识别明确只返回错误的控制码，按小响应预留。 | 本次测 FSCTL_LMR_REQUEST_RESILIENCY。未识别的控制码仍可能回退。 |
| 09 | `KSMBD_COMPOUND_SCAN_LIMIT` 从 4 增至 5，五项基本信息查询为 `4 + 5 × 448 = 2,244`。 | 五项链仍按各项上界计算。补丁说明中的重解析点链为 10,284 B，六项链仍回退。 |

## 临时缓冲区怎样计算

| 编号 | 源码及申请规则 | 仍保留的内存 |
|---|---|---|
| 10 | `fs/smb/server/vfs.c:1064`，`ksmbd_vfs_zero_data()` 把范围裁到 EOF，再取 `min(有效长度, 64 KiB)`。 | 有效范围达到 64 KiB 时大小不变。稀疏文件打洞走另一条路径。 |
| 11 | `fs/smb/server/vfs.c:1139`，`ksmbd_vfs_zero_holes()` 发现首个洞才申请 `min(EOF - 首洞起点, 64 KiB)`，后续复用。 | 仅无洞路径完全省去清零缓冲。计算的是首洞起点至 EOF 的长度，与首洞长度可以不同。 |
| 12 | `fs/smb/client/compress.c:164` 起，每隔一个完整 2 KiB 块采一个。写入长度 L 时，新容量为 `min(4 MiB, 2048 × ceil(floor(L / 2048) / 2))`，并将 `kvzalloc` 换成 `kvmalloc`。 | 仅采样区减半，后续压缩仍需其他缓冲。L 达 8 MiB 时新旧采样区均为 4 MiB。该项用源码及局部采样测试核对。 |
| 13 | `fs/smb/server/smb2pdu.c:10568` 和 `vfs.c:266`，命名流不再按请求长度另申请 READ 缓冲，复用读出的扩展属性值，按实际返回长度做 8 B 对齐的 `krealloc`。 | [客户端跟踪](results/13x-stream-client.trace)确认每次请求 4 MiB。两版均有 1,025 B 的 xattr 申请，目标版省去额外的 4 MiB。普通文件 READ 不受影响。 |
| 14 | `fs/smb/server/smb2pdu.c:7474`，`smb2_get_ea()` 查长度后直接读入回复，省去每个属性值的 `长度 + 1` 字节临时分配及拷贝。 | 本例两版均有 16,476 B 主响应和属性名列表。多属性依次处理，累计申请量与同时占用量应分开计算。 |

[耗时表和原始结果](README.md) · [测试步骤与环境](methods.md) · [其他输出长度和命令组合](results/sizes.txt)
