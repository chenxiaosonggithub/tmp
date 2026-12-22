# 已提交的 SMB 性能优化与测试

每个优化有自己的目录。打开报告查看结论、适用条件和原始数据，打开复测方法查看编译及双机测试步骤。提交标题与内核仓库一致。

## 已提交

| 优化和报告 | 提交及标题 | 复测资料 |
|---|---|---|
| [ksmbd 固定后缀匹配](ksmbd-literal-suffix/README.md) | [`2ba58319eaad`](ksmbd-literal-suffix/0001-smb-server-match-literal-suffixes.patch) `smb/server: match literal suffixes directly in directory searches` | [方法](ksmbd-literal-suffix/methods.md) · [脚本](ksmbd-literal-suffix/scripts/) · [结果](ksmbd-literal-suffix/results/summary.csv) |
| [CIFS 缓存目录并行遍历](cifs-cached-readdir/README.md) | [`725dd15197ec`](cifs-cached-readdir/0001-smb-client-resume-cached-directory-reads.patch) `smb: client: resume cached directory scans without serializing readers` | [方法](cifs-cached-readdir/methods.md) · [脚本](cifs-cached-readdir/scripts/) · [结果](cifs-cached-readdir/results/summary.csv) |

* ksmbd 在 20,000 个文件中筛选 `*.pdf`，每批完整扫描 250 次，tmpfs、ext4 上的吞吐中位数分别提高 44.58% 和 35.95%。88 对普通 `*` 枚举未发现可重复的回退。[初始原型和对照](ksmbd-literal-suffix/history/prototype/README.md)
* CIFS 在已完整缓存的 32,768 项目录上，单进程与 4 进程普通 `ls` 的吞吐中位数分别提高 7.85% 和 87.54%。原测试 66 对，另做 [4 KiB 补测](cifs-cached-readdir/results/4k/summary.csv) 24 轮。每个读者每轮至少 11 秒。[初始原型](cifs-cached-readdir/history/prototype/README.md) · [保留原互斥范围的复测](cifs-cached-readdir/history/mutex/README.md)

## 复核已保存的数据

在本目录运行以下命令。使用 Python 3.10 或更高版本，无需启动虚拟机。脚本在临时副本中复算、比对 CSV 和提交说明，并检查文档链接。

```bash
python3 -B common/check.py
```

[共用脚本与联合记录](common/README.md)保留了跨优化的原始数据和构建环境。各优化目录中的历史摘要按测试用例从联合记录提取，不应重复累计。部分脚本和原始路径使用相对符号链接，复制资料时请保留整个目录结构。历史日志中的绝对路径按测试时的原文保留。
