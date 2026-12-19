# CIFS 复用上个缓冲区未装下的目录项

[client-resume.patch](client-resume.patch) 修改 `fs/smb/client/cached_dir.h` 和 `fs/smb/client/readdir.c:emit_cached_dirents()`。完整目录已缓存时，每个 getdents64 调用原本都从链表头跳过所有更早的节点。目录共 N 项、每次装 B 项时，顺序读取反复跳过的节点数为 O(N²/B)。固定缓冲下，单个连续读者现在可以近似线性遍历。

* 每个目录缓存增加一个指针，记录上次 `dir_emit()` 未能放进用户缓冲区的那一项。只有当前位置与该项记录的位置完全一致才从此处重试。位置不符仍从头扫描，保留原有位置空洞处理。比最后一个位置大时直接结束。目录项在有效缓存中按递增位置排列，持 `de_mutex` 访问，节点随缓存对象释放。多个读者会覆盖提示，可能降低命中率。
* qemu98 固定运行基线 ksmbd。qemu99 用 `vers=3.1.1,username=root,nosharesock,cache=none` 挂载。这里 `cache=none` 仍允许目录项缓存。每个样本重新加载模块和挂载，先列一次目录，核对 `/proc/fs/cifs/open_dirs` 有 32,768 个有效条目。计时前后 `QueryDirectories` 均为 226 次、0 失败。首扫及网络回填成本未计入。
* [getdents.c](scripts/getdents.c) 每次重新打开目录、读到 EOF、关闭。预热时校验 32,768 个文件名、点目录、顺序、偏移、两个文件描述符交错读取、跳转、回绕和重复 EOF。计时中逐次验记录长度和条数，计时后再比对顺序与偏移。4 KiB 小缓冲用于观察反复扫描的放大效应，仅两对。
* [ls.py](scripts/ls.py) 每样本启动 200 次 GNU ls，包含进程启动和向 `/dev/null` 输出，不排序。计时前后比对完整输出，再在独立临时目录检查创建、改名、删除、重新打开与空目录。独立的 [tracefs 记录](results/logs/ls-syscalls.log) 显示该版本 ls 一次请求 1 MiB，整个目录只调用三次 getdents64，因而节省的重复遍历远少于 32 KiB 测试。
