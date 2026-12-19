# 如何复测

基线为 `for-ai` 分支的 `fcecfcd6597b15c01e1f1c8bea6b93135b863273`。本次测试对象是三个未提交的独立原型。用户列出的六个提交都已在基线中。基线和变体均从同一份 Git 归档编译成外部模块，每次只应用一个补丁，使用相同的 Kbuild 配置、编译器和内核镜像。选择这种方式便于在相同的两台虚拟机上交替加载模块。

## 构建

在专用 `ai-build` 终端核对身份和工作区，在内核根目录运行。用新的结果目录保存复测数据，以免覆盖本次原始记录。

```bash
d=/home/chenxiaosong/code/tmp/gnu-linux/smb/test/tmp-optimization/common/io
out=$(mktemp -d "$d/retest.XXXXXXXX")
git rev-parse HEAD
git status --short --branch
bash ../x86_64-build.sh all > "$out/build.log" 2>&1
printf 'build_rc=%s\n' "$?" | tee "$out/build.rc"
grep -Ei 'fail|error:|warning:|\*\*\*|^Kernel:|MODPOST|DEPMOD|No change to|configuration written' "$out/build.log"
```

确认 olddefconfig、bzImage、modules、modules_install 四个阶段都成功后继续。脚本用 `git archive` 复制 SMB 和 NLS 到临时目录，不切换分支，不在源码树中打补丁。每次构建会生成独立的 `STAGE`。本次最初准备的源码副本缺少 NLS 头文件，补齐依赖后四个模块全部编译成功。

```bash
bash "$d/scripts/build-variants.sh" > "$out/variants.log" 2>&1 &&
stage=$(sed -n '$s/^STAGE=//p' "$out/variants.log") &&
test -s "$stage/dequeue-wake.ko" &&
bash "$d/scripts/check.sh" "$stage" > "$out/check.log" &&
echo "/tmp/9p/${stage##*/}"
```

可选的多 READ 测试使用本地已有的 libsmb2 6.2 静态库和头文件。将 `usr` 指向解包后的 `libsmb2-dev_6.2+dfsg-3_amd64.deb` 的 usr 目录。本次复用了旧测试缓存 `x86_64-build/pair.8weOYfrU/memory/06/libsmb2/deps/usr`，没有改动该目录。可在本地 x86_64 环境编译，输出到共享的 `stage`。

```bash
lib="$usr/lib/x86_64-linux-gnu/libsmb2.a"
echo "407d312b19bbab7fd250d2b14d02649aa80c09672cb7a309f648f8763c8b0c47  $lib" | sha256sum -c - &&
gcc -O2 -Wall -Wextra -Werror -I"$usr/include" "$d/scripts/compound.c" "$lib" \
    -l:libgssapi_krb5.so.2 -l:libkrb5.so.3 -o "$stage/compound"
```

## 运行

仅在空闲、专用的 Fedora QEMU 测试对上运行。每次启动前检查两机 `start.sh` 使用 `kernel-for-ai/x86_64-build`。启动后核对 `root@gnu`、`uname -r`、`findmnt -M /tmp/9p -t 9p`、`ip -br a show ens2`。两端均进入上一步输出的 `/tmp/9p/smb-opt.*` 目录。每组测试在两个终端各启动一次，间隔不超过 60 秒。

服务端为 qemu98，原有 ksmbd 共享 `[test]` 指向 `/tmp/s_test`。本次启动时该目录不存在，`/tmp` 为 2 GiB tmpfs。直接创建目录，无需格式化或挂载块设备。测试会反复停止和启动 ksmbd、卸载和加载模块。不要在有其他 SMB 用户的环境运行。首次运行前确认无其他共享正在使用。服务端脚本会核验 `srcversion`，保存每个模块的 SHA-256 和 slab 信息。此内核允许加载未签名的外部模块，会记录相应 taint。

```bash
mkdir /tmp/s_test && findmnt -T /tmp/s_test -t tmpfs
bash compare.sh server series 4
# 两端 series 均成功退出后再启动可选用例
bash compound.sh server compound
```

客户端为 qemu99，确认 `/mnt` 空闲，使用测试账号的密码。每次都用新连接挂载。程序只写入自己创建的临时文件，完成后删除文件并卸载。测试内核启用了 CIFS 调试日志，客户端脚本临时降低控制台日志级别，结束后恢复，结果目录不收集客户端内核原始日志。

```bash
export SMB_SERVER=192.168.53.107
read -rsp 'SMB password ' PASSWD && echo
export PASSWD
bash compare.sh client series 4
# 两端 series 均成功退出后再启动可选用例
bash compound.sh client compound
unset PASSWD
```

## 计量与清理

* 每轮顺序为加密 1 MiB 顺序写、普通 4 KiB 顺序读、普通 4 KiB 顺序写。奇数轮先基线，偶数轮先原型。每次重新建 128 MiB 文件。fio 3.36 用 psync、4 个作业、每作业独立的 32 MiB 区间、每作业一个在途 I/O、直接 I/O，预热 2 秒后另起 fio 测 10 秒。每个变体每项 4 轮，共 24 个计时样本。4 KiB 仅指请求尺寸。
* 首轮各模块每次计时前做读写校验。tracefs 独立实例只覆盖校验阶段，计时前删除。保存相关函数调用和 24/32 字节分配的指定调用点，去掉地址与无关事件。多 READ 另用 libsmb2 测试，同样不计时。
* 吞吐取 fio 的 bw_bytes 除以 2²⁰，延迟取 clat 的第 99 百分位。表中百分比为各组中位数之比减一。每对优于基线的轮数按同轮比较，持平不计胜。服务端 CPU 秒来自 /proc/stat 的 user、nice、system、irq、softirq 增量，除以 USER_HZ 和实际传输的 GiB。包含整台虚拟机、同步轮询、fio 启停附近的开销，只作辅助观察。
* 两端脚本都返回 0 后，服务端执行 `systemctl stop ksmbd`，若模块仍加载则执行 `rmmod ksmbd`，仅对本次新建的空目录执行 `rmdir /tmp/s_test`。核实客户端 `/mnt` 未挂载。若原本服务正在运行，应恢复原有模块和服务状态。
* 共享目录中的 `sync` 仅用于轮次同步。若某次失败，保留日志，使用新的运行名称和目录重试，不能复用旧的同步标记。

在构建终端整理结果。可选测试未运行时跳过复制 compound 的命令。

```bash
mkdir "$out/series"
cp "$stage"/logs/series/*.{log,cpu,trace,json} "$out/series/"
mkdir "$out/compound"
cp "$stage"/logs/compound/*.{log,trace} "$out/compound/"
python3 "$d/scripts/summary.py" "$out"
```

本次的 `results/` 中保存了原始 fio JSON、CPU 采样、过滤后的跟踪记录、构建日志及三张 CSV。前两次外部模块准备失败的记录以 `variants-missing-` 开头。
