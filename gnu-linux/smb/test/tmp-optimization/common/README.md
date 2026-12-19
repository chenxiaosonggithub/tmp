# 共用脚本与联合记录

[返回优化总览](../README.md)

| 联合测试 | 对应的优化 | 资料 |
|---|---|---|
| [ksmbd 收发及请求完成](io/README.md) | [原地解析](../ksmbd-decrypt-in-place/README.md)、[内嵌 READ 附加对象](../ksmbd-inline-aux/README.md)、[合并出队唤醒](../ksmbd-dequeue-wake/README.md) | [脚本](io/scripts/) · [复测方法](io/methods.md) · [原始记录](io/results/) |

构建和计时脚本保存在 [io/scripts/](io/scripts/)，各优化目录保存自己的补丁、报告和按用例提取的结果。三项分别对应 `seal`、`read`、`write`。复合请求共用一份基线跟踪。

在任一原型目录运行 `python3 -B scripts/summary.py` 可复核该项。在上级目录运行 `python3 -B common/check.py` 可一次核对全部三项。两种入口都会用临时副本重算联合结果，第 4 轮普通写采用重跑的完整一对。

## 旧记录对应的路径

| 之前的位置 | 现在的位置 |
|---|---|
| 最初的 `scripts/`、`results/`、`patches/` | [收发和请求完成的联合记录](io/) |
| `candidates.md`、`optimization/ideas/` | [六个未实测的想法](../ideas/README.md) |
