# ksmbd 解密后跳过整包 memmove

[优化总览](../README.md) · [补丁](decrypt-in-place.patch) · [测试脚本](scripts/) · [复测方法](methods.md) · [汇总](results/summary.csv) · [逐轮样本](results/samples.csv) · [跟踪计数](results/trace.csv)

**未提交的独立原型。** 加密写吞吐中位数提高 1.12%，两组范围重叠，尚不能确认稳定提速。

| 独立原型及负载 | 基线 MiB/s | 原型 MiB/s | 吞吐变化 | 吞吐较高的轮数 | P99 μs，基线 → 原型 | CPU 秒/GiB，基线 → 原型 |
|---|---:|---:|---:|---:|---:|---:|
| [解密后原地解析](decrypt-in-place.patch)，1 MiB 加密写 | 377.39 | 381.64 | +1.12% | 3/4 | 12320.77 → 12255.23 | 3.180 → 3.085 |

## 改动与验证

`smb2pdu.c:13908` 的 `smb3_decrypt_req()` 在 `ksmbd_crypt_message()` 成功返回后，将 `original_msg_size` 字节从原缓冲区偏移 56 搬到偏移 4。1 MiB WRITE 每次能少搬一次载荷和 SMB 请求头。加密、认证及会话匹配流程保持原样。

原型把变换头最后 4 字节改作内层 RFC1002 长度，将 `request_buf` 移到偏移 52。新字段 `request_buf_base` 始终指向可释放地址。普通请求的两个指针相同，解压成功时释放原分配并同时更新它们，失败时由工作项清理。工作项从 376 增至 384 字节，本次 x86_64 内核的 slab 槽位仍为 384 字节。其他配置需重新测量。

[反汇编](../common/io/results/check.log)显示原型仍调用 `ksmbd_crypt_message`，移除了该函数内的 `memmove`。加密校验阶段两版均有 154 次解密。未覆盖加密叠加压缩，当前 Linux 客户端在 `client/smb2pdu.c:5428` 排除了这种组合。下一步应覆盖该路径的缓冲区替换和清理，并在更高并发、不同写入尺寸和非 x86 架构上复测。

## 测试资料

本项负载为1 MiB 加密写，基线为 `fcecfcd6597b`。两台 Fedora 虚拟机各 4 vCPU，SMB 3.1.1，ksmbd 共享位于 tmpfs。每个版本 4 轮，每轮预热 2 秒、计时 10 秒。上表取各版中位数，吞吐变化用未取整的中位数计算。

[联合测试](../common/io/README.md)保留共用的构建和运行记录。上方三张表仅含本项及对应基线，复合请求中的同一份基线跟踪由三个原型共享。
