#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Generate the local Markdown timing and allocation tables from verified data."""
import csv
from pathlib import Path

base = Path(__file__).resolve().parent
def rows(filename):
    with (base/"results"/filename).open() as f:
        return list(csv.DictReader(f, delimiter="\t"))

summary, samples = rows("summary.tsv"), rows("samples.tsv")
assert len(samples)==180 and len(summary)==30
pairs = {(int(x['case']),x['mount']): x for x in summary}
lo, hi = (func(float(x['seconds']) for x in samples) for func in (min,max))
sizes = [
    "", "4,194,756 → 1,468", "4,194,756 → 1,468", "9,388 → 1,468",
    "4,194,756 → 17,476", "4,194,756 → 900", "262,676 → 900",
    "16,516 → 1,468", "4,194,756 → 1,468", "4,194,756 → 2,244",
    "65,536 → 4,096", "65,536 → 0", "4,194,304 → 2,097,152",
    "4,194,304 → 0", "3,073 → 0", "4,194,756 → 1,468"
]
names = ["", "文件系统属性", "规范化名称", "完整文件信息", "安全描述符", "双 FLUSH", "末项 READ",
         "枚举快照", "不支持的 FSCTL", "五项复合请求", "4 KiB 清零", "取消稀疏标志",
         "4 MiB 压缩写", "命名流 READ", "读扩展属性", "不支持的查询类"]
strong = [i for i in range(1,16) if all(
    float(pairs[i,m]['saved_s'])>0 and pairs[i,m]['ranges']=="分离" for m in ('posix','nounix'))]
print("# SMB 缓冲区优化实测")
print()
print(f"2026-12-17 在两台 Fedora QEMU 上完成 15 个补丁的第一父提交对照。每个补丁分别测非 POSIX 和 POSIX，每个版本每种模式 3 轮。共 {len(samples)} 轮，最短 {lo:.3f} 秒，最长 {hi:.3f} 秒。")
print()
print("[逐项复测步骤](methods.md) · [15 个补丁](patches/) · [完整提交对应表](cases.tsv) · [180 轮原始耗时](results/samples.tsv) · [汇总表](results/summary.tsv) · [构建及请求日志](results/)")
print()
print(f"**{len(strong)} 个补丁在两种挂载下的目标版最慢一轮都快于父版最快一轮**，编号为 "+'、'.join(f'{x:02d}' for x in strong)+"。08 和 15 只测不支持的请求，不能外推为成功操作的加速。其余补丁应结合实测波动和内存变化判断。")
print()
print("## 每轮中位耗时")
print()
print("秒数按父版 → 目标版排列。节省为父版减目标版，正值表示加快，负值表示变慢。星号表示两版的 3 轮实测区间重叠。每行只比较同一挂载、相同测试数据和相同操作次数。")
print()
print("| 补丁 | 每轮次数 | 非 POSIX 秒 | 节省秒数及降幅 | POSIX 秒 | 节省秒数及降幅 |")
print("| --- | ---: | ---: | ---: | ---: | ---: |")
for i in range(1,16):
    x=pairs[i,'nounix']
    patch=next((base/"patches").glob(f"{i:04d}-*.patch"))
    line=[f"[{i:02d} {names[i]}](patches/{patch.name})",f"{int(x['iterations']):,}"]
    for m in ('nounix','posix'):
        row=pairs[i,m]
        marker='＊' if row['ranges']=='重叠' else ''
        line.extend([f"{float(row['parent_s']):.3f} → {float(row['target_s']):.3f}",
                     f"{float(row['saved_s']):+.3f} ({float(row['saved_pct']):+.2f}%){marker}"])
    print('| '+' | '.join(line)+' |')
print()
print("""03、10、11、13、14 的两个挂载方向不一致，不能认定两种挂载都能稳定提速。07 和 12 的两组中位数都缩短，但各有一组实测区间重叠。每个版本按固定顺序启动一次，样本少，区间分离也不等价于统计显著性。

05、06、09 用专用 CIFS 测试模块构造复合请求。13 在 POSIX 挂载下仅对测试命名流省略 POSIX CREATE 上下文，否则冒号会当作普通文件名的一部分。这些用例的父版和目标版加载同一份测试客户端模块。详见[方法和适用范围](methods.md)。

## 实际测量路径的请求分配大小

单位为字节。01～09、15 列出整个复合请求主响应缓冲区。10、11 只计清零缓冲区，12 只计采样缓冲区，13 只计额外的 READ 数据缓冲区，14 只计扩展属性值临时缓冲区。0 表示该项分配已省去。内存分配器实际分配量可能更大。跟踪在正式计时外进行。""")
print()
print("| 编号 | 目标 / 第一父提交 | 请求大小变化 | 对照证据 |")
print("| --- | --- | ---: | --- |")
for i in range(1,16):
    x=pairs[i,'nounix']
    ev=f"[父版](results/{i-1}-{i}.trace) · [目标版](results/{i}-{i}.trace)"
    if i==12:
        ev="[采样长度对照](results/local.log) · [写入统计](results/12-12.log)"
    if i==13:
        ev="[READ 长度](results/13x-stream-client.trace) · [父版](results/12x-stream-server.trace) · [目标版](results/13x-stream-server.trace)"
    print(f"| {i:02d} {names[i]} | `{x['target']}` / `{x['parent']}` | {sizes[i]} | {ev} |")
print()
print("""## 核验与原始记录

- 从 `b624dc8dfa9f` 到 `e9220870f956`，分别编译 16 个版本。每次双机重启，核对内核 notes、CIFS 和 ksmbd Build ID。两端运行 7.4.0-rc6+。每对正式计时中，只有被测组件的模块 Build ID 发生变化。挂载为 SMB 3.1.1，服务端 ksmbd，测试盘 ext4，未修改服务端配置文件。
- [汇总脚本](summarize.py) 复核每对的提交关系、环境和请求数。`results/V-T.log` 是版本 V、用例 T 的客户端原始日志。`run=1,2,3` 计入统计，负数、0、pilot 和 probe 为计时之外的验证或预热。`V-build.log` 是构建摘要，`V-server.log` 和 `V-stop.log` 记录服务端启动和关停时的数据。13x、12x 为单独的命名流跟踪，未混入正式样本。
- [导出补丁核对](results/patch-apply.log) 逐条比对了应用后的 Git 文件树。测试结束后已恢复原分支并[重新构建最新版本](results/head-build.log)。
- [局部检查](results/local.log) 覆盖长名称截断、复合请求尾部清零、零区间、压缩采样和流读取。11,408 个名称请求中 10,770 次截断，复合响应中非零对齐填充为 0。另有 [120 个分配用例](results/sizes.txt) 和 [184 组复合偏移检查](results/chains.txt)。这些局部检查不用于计算耗时降幅。""")
