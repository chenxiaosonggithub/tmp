# 目录枚举原型的联合测试记录

[优化总览](../../README.md) · [ksmbd 固定后缀匹配](../../ksmbd-literal-suffix/history/prototype/README.md) · [CIFS 缓存目录续读](../../cifs-cached-readdir/history/prototype/README.md)

[代码依据和适用条件](analysis.md) · [复测步骤](methods.md) · [汇总 CSV](results/summary.csv) · [逐对差值](results/pairs.csv) · [原始样本索引](results/samples.csv) · [校验结果](results/check.log) · [完整日志](results/logs/)

两项测试共用一次构建，分别加载不同的模块。原始数据共 104 个计时样本，服务端 39 对、客户端 13 对。各自的报告仅展示本项数据。

## 如何看这些数字

* 测试基线为 `for-ai` 的 `fcecfcd6597b`。在 `build-test-kernel` 的 qemu98 和 qemu99 上运行同一版 `7.4.0-rc6+`，两台各 4 vCPU。qemu98 提供内核 ksmbd，共享配置未改。qemu99 分别运行 libsmb2 和 CIFS，两个原型从未叠加。初测时只保存原型，两个后续提交的测试分别见 [ksmbd](../../ksmbd-literal-suffix/README.md) 和 [CIFS](../../cifs-cached-readdir/README.md)。
* 每对重新加载两个模块版本，奇数对先测优化版，偶数对先测基线。吞吐取每个版本各样本完整扫描次数除以实际秒数后的中位数。吞吐变化按两个中位数之比减一计算，每次毫秒用 1,000 除以相应中位数。表中均按未取整数据计算，单轮范围与超过 5% 的计数按同一对样本计算。服务端报告的前两行耗时分别减少 33.92% 和 27.39%。所有样本保留，未剔除离群值。
* 服务端初测 1 对各 2 秒，正式 6 对各 6 秒，ext4 4 对各 4 秒。短名、常见后缀、问号、全量短测每项 4 对各 2 秒。客户端初测 1 对各 1 秒，正式 6 对各 5 秒，4 KiB 对照 2 对各 1 秒，ls 每样本执行 200 次。共 52 对，含初测和 A/A。初测和各个对照组不并入主结果。
* [内核](results/kernel.log)、[四个外部模块](results/modules.log)和[测试工具复编](results/rebuild-tools.log)通过。两份 diff 通过 git apply 检查和严格 checkpatch。校验了 21 组查询的预期文件名，以及各版本之间的返回顺序。[文件名原始输出](results/logs/names.zip)包含 231 份清单，含基线预检。
* 预检曾因空挂载判断、缓存状态文件选择而提前停止，已分别改用挂载表与 `/proc/fs/cifs/open_dirs`。另一次跟踪预检缺少口令环境变量，随后补齐。来宾没有 strace，改用独立 tracefs 实例并更正事件显示名。预检日志单独保留，不计入性能样本。
* [qemu99](results/logs/cleanup-client.log) 和 [qemu98](results/logs/cleanup-server.log) 已卸载测试模块并移除临时数据。未匹配到内核告警、Oops 或调用栈。两机均关机并回到 Docker，QEMU 在关机后各报告一次 `/etc/qemu-ifdown failed with status 256`。这些消息发生在收集完样本之后。
