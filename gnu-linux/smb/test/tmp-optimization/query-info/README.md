# CIFS 短 QUERY_INFO 请求

**Subject** `cifs: use small request buffers for short SMB2 QUERY_INFO` · [补丁索引](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/README.md)

[复测步骤](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/query-info/methods.md) · [配置](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/query-info/case.conf) · [准备脚本](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/query-info/prepare.sh) · [客户端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/query-info/client.sh) · [服务端](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/query-info/server.sh) · [测试程序](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/query-info/info.c) · [汇总脚本](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/query-info/summarize.py) · [全部用例](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/README.md)

在同一只读句柄上调用 `statx`，指定 `AT_EMPTY_PATH | AT_STATX_FORCE_SYNC`，逐次校验文件大小为 5。每次操作只允许一条 QUERY_INFO，其他命令、失败和重连增量均须为 0。

[只检查脚本](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/query-info/methods.md#只检查脚本) · [历史结果](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/tmp-optimization/query-info/README.md#历史结果)

## 历史结果

QUERY_INFO 未测出稳定提速，POSIX 总耗时增加 2.39%，非 POSIX 增加 0.58%。以下沿用原始测量结果，未重新计时。每轮 180,000 次操作，耗时单位为秒，节省时间为父提交减去目标版，负值表示耗时增加。

### 同次开机交替加载 CIFS 模块

每个挂载预热一对，正式测 6 对。总耗时降幅以父提交 6 轮合计为基线，配对节省和配对降幅均在每对内计算后分别取中位数。

| 操作 | 挂载 | 父提交 6 轮合计 | 目标 6 轮合计 | 平均每轮节省 | 总耗时降幅 | 配对节省中位数 | 配对降幅中位数 | 目标更快 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| QUERY_INFO | POSIX | 95.866 | 98.157 | −0.382 | −2.39% | −0.355 | −2.16% | 2/6 |
| QUERY_INFO | 非 POSIX | 93.601 | 94.140 | −0.090 | −0.58% | +0.047 | +0.32% | 3/6 |

POSIX 下有 4 对更慢。非 POSIX 下快慢各半，配对中位数节省 0.047 秒，但 6 轮合计多用 0.540 秒。分开启动时观察到的明显提速在交替测试中未复现。

| 对次 | 顺序 | POSIX 父提交 | POSIX 目标 | 节省 | 非 POSIX 父提交 | 非 POSIX 目标 | 节省 |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 目标 → 父提交 | 16.301 | 14.572 | +1.729 | 16.269 | 16.361 | −0.092 |
| 2 | 父提交 → 目标 | 15.273 | 18.895 | −3.622 | 14.200 | 14.990 | −0.790 |
| 3 | 目标 → 父提交 | 17.382 | 17.692 | −0.311 | 16.491 | 16.014 | +0.477 |
| 4 | 父提交 → 目标 | 15.799 | 16.198 | −0.399 | 16.757 | 15.715 | +1.042 |
| 5 | 目标 → 父提交 | 13.967 | 15.025 | −1.058 | 15.544 | 15.357 | +0.187 |
| 6 | 父提交 → 目标 | 17.144 | 15.774 | +1.370 | 14.340 | 15.704 | −1.363 |

### 分开启动的参考数据

| 操作 | 挂载 | 父提交预热 | 目标预热 | 父提交正式 | 目标正式 | 节省 | 降幅 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| QUERY_INFO | POSIX | 16.529 | 14.424 | 17.061 | 13.496 | +3.565 | +20.90% |
| QUERY_INFO | 非 POSIX | 16.972 | 17.824 | 14.330 | 13.268 | +1.062 | +7.41% |

### 复算历史日志

如有原始日志，可在本目录运行 `python3 -B summarize.py --history` 复算。日志保持当时的文件名和标签，`query` 表示目标版，`base` 表示父提交。目标版开机后先测了 SET_INFO，该阶段结束时的服务端快照是本例的起点。交替测试在父提交 `base` 启动后进行。复算生成的逐轮表列出每轮命令和缓冲池计数。环境及异常记录见[共同说明](https://github.com/chenxiaosonggithub/tmp/blob/master/gnu-linux/smb/test/optimization/common/info-history.md#单一变量和计数核验)。
