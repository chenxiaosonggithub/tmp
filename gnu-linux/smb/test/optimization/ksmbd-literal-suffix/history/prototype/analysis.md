# ksmbd 在遍历前识别固定后缀

[server-suffix.patch](server-suffix.patch) 修改 `fs/smb/server/smb2pdu.c` 的 `smb2_query_dir()` 与 `__query_dir()`。例如用户在客户端发出 `*.pdf` 查询时，原来要针对每个文件名运行 `fs/smb/server/misc.c:match_pattern()`。遇到开头的星号后，通用算法需要不断尝试不同的起点，直到消耗完整个名字。

当且仅当模式首字节为 `*` 且余下部分非空、没有 `*` 或 `?` 时，完整匹配只有一个可能的起始位置，即文件名的字节数减去后缀字节数。补丁把后缀长度缓存在本次 QUERY_DIRECTORY 的私有结构里。逐项先排除过短名字，再用有长度限制的 `strncasecmp()` 比较末尾。一次请求只分析一次模式，匹配工作量不再随文件名前缀增长。Linux 内核的 `lib/string.c` 与原函数都按字节做 `tolower`，未引入新的 Unicode 大小写规则。VFS 文件名的有效字节中不含 NUL，比较不依赖末尾有终止符。

* `*` 的后缀长度为零，继续走原路径。多星号、问号、纯字面模式也走原路径。点目录的独立处理、共享的 veto 过滤、权限检查、条目填充、翻页和返回状态沿用原实现。
* [query.c](scripts/query.c) 在 qemu99 上用 libsmb2 协商 SMB 3.1.1，同一样本复用一个连接。每次计时单位包括 CREATE 目录、所有 FILE_ID_FULL_DIRECTORY_INFORMATION 查询、收到 NO_MORE_FILES 以及 CLOSE。输出缓冲为 64 KiB。登录、协商、首轮完整扫描和断开连接不计时。每次扫描都逐项与预热时记录的 UTF-16 文件名及顺序比较，并核对数据页数。
* [fixture.py](scripts/fixture.py) 生成同一批名称。主目录有 20,000 个条目，名称类似 `project-00-2026-12-01-report-revision-000000.pdf`，200 项命中，含大小写变体。短名目录为 8,192 项，256 项命中。全量 `*` 含点目录，共 20,002 项，返回 57 个数据页。普通 Linux CIFS 的 `SMB2_query_directory_init()` 在 `fs/smb/client/smb2pdu.c` 中发送 `*`，不能把后缀筛选成绩用于预测普通 Linux 挂载后的目录遍历。
* [verify.py](scripts/verify.py) 对 21 个组合独立生成预期集合，另外逐字节比较两个版本的输出和顺序。216 项的边界目录用 1 KiB 输出缓冲，覆盖长名、重复后缀、名称恰好等于后缀、隐藏文件、中文、emoji、无命中、通配和纯字面。仅对这组已知输入用 Python 生成预期，问号只出现在 ASCII 扩展名位置。验证了 tmpfs 一对、ext4 测试阶段四对，ext4 阶段仅 `docs` 在 ext4 上。未覆盖所有 SMB 信息级别或所有客户端。
