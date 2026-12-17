# CIFS 短 SET_INFO 请求

**Subject** `cifs: use small request buffers for short SMB2 SET_INFO` · [补丁索引](../README.md)

[复测步骤](methods.md) · [配置](case.conf) · [准备脚本](prepare.sh) · [客户端](client.sh) · [服务端](server.sh) · [测试程序](info.c) · [汇总脚本](summarize.py) · [全部用例](../../optimization/common/README.md)

- `case.conf` 中的复测目标 `b624dc8dfa9f7d2b09e8670a2ef0018892396822`
- 第一父提交 `e584cd5e4f724e7333b1ebd597de107d85943001`

在同一读写句柄上调用 `ftruncate`，文件大小在 6 和 5 字节之间交替，结束后校验内容仍为 `hello`。每次操作只允许一条 SET_INFO，其他命令、失败和重连增量均须为 0。

[只检查脚本](methods.md#只检查脚本) · [历史结果](#历史结果) · [短检查日志](results/smoke/smoke-client.log)

## 历史结果

SET_INFO 总耗时在 POSIX 下减少 3.30%，非 POSIX 下减少 4.38%。两种挂载都出现了目标版更慢的轮次。以下记录来自 2026 年 12 月 17 日的原始测量，本次整理没有重新计时。每轮 180,000 次操作，耗时单位为秒，节省时间为父版减去目标版，负值表示耗时增加。

[汇总](results/history/summary.tsv) · [每对差值](results/history/pairs.tsv) · [全部 36 轮含预热](results/history/samples.tsv) · [执行顺序](results/history/order-set.log) · [复算记录](results/history/verification.log)

### 同次开机交替加载 CIFS 模块

每个挂载预热一对，正式测 6 对。总耗时降幅以父版 6 轮合计为基线，配对节省和配对降幅均在每对内计算后分别取中位数。

| 操作 | 挂载 | 父版 6 轮合计 | 目标 6 轮合计 | 平均每轮节省 | 总耗时降幅 | 配对节省中位数 | 配对降幅中位数 | 目标更快 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| SET_INFO | POSIX | 104.974 | 101.513 | +0.577 | +3.30% | +1.520 | +8.02% | 4/6 |
| SET_INFO | 非 POSIX | 103.702 | 99.161 | +0.757 | +4.38% | +1.434 | +7.93% | 4/6 |

两种挂载都在 6 对中有 4 对更快。第 6 对 POSIX 多用 3.129 秒，非 POSIX 多用 2.211 秒，使平均节省小于配对中位数。非 POSIX 下先测目标版的 3 对平均节省 2.652 秒，先测父版的 3 对平均多用 1.138 秒。结果对测量顺序和环境波动敏感。

| 对次 | 顺序 | POSIX 父版 | POSIX 目标 | 节省 | 非 POSIX 父版 | 非 POSIX 目标 | 节省 |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 目标 → 父版 | 16.291 | 17.054 | −0.762 | 16.610 | 14.162 | +2.449 |
| 2 | 父版 → 目标 | 16.632 | 14.399 | +2.233 | 16.085 | 17.742 | −1.657 |
| 3 | 目标 → 父版 | 18.597 | 17.069 | +1.527 | 18.282 | 15.190 | +3.092 |
| 4 | 父版 → 目标 | 17.769 | 15.690 | +2.079 | 18.310 | 17.855 | +0.455 |
| 5 | 目标 → 父版 | 19.344 | 17.831 | +1.513 | 18.047 | 15.633 | +2.414 |
| 6 | 父版 → 目标 | 16.342 | 19.471 | −3.129 | 16.368 | 18.580 | −2.211 |

### 分开启动的参考数据

| 操作 | 挂载 | 父版预热 | 目标预热 | 父版正式 | 目标正式 | 节省 | 降幅 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| SET_INFO | POSIX | 16.280 | 13.487 | 16.852 | 13.927 | +2.926 | +17.36% |
| SET_INFO | 非 POSIX | 16.039 | 18.973 | 14.999 | 18.440 | −3.441 | −22.94% |

[目标版构建](results/history/set-build.log) · [父版构建](results/history/query-build.log) · [目标版计时](results/history/set-set-boot.log) · [父版计时](results/history/query-set-boot.log) · [交替测试前](results/history/base-set-prepair.log) · [交替测试后](results/history/base-set-postpair.log)

### 复算历史日志

在本目录运行 `python3 -B summarize.py --history`。日志保持当时的文件名和标签，`set` 表示目标版，`query` 表示父版。原交替测试运行在第三次开机的 `base` 内核上，保留该次[构建记录](results/history/base-build.log)用于核验启动环境。首次开机缺少计时前的服务端快照，按原记录用[追加的短检查](results/history/set-set-postcontrol.log)核对总计数。每轮命令和缓冲池计数见逐轮表，环境及异常记录见[共同说明](../../optimization/common/info-history.md#单一变量和计数核验)。
