# 4 KiB 写的复测

[返回本项](README.md) · [完整构建和双机步骤](../common/io/methods.md)

本项对应 `write` 负载，对比 `base.ko` 与 `dequeue-wake.ko`。补丁位于 [dequeue-wake.patch](dequeue-wake.patch)。三个原型共用一套 [构建脚本](../common/io/scripts/build-variants.sh)、[模块检查](../common/io/scripts/check.sh)和同一批基线记录。每个模块单独加载。

按照共用步骤准备临时目录，再从该目录在两台来宾运行 [compare.sh](scripts/compare.sh)。它按原顺序执行全部三种负载。[compound.sh](scripts/compound.sh) 和 [compound.c](scripts/compound.c) 用于非计时的复合请求校验。原始数据见[计时及跟踪](../common/io/results/series/)和[复合请求](../common/io/results/compound/)。

原第 4 轮写测试中断，保留了[原始记录](../common/io/results/series/)。两版均已用 [repeat-write.sh](scripts/repeat-write.sh) 重跑，统计采用[重跑结果](../common/io/results/repeat-write/)中的完整一对。

本项的计时文件名为 `轮号-write-base` 和 `轮号-write-dequeue-wake`，扩展名为 `.json` 或 `.cpu`。首轮附带 `.trace`。复合请求保留 `base` 与 `dequeue-wake` 的跟踪记录。

在本目录运行以下命令，复算联合记录并核对本项表格。脚本只在临时副本中写入结果。

```bash
python3 -B scripts/summary.py
```
