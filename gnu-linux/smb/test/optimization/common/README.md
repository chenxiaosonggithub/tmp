# SMB 缓冲区补丁测试目录

按 `b624dc8dfa9f` 到 `edb64030de52` 的应用顺序排列。01～07 位于 `optimization/`，两种挂载的历史耗时降幅都超过 50%。08～15 位于 `tmp-optimization/`，按两种挂载降幅的算术平均值降序排列。

点击用例查看每轮数据、分配量、当前提交和历史提交。复测从对应的“步骤”进入。[双机操作](methods.md) · [单次内存申请变化](memory.md) · [完整提交对照](cases.tsv)

| 顺序 | 用例 | 当前目标提交 | 原编号 | 每轮次数 | nounix 降幅 | posix 降幅 | 平均降幅 | 复测 |
| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| 01 | [文件系统属性查询](../short-name-reply/README.md) | `d9b7ad817dcd` | 01 | 165,000 | 68.76% | 64.87% | 66.82% | [步骤](../short-name-reply/methods.md) |
| 02 | [规范化名称查询](../normalized-name-reply/README.md) | `46fbd4683f55` | 02 | 160,000 | 64.51% | 66.93% | 65.72% | [步骤](../normalized-name-reply/methods.md) |
| 03 | [安全描述符查询](../compound-security-reply/README.md) | `b5c93791d361` | 04 | 155,000 | 66.29% | 68.25% | 67.27% | [步骤](../compound-security-reply/methods.md) |
| 04 | [双 FLUSH](../fixed-compound-reply/README.md) | `75882bc1b086` | 05 | 105,000 | 62.57% | 60.66% | 61.61% | [步骤](../fixed-compound-reply/methods.md) |
| 05 | [不支持的 FSCTL](../unsupported-fsctl-reply/README.md) | `fe76f0050e3f` | 08 | 165,000 | 68.98% | 69.20% | 69.09% | [步骤](../unsupported-fsctl-reply/methods.md) |
| 06 | [五项复合请求](../five-command-reply/README.md) | `fb8a333898bd` | 09 | 180,000 | 66.95% | 65.16% | 66.06% | [步骤](../five-command-reply/methods.md) |
| 07 | [不支持的 QUERY_INFO 类](../unsupported-query-info-reply/README.md) | `68ebe7f1ca98` | 15 | 150,000 | 72.05% | 70.83% | 71.44% | [步骤](../unsupported-query-info-reply/methods.md) |
| 08 | [复合请求末项 READ](../../tmp-optimization/compound-tail-read/README.md) | `c5552458be99` | 06 | 180,000 | 14.83% | 12.47% | 13.65% | [步骤](../../tmp-optimization/compound-tail-read/methods.md) |
| 09 | [快照枚举](../../tmp-optimization/snapshot-reparse-reply/README.md) | `ed1c750b75cf` | 07 | 175,000 | 8.21% | 7.40% | 7.80% | [步骤](../../tmp-optimization/snapshot-reparse-reply/methods.md) |
| 10 | [读取扩展属性](../../tmp-optimization/ea-value/README.md) | `cada7289ed9c` | 14 | 165,000 | 11.23% | -0.62% | 5.31% | [步骤](../../tmp-optimization/ea-value/methods.md) |
| 11 | [4 MiB 压缩写](../../tmp-optimization/compression-sample/README.md) | `0a016cf8a948` | 12 | 2,900 | 5.73% | 3.41% | 4.57% | [步骤](../../tmp-optimization/compression-sample/methods.md) |
| 12 | [完整文件信息查询](../../tmp-optimization/short-file-all-reply/README.md) | `1e8d610c863a` | 03 | 170,000 | 10.87% | -4.39% | 3.24% | [步骤](../../tmp-optimization/short-file-all-reply/methods.md) |
| 13 | [命名流 READ](../../tmp-optimization/stream-read/README.md) | `16184af0ca96` | 13 | 115,000 | 0.33% | -0.69% | -0.18% | [步骤](../../tmp-optimization/stream-read/methods.md) |
| 14 | [4 KiB 清零](../../tmp-optimization/zero-data/README.md) | `0e6b7ada3b0c` | 10 | 165,000 | -7.28% | 5.73% | -0.77% | [步骤](../../tmp-optimization/zero-data/methods.md) |
| 15 | [取消稀疏标志](../../tmp-optimization/zero-holes/README.md) | `edb64030de52` | 11 | 70,000 | -8.90% | 0.97% | -3.97% | [步骤](../../tmp-optimization/zero-holes/methods.md) |

## 怎样使用

- 每个目录的 `case.conf` 固定当前目标、第一父提交、工作负载编号和次数，并保存历史提交号。`client.sh`、`server.sh`、`prepare.sh`、`measure.py`、`summarize.py` 和共享 C 源码使用相对软链接。请从具体补丁目录调用 [prepare.sh](prepare.sh)，它会复制本例需要的实际文件。
- 04、06、08 通过 [compound-client.diff](compound-client.diff) 构造固定请求链。13 的专用模块和辅助跟踪脚本只放在命名流目录。05、07 只测不支持的请求。
- 本机历史原始日志按用例放在各自的 `results/history/`，文件名沿用原编号。`V-T.log` 是版本 V 跑原用例 T 的记录，`.probe` 和 `.trace` 是独立的短检查。通用历史记录放在 `common/results/history/`。这些文件无需随 Git 分发，复测不读取它们。

## 历史数据范围

以上数字取自 2026-12-17 的原序列 `b624dc8dfa9f` 到 `e9220870f956`，重排后没有重新计时。共 16 个构建，每次都重启两台 Fedora QEMU，核对 `7.4.0-rc6+` 内核 notes、CIFS 和 ksmbd Build ID。服务端使用同一块 ext4 测试卷和同一份 ksmbd 配置。每个补丁与原第一父提交相比，每种挂载分别取 3 轮中位数，180 轮耗时为 12.260～50.111 秒。

01～08 在两种挂载下的目标版最慢一轮均快于父版最快一轮。09、11 各有一组区间重叠。10、12～15 的两种挂载方向不一致。样本有限，测试顺序、调度及缓存可能影响结果。不同用例的耗时或内存节省量不能相加。

## CIFS 短请求

[SET_INFO · b624dc8dfa9f](../../tmp-optimization/set-info/README.md) 和 [QUERY_INFO · e584cd5e4f72](../../tmp-optimization/query-info/README.md) 各自提供复测步骤和历史结果。两例使用同次开机交替加载模块的 6 对数据，单独列出，见[历史记录](info-history.md)。

从对应的用例目录运行 `prepare.sh`。两个目录通过相对软链接共用本目录的 `info-*.sh`、`info-summarize.py` 和 `info.c`。
