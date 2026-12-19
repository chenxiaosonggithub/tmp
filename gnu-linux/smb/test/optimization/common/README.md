# 共用脚本与联合记录

[返回优化总览](../README.md)

| 联合测试 | 对应的优化 | 资料 |
|---|---|---|
| [目录枚举初测](directory/README.md) | [ksmbd 固定后缀匹配](../ksmbd-literal-suffix/history/prototype/README.md)、[CIFS 缓存目录续读](../cifs-cached-readdir/history/prototype/README.md) | [脚本](directory/scripts/) · [复测方法](directory/methods.md) · [原始记录](directory/results/) |

联合测试保留当时使用的完整脚本入口、模块哈希、日志和 CSV。专用脚本和补丁归入各优化目录，共用脚本及合并记录只存一份。相对符号链接使原来的构建和汇总程序仍能找到所需文件。

[check.py](check.py) 在临时副本中复核目录枚举初测、ksmbd 后缀匹配复测、CIFS 持锁版本和并行版本四批数据。初测按 `server-` 和 `client-` 划分。两个初测目录都可运行 `python3 -B scripts/summary.py` 复核本项和联合测试。

## 旧记录对应的路径

| 之前的位置 | 现在的位置 |
|---|---|
| `round2/` | [目录枚举的联合记录](directory/) |
| `round3/` | [ksmbd 固定后缀匹配](../ksmbd-literal-suffix/) |
| `round4/` | [CIFS 保留原互斥范围的复测](../cifs-cached-readdir/history/mutex/) |
| `round5/` | [CIFS 并行遍历](../cifs-cached-readdir/) |
