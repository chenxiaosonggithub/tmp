#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Print a Markdown report directly from a verified pair of SMB logs."""
import csv
import sys
from pathlib import Path

from summarize import LABELS, MODES, compare, summary


def interval(times):
    return f"{min(times) / 1e9:.3f}–{max(times) / 1e9:.3f}"


def main():
    root = Path(__file__).absolute().parent
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else root / "results"
    cfg, values = compare(root, folder)
    case = cfg["caseid"]
    with (root / "cases.tsv").open(encoding="utf-8", newline="") as f:
        subjects = {int(row["old_case"]): row["subject"]
                    for row in csv.DictReader(f, delimiter="\t")}
    print(f"# SMB 补丁 {cfg['order']:02d} · {LABELS[case]}")
    print()
    print(f"**Subject** `{subjects[case]}`")
    print()
    print(f"工作负载编号 {case}，每轮 {cfg['iterations']:,} 次。"
          "两种挂载均使用 SMB 3.1.1，每版每种挂载各计时 3 轮，预热和检查不计入。")
    print()
    print("| 挂载 | 父提交中位数（秒） | 目标版中位数（秒） | 节省（秒） | 耗时降幅 | 父提交范围（秒） | 目标版范围（秒） | 区间 |")
    print("| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |")
    percentages = []
    for mode in MODES:
        p, q, saved, pct, spread = summary(values, mode)
        percentages.append(pct)
        print(f"| {mode} | {p:.3f} | {q:.3f} | {saved:+.3f} | {pct:+.3f}% | "
              f"{interval(values['parent'][mode])} | {interval(values['target'][mode])} | {spread} |")
    print()
    print(f"两种挂载的耗时降幅等权平均为 **{sum(percentages) / len(percentages):+.3f}%**。"
          "降幅按父提交与目标版中位数之差除以父提交中位数计算，负值表示耗时增加。"
          "范围取实测最小值至最大值，区间分离不代表统计显著。")
    if case in (8, 15):
        print("本用例只测量不支持的请求，不能据此推断成功请求的性能。")
    if cfg["kind"] != "cifs":
        print(f"两版使用 Build ID 相同的 `{cfg['kind']}` 测试客户端模块。")


if __name__ == "__main__":
    main()
