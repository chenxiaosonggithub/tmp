# ksmbd 的 4 KiB copy_file_range 对比

**Subject** `smb/server: use small reply buffers for fixed-size FSCTLs` · [补丁索引](../README.md)

在同一对 Fedora QEMU 虚拟机上，每轮连续复制 60,000 个 4 KiB 块。目标提交的中位耗时在非 POSIX 挂载下降低 55.96%，在 POSIX 挂载下降低 58.43%。全部 20 次正式计时在 12.875～35.657 秒之间。

## 两版耗时

单位为秒。差值为目标提交减去父提交，变化率以父提交为基线。表中用未舍入的原始数据计算差值和变化率。

| 挂载方式 | 指标 | 父提交 | 目标提交 | 差值 | 变化率 |
| --- | --- | ---: | ---: | ---: | ---: |
| 非 POSIX（nounix） | 中位数 | 33.926 | 14.942 | -18.984 | -55.96% |
| 非 POSIX（nounix） | 平均值 | 34.151 | 14.856 | -19.295 | -56.50% |
| POSIX（posix） | 中位数 | 33.514 | 13.930 | -19.584 | -58.43% |
| POSIX（posix） | 平均值 | 33.629 | 14.205 | -19.424 | -57.76% |

## 各轮计时

单位为秒。点击版本可查看相应的 hyperfine 原始 JSON。

| 挂载方式 | 版本 | 第 1 轮 | 第 2 轮 | 第 3 轮 | 第 4 轮 | 第 5 轮 | 标准差 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 非 POSIX（nounix） | [父提交](parent-nounix/time.json) | 33.995 | 33.561 | 33.616 | 33.926 | 35.657 | 0.863 |
| 非 POSIX（nounix） | [目标提交](target-nounix/time.json) | 13.739 | 14.942 | 14.740 | 15.117 | 15.742 | 0.728 |
| POSIX（posix） | [父提交](parent-posix/time.json) | 33.965 | 34.199 | 33.514 | 33.154 | 33.312 | 0.441 |
| POSIX（posix） | [目标提交](target-posix/time.json) | 15.524 | 15.182 | 12.875 | 13.515 | 13.930 | 1.120 |

## 测试方法

- 先测目标提交 `5b4ea09cd64144070863177e2c1d279eeeccb5b6`，再测其第一父提交 `adae79b9956dce8b92f51693e9b6dbf7085eb978`。每次在 x86_64 下执行 `bash ../x86_64-build.sh all`，确认内核及模块构建、安装成功，再重启两台虚拟机。两版的挂载顺序均为 `nounix`、`posix`。
- 客户端为 qemu99（192.168.53.108），服务端为 qemu98（192.168.53.107）。使用虚拟机实际地址挂载 `//192.168.53.107/test`，固定参数为 `username=root,vers=3.1.1,nohandlecache`。两轮复用同一块现有的 ext4 测试盘和同一份 ksmbd 配置。
- 先从 /dev/urandom 一次性生成 4,096,000 字节的 [input.bin](input.bin)。所有测试使用同一份输入。每轮启动 60 次 xfs_io，每次按相同顺序复制源文件的 1,000 个 4 KiB 区间到目标文件相应位置。重复覆盖同一目标文件会复用缓存。
- 每组预热 1 轮、正式计时 5 轮。hyperfine 的 prepare 在每轮前清零并同步目标，conclude 在每轮后用 cmp 校验，这两步均在计时外。计时包含 Bash 循环、xfs_io 启动、文件操作和复制。另做的小规模试跑只用于选取循环次数，未计入结果。
- 两台虚拟机两版的内核版本均为 `7.4.0-rc6+`。构建配置、bzImage、cifs.ko 哈希相同。已核对运行中的 ksmbd 模块 Build ID，目标提交为 `bad160198235e8bea81d9edfb823e5d23453dc2f`，父提交为 `7678589f79c3a7f97760f5e3954d335fef61e324`。详见[目标构建](target-artifacts.txt)、[父提交构建](parent-artifacts.txt)、[目标服务端](target-server.txt)和[父提交服务端](parent-server.txt)。

## 复制路径与校验

每组的 CIFS IOCTL 计数从 1 增至 720,001，增量等于 6 轮 × 60,000 次 × 2，与请求恢复密钥和执行 COPYCHUNK_WRITE 的路径相符。每组 IOCTL 失败增量均为 0，客户端会话和共享均无重连，含预热共 24 轮 cmp 全部通过。

[客户端按命令统计的累计耗时](ioctl.tsv)取自 /proc/fs/cifs/Stats 中命令 11 的 Total Time 差值，按每秒 1,000 个 jiffies 换算。此项包含预热，用于核对整体趋势。

| 挂载方式 | 父提交累计秒数 | 目标提交累计秒数 | 差值（秒） | 变化率 |
| --- | ---: | ---: | ---: | ---: |
| 非 POSIX | 196.560 | 83.074 | -113.486 | -57.74% |
| POSIX | 193.507 | 80.950 | -112.557 | -58.17% |

两版服务端全局状态均记录到 41,280 次 not_found 和 8 次 other，覆盖了挂载、试跑和所有命令。正式计时结束后，单独运行 10 次 `xfs_io -c stat testfile`，均成功，not_found 增加 570 次，SMB2_IOCTL 保持不变。这个对照表明不执行复制也会出现此类查询状态。详见[对照前](stat-only-before.txt)与[对照后](stat-only-after.txt)。

结果适用于这组反复复制小区间的负载。两版按固定顺序各启动一次，未交替重复启动，虚拟机调度和缓存状态可能影响具体幅度。

## 复算与复现

在本目录下执行 `bash compare.sh` 核验日志并生成 [comparison.json](comparison.json) 和 [ioctl.tsv](ioctl.tsv)。[汇总表](comparison.tsv)保留未舍入数值。

在客户端使用 [copy.sh](copy.sh) 重跑时，确保 /mnt 未被占用，并使用新的结果目录。两版在同一输入下分别执行以下命令。挂载时可按提示输入 SMB 密码。

```bash
for mode in nounix posix; do
    bash copy.sh //192.168.53.107/test "$mode" 60 "retest-$mode" input.bin || break
done
```

已清除共享上的临时文件并卸载测试挂载，停止本轮启动的 ksmbd。QEMU 关机时曾报告 qemu-ifdown 返回 256，后续两台虚拟机均成功启动，正式测试无重连。[源码已恢复](restored.txt)到原分支及原 HEAD，构建目录保留父提交的产物。
