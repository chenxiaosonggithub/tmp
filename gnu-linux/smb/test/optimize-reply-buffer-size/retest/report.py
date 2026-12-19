#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Recompute the tables and Markdown from the two archives for every patch."""
import argparse
from collections import defaultdict
from contextlib import chdir
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from zipfile import ZipFile

from cases import PAIRS, CASES, MODES
from client import ROUNDS, require
from memory import EXPECTED
from timing import server

HERE = Path(__file__).resolve().parent
TITLES = {name: title for _, name, title in CASES}
TABLES = {"timing": ("summary", "samples"), "memory": ("memory", "allocations")}


def compare_history(times, messages):
    """Compare percentages by operation, even if work per batch changed."""
    claims = {}
    for target, body in messages.items():
        for line in body.split("Test Results", 1)[1].splitlines():
            words = line.split()
            if not words or words[0] not in MODES:
                continue
            mode, *case, before, after, pct = words
            claims[target[:12], mode, "".join(case)] = (before, after, pct.removesuffix("%"))
    result = []
    for row in times:
        name = row["case"].split("-")[-1]
        key = row["commit"], row["mode"]
        before, after, pct = claims.pop((*key, name) if (*key, name) in claims else (*key, ""))
        result.append(dict(commit=row["commit"], case=row["case"], mode=row["mode"],
                           original_before_s=before, original_after_s=after, original_pct=pct,
                           retest_pct=row["saved_pct"],
                           difference_pp=round(float(row["saved_pct"]) - float(pct), 4)))
    require(not claims, claims)
    return result


def check_control(results, tag):
    def counters(phase):
        text = (results / f"{tag}-write-control-{phase}.log").read_text()
        return {k: int(v) for k, v in re.findall(r"^(\w+):\s+(\d+)$", text, re.M)}

    a, b = counters("before"), counters("after")
    require(b["SMB2_NEGOTIATE"] - a["SMB2_NEGOTIATE"] == 2, tag)
    for key in ("SMB2_WRITE", "SMB2_CLOSE", "SMB2_CREATE", "written_bytes"):
        require(a[key] == b[key], (tag, key))
    return b["error"] - a["error"]


def recheck(root, kernel=None):
    tables = defaultdict(list)
    builds, boots, environments, messages = {}, set(), set(), {}
    # A rerun recreates the test files. Match the four boots of each pair
    # to one manifest and enforce the measurement order within each batch.
    manifests = {}
    batches = defaultdict(lambda: {"timing": [], "memory": []})
    for phase in TABLES:
        for order, (target, parent, _) in enumerate(PAIRS, 1):
            archive = root / f"{order:02}-{phase}.zip"
            with tempfile.TemporaryDirectory() as tmp, ZipFile(archive) as z:
                z.extractall(tmp)
                d = Path(tmp)
                results = d / "results"
                message = (d / "message.txt").read_text()
                require(messages.setdefault(target, message) == message, target)
                if kernel and phase == "timing":
                    cmd = ["git", "-C", str(kernel)]
                    require(subprocess.check_output(cmd + ["rev-parse", target + "^1"],
                                                    text=True).strip() == parent, target)
                    require(subprocess.check_output(cmd + ["show", "-s", "--format=%B", target],
                                                    text=True) == message, target)
                subprocess.run([sys.executable, "-B", HERE / f"{phase}.py", str(order)],
                               cwd=d, check=True, stdout=subprocess.DEVNULL)
                for name in TABLES[phase]:
                    f = results / f"{name}.tsv"
                    require(f.read_bytes() == z.read("results/" + f.name), (archive, name))
                    with f.open() as stream:
                        for row in csv.DictReader(stream, delimiter="\t"):
                            if name == "allocations":
                                row = dict(commit=target[:12], **row)
                            tables[name].append(row)
                last_capture = 0
                probes = {}
                for tag, commit in (("target", target), ("parent", parent)):
                    with chdir(d):
                        info = server(order, tag, phase)
                    if order == 6 and phase == "memory":
                        print(tag, "connect-only error delta", check_control(results, tag))
                    environments.add((info["config"], info["uuid"], info["kernel"],
                                      info["kernel_config"], info["binaries"]))
                    tree = info["tree"]
                    require(manifests.setdefault(order, tree) == tree, (order, "test files changed"))
                    stamps = batches[tree]
                    require(builds.setdefault(commit, info["build_id"]) == info["build_id"], commit)
                    for vm in (98, 99):
                        log = (results / f"{tag}-qemu{vm}.log").read_text().splitlines()
                        require(log[0] == info["kernel"] and log[1] not in boots and log[3] == "4",
                                (archive, tag, vm))
                        require(vm != 98 or log[1] == info["boot"], (archive, tag))
                        boots.add(log[1])
                    for path in results.glob(f"{tag}-*.jsonl"):
                        meta, *samples = [json.loads(line) for line in path.read_text().splitlines()]
                        require(meta["boot"] == log[1], path)
                        stamps[phase].append(meta.get("bench_end_ns", samples[-1].get("end_ns")))
                    captures = []
                    for path in results.glob(f"{tag}-*.trace"):
                        lines = path.read_text().splitlines()
                        require("boot=" + info["boot"] in lines[0], path)
                        start, end = map(int, re.findall(r"\d+", lines[1]))
                        require(last_capture < start < end, path)
                        captures.append(end)
                        stamps[phase].append(start)
                        if order != 6:
                            meta = json.loads(path.with_suffix(".json").read_text())
                            require(meta["boot"] == log[1] and meta["notes"] == info["notes"], path)
                            key = path.stem.split("-", 1)[1]
                            settings = (meta["actual"], meta["share"], meta["build_id"])
                            require(probes.setdefault(key, settings) == settings, key)
                    if phase == "memory":
                        last_capture = max(captures)
    # The first two pairs may have been rerun together after the full series.
    for group in (range(1, 3), range(3, len(PAIRS) + 1)):
        require(len({manifests[n] for n in group}) == 1, ("multiple test trees", group))
    for tree, stamps in batches.items():
        require(max(stamps["timing"]) < min(stamps["memory"]), (tree, "tracing overlaps timing"))
    require(len(environments) == 1 and len(boots) == 8 * len(PAIRS), (environments, len(boots)))
    require(len(tables["samples"]) == len(CASES) * ROUNDS * len(MODES) * 2, "sample count")
    require(len(tables["memory"]) == len(EXPECTED) * len(MODES) * 2, "probe count")
    tables["comparison"] = compare_history(tables["summary"], messages)
    for name, rows in tables.items():
        with (root / f"{name}.tsv").open("w", newline="") as out:
            writer = csv.DictWriter(out, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    return tables


def directory_counts(samples):
    """Show extra path queries included in each timed directory walk."""
    lines = ["", "同一场景和模式下，两版每轮的 `QUERY_DIRECTORY` 次数相同。"
             "端到端耗时还包括附加的 `QUERY_INFO` 请求。两版请求数有差异，"
             "不能将全部耗时降幅归因于缓冲区的分配和清零。", "",
             "| 场景 | 模式 | 每轮 QUERY_DIRECTORY | 父版 QUERY_INFO | 目标版 QUERY_INFO |",
             "| --- | --- | ---: | ---: | ---: |"]
    by_case = defaultdict(list)
    for row in samples:
        if row["case"].startswith("dir-"):
            by_case[row["case"], row["mode"]].append(row)
    for (name, mode), rows in by_case.items():
        counts = []
        for tag in ("parent", "target"):
            values = [int(r["queries"]) for r in rows if r["kernel"] == tag]
            low, high = min(values), max(values)
            counts.append(f"{low:,}" if low == high else f"{low:,}–{high:,}")
        lines.append(f"| {TITLES[name]} | {mode} | {int(rows[0]['dirs']):,} "
                     f"| {counts[0]} | {counts[1]} |")
    return lines


def report(root, tables):
    times = tables["summary"]
    mem = tables["memory"]
    fastest = min(int(r["ns"]) for r in tables["samples"]) / 1e9
    pct = [float(r["saved_pct"]) for r in times]
    better = sum(p > 0 for p in pct)
    separated = sum(float(r["after_max"]) < float(r["before_min"]) for r in times)
    requests = sum(int(r["requests"]) for r in mem)
    confirmed = sum(int(r["kmalloc_confirmed"]) for r in mem)
    outcome = (f"{len(times)} 组对照的目标版中位耗时均低于第一父提交"
               if better == len(times) else f"{len(times)} 组中有 {better} 组的目标版中位耗时下降")
    overlap = ("每组目标版最慢一轮也快于父版最快一轮。"
               if separated == len(times) else f"{separated} 组的目标版最慢轮快于父版最快轮。")
    largest = max(tables["comparison"], key=lambda row: abs(row["difference_pp"]))
    lines = [
        "# ksmbd 逐补丁复测结果", "",
        "范围为 `63882ae69339..1c742d48753f`，共 16 个优化补丁、22 个负载、两种模式。"
        "重构 `40f4531b39f2` 仅用作 `d7ee225b2034` 的第一父提交。"
        "两台 4 vCPU 的 Fedora 客机运行 `7.4.0-rc6+`，使用 SMB 3.1.1 和 ksmbd。", "",
        f"{outcome}，"
        f"耗时降幅为 **{min(pct):.2f}% 至 {max(pct):.2f}%**。"
        f"{overlap}"
        f"{len(tables['samples'])} 轮正式计时中，最短一轮为 {fastest:.3f} 秒。", "",
        f"各批次完成计时后，另行跟踪了 {len(EXPECTED)} 项请求在两种模式、两个版本上的主响应缓冲区申请量。"
        f"检查了 {requests} 次申请，其中 {confirmed} 次还由 `kmem:kmalloc` 的 `bytes_req` 交叉验证。"
        "各组实测字节数和按两位小数计算的降幅均与提交信息一致。"
        "申请量不包括分配器取整、附加数据缓冲区及缓存，也不能等同于整机内存占用。", "",
        f"每个补丁先测目标，再测第一父提交。每个版本、场景和模式分别预热后测 {ROUNDS} 轮。"
        "01、02 使用重新采集的 5 轮数据，03–16 沿用此前的 5 轮数据。"
        "[前两对的 10 轮记录](history/ten-rounds/README.md)单独保存，未计入本表。", "",
        "表内秒数为每轮中位数，节省为父版减目标版，降幅以父版为基线，用未舍入值计算。"
        "固定顺序和虚拟机调度可能影响数值。不同场景的降幅不能相加。", "",
        "[环境、计数差异和告警](README.md#本轮环境与观察) · [方法与工作量](README.md) · [全部样本](results/samples.tsv) · "
        "[均值、标准差及极值](results/summary.tsv) · [逐项内存核验](results/memory.tsv) · "
        "[分配明细](results/allocations.tsv) · [与提交说明的计时对照](results/comparison.tsv)", "",
        "## 逐项计时降幅", "",
        "每个补丁按独立基线计算。测试目录可从各节标题进入。原提交与本轮的每批次数和运行环境有差异，"
        "对照表只比较降幅的百分点差，不直接比较两次测试的秒数。", "",
        f"与提交说明相比，降幅差异最大的是 `{largest['commit']}` 的“"
        f"{TITLES[largest['case']]}”（{largest['mode']}）。原记录为 {largest['original_pct']}%，"
        f"本轮为 {float(largest['retest_pct']):.2f}%，相差 {abs(largest['difference_pp']):.2f} 个百分点。", "",
        "| 目标提交 | 第一父提交 | 场景 | nounix 降幅 | posix 降幅 |",
        "| --- | --- | --- | ---: | ---: |",
    ]
    for order, name, title in CASES:
        target, parent, _ = PAIRS[order - 1]
        pair = [float(r["saved_pct"]) for r in times if r["case"] == name]
        lines.append(f"| [`{target[:12]}`](#p{order:02}) | `{parent[:12]}` | {title} "
                     f"| {pair[0]:.2f}% | {pair[1]:.2f}% |")
    for i, (target, parent, folder) in enumerate(PAIRS, 1):
        key = target[:12]
        lines += ["", f'<a id="p{i:02}"></a>', "",
                  f"## {i:02} · [`{key}`](../{folder}/README.md) 对比 `{parent[:12]}`", "",
                  f"[计时原始记录](results/{i:02}-timing.zip) · "
                  f"[调试原始记录](results/{i:02}-memory.zip)", "",
                  "| 场景 | 模式 | 轮数 | 每轮次数 | 父版 (s) | 目标 (s) | 节省 (s) | 降幅 |",
                  "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
        for r in times:
            if r["commit"] == key:
                lines.append(f"| {TITLES[r['case']]} | {r['mode']} | {ROUNDS} | {int(r['count']):,} "
                             f"| {float(r['before_s']):.3f} | {float(r['after_s']):.3f} "
                             f"| {float(r['saved_s']):.3f} | {float(r['saved_pct']):.2f}% |")
        if i == 1:
            lines += directory_counts(tables["samples"])
        lines += ["", "| 主响应缓冲区（两种模式一致） | 父版 (B) | 目标 (B) | 节省 (B) | 降幅 |",
                  "| --- | ---: | ---: | ---: | ---: |"]
        for num, probe, chain, label in EXPECTED:
            if num != i:
                continue
            matches = [m for m in mem if m["commit"] == key and m["probe"] == probe]
            before, after = [int(next(m["bytes"] for m in matches if m["kernel"] == tag))
                             for tag in ("parent", "target")]
            lines.append(f"| {label} | {before:,} | {after:,} | {before-after:,} "
                         f"| {matches[0]['observed_pct']}% |")
    (root.parent / "report.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--kernel", type=Path, help="verify messages and first parents using git")
    args = p.parse_args()
    root = args.results.resolve()
    report(root, recheck(root, args.kernel))
    files = sorted([*root.glob("*.log"), *root.glob("*.zip"), *root.glob("*.tsv")])
    (root / "SHA256SUMS").write_text("".join(
        f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}\n" for f in files))
