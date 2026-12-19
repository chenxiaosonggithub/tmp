# 1 MiB 加密写的复测

[返回本项](README.md) · [完整构建和双机步骤](../common/io/methods.md)

本项对应 `seal` 负载，对比 `base.ko` 与 `decrypt-in-place.ko`。补丁位于 [decrypt-in-place.patch](decrypt-in-place.patch)。三个原型共用一套 [构建脚本](../common/io/scripts/build-variants.sh)、[模块检查](../common/io/scripts/check.sh)和同一批基线记录。每个模块单独加载。

按照共用步骤准备临时目录，再从该目录在两台来宾运行 [compare.sh](scripts/compare.sh)。它按原顺序执行全部三种负载。[compound.sh](scripts/compound.sh) 和 [compound.c](scripts/compound.c) 用于非计时的复合请求校验。原始数据见[计时及跟踪](../common/io/results/series/)和[复合请求](../common/io/results/compound/)。

本项的计时文件名为 `轮号-seal-base` 和 `轮号-seal-decrypt-in-place`，扩展名为 `.json` 或 `.cpu`。首轮附带 `.trace`。复合请求保留 `base` 与 `decrypt-in-place` 的跟踪记录。

在本目录运行以下命令，复算联合记录并核对本项表格。脚本只在临时副本中写入结果。

```bash
python3 -B scripts/summary.py
```
