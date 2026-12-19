# 尚未提交的 SMB 优化

## 已实测的三个 ksmbd 原型

以下三项均以 `fcecfcd6597b` 为基线，每项四对样本。表中变化按两版吞吐中位数计算，未确认稳定提速，均未提交。

| 优化和报告 | 负载 | 吞吐变化 | 复测资料 |
|---|---|---:|---|
| [ksmbd 解密后原地解析](ksmbd-decrypt-in-place/README.md) | 1 MiB 加密写 | +1.12% | [方法](ksmbd-decrypt-in-place/methods.md) · [脚本](ksmbd-decrypt-in-place/scripts/) · [结果](ksmbd-decrypt-in-place/results/summary.csv) |
| [ksmbd 内嵌首个 READ 附加对象](ksmbd-inline-aux/README.md) | 4 KiB 读 | −0.34% | [方法](ksmbd-inline-aux/methods.md) · [脚本](ksmbd-inline-aux/scripts/) · [结果](ksmbd-inline-aux/results/summary.csv) |
| [ksmbd 合并出队唤醒](ksmbd-dequeue-wake/README.md) | 4 KiB 写 | +0.33% | [方法](ksmbd-dequeue-wake/methods.md) · [脚本](ksmbd-dequeue-wake/scripts/) · [结果](ksmbd-dequeue-wake/results/summary.csv) |

[联合测试报告](common/io/README.md) · [双机复测方法](common/io/methods.md) · [共用脚本](common/io/scripts/) · [原始数据](common/io/results/)

## 尚未实测的六个想法

[候选索引](ideas/README.md)中的每项都记录了相关代码位置、预期收益和建议的测试场景。

* [大目录遍历复用 UTF-16 缓冲区](ideas/ksmbd-utf16-buffer/README.md)
* [合并客户端的 RFC1002 前缀与单段请求头](ideas/cifs-rfc1002-header/README.md)
* [加密 WRITE 的客户端私有页复用](ideas/cifs-encrypted-write-pages/README.md)
* [排队 READ 的剩余头和数据一起提交](ideas/ksmbd-queued-read/README.md)
* [常见 DOS 扩展属性一次读取](ideas/ksmbd-dos-xattr/README.md)
* [非链式压缩 READ 省去整包拼接](ideas/ksmbd-compressed-read/README.md)

## 复核已保存的数据

在本目录执行以下命令，用原始日志复算 24 个计时样本，核对三个原型的 CSV、跟踪记录和文档链接。复核只写临时副本，无需启动虚拟机。

```bash
python3 -B common/check.py
```

各原型的脚本和补丁与 [共用目录](common/README.md) 之间使用相对符号链接。复制时请保留整个 `tmp-optimization/` 目录。原始日志中的绝对路径按测试时的原文保留。
