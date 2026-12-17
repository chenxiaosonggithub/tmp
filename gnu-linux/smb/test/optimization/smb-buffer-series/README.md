# SMB 缓冲区优化实测

2026-12-17 在两台 Fedora QEMU 上完成 15 个补丁的第一父提交对照。每个补丁分别测非 POSIX 和 POSIX，每个版本每种模式 3 轮。共 180 轮，最短 12.260 秒，最长 50.111 秒。

[逐项复测步骤](methods.md) · [15 个补丁](patches/) · [完整提交对应表](cases.tsv) · [180 轮原始耗时](results/samples.tsv) · [汇总表](results/summary.tsv) · [构建及请求日志](results/)

**8 个补丁在两种挂载下的目标版最慢一轮都快于父版最快一轮**，编号为 01、02、04、05、06、08、09、15。08 和 15 只测不支持的请求，不能外推为成功操作的加速。其余补丁应结合实测波动和内存变化判断。

## 每轮中位耗时

秒数按父版 → 目标版排列。节省为父版减目标版，正值表示加快，负值表示变慢。星号表示两版的 3 轮实测区间重叠。每行只比较同一挂载、相同测试数据和相同操作次数。

| 补丁 | 每轮次数 | 非 POSIX 秒 | 节省秒数及降幅 | POSIX 秒 | 节省秒数及降幅 |
| --- | ---: | ---: | ---: | ---: | ---: |
| [01 文件系统属性](patches/0001-ksmbd-use-small-compound-replies-for-short-name-quer.patch) | 165,000 | 48.099 → 15.026 | +33.072 (+68.76%) | 47.246 → 16.596 | +30.650 (+64.87%) |
| [02 规范化名称](patches/0002-ksmbd-size-normalized-name-replies-for-the-requested.patch) | 160,000 | 47.068 → 16.703 | +30.365 (+64.51%) | 46.659 → 15.431 | +31.229 (+66.93%) |
| [03 完整文件信息](patches/0003-ksmbd-limit-compound-FILE_ALL_INFORMATION-replies-to.patch) | 170,000 | 17.523 → 15.619 | +1.904 (+10.87%)＊ | 16.797 → 17.534 | -0.737 (-4.39%)＊ |
| [04 安全描述符](patches/0004-ksmbd-bound-compound-security-query-replies.patch) | 155,000 | 45.722 → 15.413 | +30.309 (+66.29%) | 46.936 → 14.903 | +32.033 (+68.25%) |
| [05 双 FLUSH](patches/0005-ksmbd-use-small-compound-reservations-for-fixed-SMB2.patch) | 105,000 | 33.606 → 12.580 | +21.026 (+62.57%) | 33.195 → 13.058 | +20.136 (+60.66%) |
| [06 末项 READ](patches/0006-ksmbd-skip-the-payload-reservation-for-a-final-compo.patch) | 180,000 | 16.572 → 14.115 | +2.457 (+14.83%) | 16.124 → 14.113 | +2.011 (+12.47%) |
| [07 枚举快照](patches/0007-ksmbd-use-small-replies-for-snapshot-and-reparse-poi.patch) | 175,000 | 18.217 → 16.722 | +1.495 (+8.21%)＊ | 18.105 → 16.766 | +1.339 (+7.40%) |
| [08 不支持的 FSCTL](patches/0008-ksmbd-avoid-large-error-buffers-for-unsupported-FSCT.patch) | 165,000 | 47.208 → 14.644 | +32.564 (+68.98%) | 49.029 → 15.099 | +33.930 (+69.20%) |
| [09 五项复合请求](patches/0009-ksmbd-size-five-command-reparse-point-compounds.patch) | 180,000 | 49.556 → 16.377 | +33.179 (+66.95%) | 48.306 → 16.828 | +31.478 (+65.16%) |
| [10 4 KiB 清零](patches/0010-ksmbd-size-the-zero-buffer-to-the-FSCTL_SET_ZERO_DAT.patch) | 165,000 | 15.344 → 16.461 | -1.117 (-7.28%)＊ | 16.919 → 15.949 | +0.970 (+5.73%) |
| [11 取消稀疏标志](patches/0011-ksmbd-defer-zero-buffer-allocation-until-the-first-h.patch) | 70,000 | 13.096 → 14.261 | -1.165 (-8.90%)＊ | 14.193 → 14.056 | +0.137 (+0.97%)＊ |
| [12 4 MiB 压缩写](patches/0012-cifs-size-the-compression-sample-buffer-for-alternat.patch) | 2,900 | 15.007 → 14.146 | +0.860 (+5.73%) | 14.741 → 14.239 | +0.502 (+3.41%)＊ |
| [13 命名流 READ](patches/0013-ksmbd-reuse-the-stream-xattr-buffer-for-READ-replies.patch) | 115,000 | 13.976 → 13.930 | +0.046 (+0.33%)＊ | 13.677 → 13.771 | -0.094 (-0.69%)＊ |
| [14 读扩展属性](patches/0014-ksmbd-read-extended-attribute-values-directly-into-t.patch) | 165,000 | 16.450 → 14.602 | +1.848 (+11.23%)＊ | 14.209 → 14.297 | -0.088 (-0.62%)＊ |
| [15 不支持的查询类](patches/0015-ksmbd-use-small-compound-replies-for-unsupported-QUE.patch) | 150,000 | 44.350 → 12.394 | +31.956 (+72.05%) | 44.207 → 12.895 | +31.312 (+70.83%) |

03、10、11、13、14 的两个挂载方向不一致，不能认定两种挂载都能稳定提速。07 和 12 的两组中位数都缩短，但各有一组实测区间重叠。每个版本按固定顺序启动一次，样本少，区间分离也不等价于统计显著性。

05、06、09 用专用 CIFS 测试模块构造复合请求。13 在 POSIX 挂载下仅对测试命名流省略 POSIX CREATE 上下文，否则冒号会当作普通文件名的一部分。这些用例的父版和目标版加载同一份测试客户端模块。详见[方法和适用范围](methods.md)。

## 实际测量路径的请求分配大小

单位为字节。01～09、15 列出整个复合请求主响应缓冲区。10、11 只计清零缓冲区，12 只计采样缓冲区，13 只计额外的 READ 数据缓冲区，14 只计扩展属性值临时缓冲区。0 表示该项分配已省去。内存分配器实际分配量可能更大。跟踪在正式计时外进行。

| 编号 | 目标 / 第一父提交 | 请求大小变化 | 对照证据 |
| --- | --- | ---: | --- |
| 01 文件系统属性 | `d9b7ad817dcd` / `b624dc8dfa9f` | 4,194,756 → 1,468 | [父版](results/0-1.trace) · [目标版](results/1-1.trace) |
| 02 规范化名称 | `46fbd4683f55` / `d9b7ad817dcd` | 4,194,756 → 1,468 | [父版](results/1-2.trace) · [目标版](results/2-2.trace) |
| 03 完整文件信息 | `6bdaf692d7d4` / `46fbd4683f55` | 9,388 → 1,468 | [父版](results/2-3.trace) · [目标版](results/3-3.trace) |
| 04 安全描述符 | `f9c67f56d490` / `6bdaf692d7d4` | 4,194,756 → 17,476 | [父版](results/3-4.trace) · [目标版](results/4-4.trace) |
| 05 双 FLUSH | `1187f8602534` / `f9c67f56d490` | 4,194,756 → 900 | [父版](results/4-5.trace) · [目标版](results/5-5.trace) |
| 06 末项 READ | `75d9f15bd068` / `1187f8602534` | 262,676 → 900 | [父版](results/5-6.trace) · [目标版](results/6-6.trace) |
| 07 枚举快照 | `3476dea5b8d3` / `75d9f15bd068` | 16,516 → 1,468 | [父版](results/6-7.trace) · [目标版](results/7-7.trace) |
| 08 不支持的 FSCTL | `39f0aa74f534` / `3476dea5b8d3` | 4,194,756 → 1,468 | [父版](results/7-8.trace) · [目标版](results/8-8.trace) |
| 09 五项复合请求 | `0b6cf5acae8f` / `39f0aa74f534` | 4,194,756 → 2,244 | [父版](results/8-9.trace) · [目标版](results/9-9.trace) |
| 10 4 KiB 清零 | `73a76972e605` / `0b6cf5acae8f` | 65,536 → 4,096 | [父版](results/9-10.trace) · [目标版](results/10-10.trace) |
| 11 取消稀疏标志 | `989b650576ee` / `73a76972e605` | 65,536 → 0 | [父版](results/10-11.trace) · [目标版](results/11-11.trace) |
| 12 4 MiB 压缩写 | `a1f046b82dea` / `989b650576ee` | 4,194,304 → 2,097,152 | [采样长度对照](results/local.log) · [写入统计](results/12-12.log) |
| 13 命名流 READ | `9bddc66e0a79` / `a1f046b82dea` | 4,194,304 → 0 | [READ 长度](results/13x-stream-client.trace) · [父版](results/12x-stream-server.trace) · [目标版](results/13x-stream-server.trace) |
| 14 读扩展属性 | `8ddd8371c03b` / `9bddc66e0a79` | 3,073 → 0 | [父版](results/13-14.trace) · [目标版](results/14-14.trace) |
| 15 不支持的查询类 | `e9220870f956` / `8ddd8371c03b` | 4,194,756 → 1,468 | [父版](results/14-15.trace) · [目标版](results/15-15.trace) |

## 核验与原始记录

- 从 `b624dc8dfa9f` 到 `e9220870f956`，分别编译 16 个版本。每次双机重启，核对内核 notes、CIFS 和 ksmbd Build ID。两端运行 7.4.0-rc6+。每对正式计时中，只有被测组件的模块 Build ID 发生变化。挂载为 SMB 3.1.1，服务端 ksmbd，测试盘 ext4，未修改服务端配置文件。
- [汇总脚本](summarize.py) 复核每对的提交关系、环境和请求数。`results/V-T.log` 是版本 V、用例 T 的客户端原始日志。`run=1,2,3` 计入统计，负数、0、pilot 和 probe 为计时之外的验证或预热。`V-build.log` 是构建摘要，`V-server.log` 和 `V-stop.log` 记录服务端启动和关停时的数据。13x、12x 为单独的命名流跟踪，未混入正式样本。
- [导出补丁核对](results/patch-apply.log) 逐条比对了应用后的 Git 文件树。测试结束后已恢复原分支并[重新构建最新版本](results/head-build.log)。
- [局部检查](results/local.log) 覆盖长名称截断、复合请求尾部清零、零区间、压缩采样和流读取。11,408 个名称请求中 10,770 次截断，复合响应中非零对齐填充为 0。另有 [120 个分配用例](results/sizes.txt) 和 [184 组复合偏移检查](results/chains.txt)。这些局部检查不用于计算耗时降幅。
