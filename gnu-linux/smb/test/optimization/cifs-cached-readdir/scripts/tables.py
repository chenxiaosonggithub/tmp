#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Print Chinese Markdown tables from the CSV files verified by summary.py."""
from collections import defaultdict
import csv
from math import log
from pathlib import Path
from statistics import median
import sys

from stats import interval


MODULES = ("client-base", "client-resume")
MODES = {
    "ls": "`ls`",
    "lsU": "`ls -U`",
    "dir32": "`getdents64` 32 KiB",
    "dir1m": "`getdents64` 1 MiB",
    "mixed": "`getdents64` 混合缓冲区",
}


def read_csv(root, filename):
    with (root / filename).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def case_name(case):
    mode, count = case.rsplit("-", 1)
    return f"{MODES.get(mode, mode)}，{count} 进程"


def case_order(row):
    mode, count = row["case"].rsplit("-", 1)
    rank = list(MODES).index(mode) if mode in MODES else len(MODES)
    return rank, mode, int(count)


def line(*cells):
    print("| " + " | ".join(map(str, cells)) + " |")


def header(title, *columns):
    print(f"\n## {title}\n")
    line(*columns)
    line("---", *(["---:"] * (len(columns) - 1)))


def before_after(base, opt):
    return f"{float(base):,.2f} → {float(opt):,.2f}"


def medians(row, metric):
    return before_after(row["base_" + metric], row["opt_" + metric])


def estimate(pct, low, high):
    return f"{float(pct):+.2f}% [{float(low):+.2f}%, {float(high):+.2f}%]"


def change(row, metric):
    if metric == "rate":
        return estimate(row["paired_pct"], row["ci_low"], row["ci_high"])
    pct = "slowest_worker_pct" if metric == "slowest" else metric + "_pct"
    return estimate(row[pct], row[metric + "_low"], row[metric + "_high"])


def counts(samples, workers):
    pairs = {(s["group"], s["case"], s["pair"]) for s in samples}
    scans = sum(int(s["scans"]) for s in samples)
    ls = sum(int(s["scans"]) for s in samples if s["case"].startswith(("ls-", "lsU-")))
    shortest = min(float(w["elapsed_s"]) for w in workers)
    overlap = min(float(s["overlap_s"]) for s in samples if int(s["jobs"]) > 1)
    print(f"共 {len(samples):,} 个计时样本，按用例统计为 {len(pairs):,} 对，"
          f"覆盖 {len(workers):,} 个读者进程。最短进程计时 {shortest:.6f} 秒，"
          f"多进程样本中所有读者同时运行的最短时间为 {overlap:.6f} 秒。"
          f"计时期间完成 {scans:,} 次扫描，其中 `ls` 和 `ls -U` 共执行 {ls:,} 次。")
    print("\n箭头表示基线和优化版各自的样本中位数。变化按每对优化版与基线的比值取几何平均，"
          "方括号内为双侧 95% 置信区间。吞吐越高越好，CPU 时间和延迟越低越好。")


def combined_tables(rows, samples):
    slow = defaultdict(list)
    for s in samples:
        slow[s["case"], s["module"]].append(float(s["slowest_worker_sps"]))

    header("合并各阶段后的吞吐", "用例", "总吞吐（次/秒）", "配对变化及区间", "优化版更快的对数")
    for row in rows:
        line(case_name(row["case"]), medians(row, "sps"), change(row, "rate"),
             f"{row['faster']}/{row['pairs']}")

    header("每次扫描的 CPU 时间与最慢读者", "用例", "CPU（毫秒/次）", "CPU 变化及区间",
           "最慢读者（次/秒）", "吞吐变化及区间")
    for row in rows:
        rates = [median(slow[row["case"], module]) for module in MODULES]
        line(case_name(row["case"]), medians(row, "cpu_ms"), change(row, "cpu"),
             before_after(*rates), change(row, "slowest"))
    print("\n每个样本先取所有读者中最低的吞吐，再按版本取中位数。")

    header("单次完整扫描的延迟", "用例", "P50（毫秒）", "P50 变化及区间",
           "P95（毫秒）", "P95 变化及区间", "P99（毫秒）", "P99 变化及区间")
    for row in rows:
        values = []
        for key in ("p50", "p95", "p99"):
            values.extend((medians(row, key + "_ms"), change(row, key)))
        line(case_name(row["case"]), *values)
    print("\n每个样本合并所有读者的扫描耗时后计算分位数，再按版本取各分位数的中位数。")


def phases(summary):
    index = {(s["group"], s["case"]): s for s in summary}
    header("单进程和四进程 ls 分阶段结果", "命令与阶段", "对数", "总吞吐（次/秒）",
           "吞吐变化及区间", "P99（毫秒）", "P99 变化及区间")
    for case,extra in (("ls-1","single"),("ls-4","confirm"),("lsU-4","confirm")):
        for group,label in (("ls", "主测"), (extra, "复测")):
            row = index.get((group, case))
            if row:
                line(f"{case_name(case)} {label}（{group}）", row["pairs"], medians(row, "sps"),
                     change(row, "rate"), medians(row, "p99_ms"), change(row, "p99"))


def mixed_table(workers):
    data = defaultdict(dict)
    for w in workers:
        if w["case"] != "mixed-8":
            continue
        key = w["group"], w["pair"], w["module"]
        size = int(w["buf"])
        if key in data[size]:
            raise ValueError(f"Duplicate reader for {size} bytes in {key}")
        data[size][key] = float(w["scans_s"])
    if not data:
        return
    header("八个混合缓冲区读者各自的吞吐", "缓冲区", "对数", "单读者吞吐（次/秒）",
           "配对变化及区间")
    keys = set(next(iter(data.values())))
    pairs = sorted({(group, n) for group, n, _ in keys})
    expected = {(g, n, m) for g, n in pairs for m in MODULES}
    for size, rates in sorted(data.items()):
        if set(rates) != expected:
            raise ValueError(f"Incomplete mixed-8 pairs for {size} bytes")
        a, b = ([rates[g, n, m] for g, n in pairs] for m in MODULES)
        ds = [log(y / x) for x, y in zip(a, b)]
        line(f"{size / 1024:g} KiB", len(pairs), before_after(median(a), median(b)),
             estimate(*interval(ds)[:3]))
    print("\n每个缓冲区对应同一场并发测试中的一个读者。按阶段、配对编号和缓冲区大小匹配两个版本。")


def main(root):
    summary = read_csv(root, "summary.csv")
    samples = read_csv(root, "samples.csv")
    workers = read_csv(root, "workers.csv")
    rows = sorted((s for s in summary if s["group"] == "combined"), key=case_order)
    counts(samples, workers)
    combined_tables(rows, samples)
    phases(summary)
    mixed_table(workers)


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "results")
