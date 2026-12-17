# SMB 服务端优化补丁与测试目录

按补丁的完整 Subject 查找测试目录。点击目录名可查看测试结果和复测步骤。

| 测试目录 | Subject |
| --- | --- |
| [`unsupported-query-info-reply`](unsupported-query-info-reply/README.md) | `smb/server: shrink compound replies for unsupported QUERY_INFO classes` |
| [`five-command-reply`](five-command-reply/README.md) | `smb/server: size five-command compounds for reparse point queries` |
| [`unsupported-fsctl-reply`](unsupported-fsctl-reply/README.md) | `smb/server: use small error replies for unsupported FSCTLs` |
| [`fixed-compound-reply`](fixed-compound-reply/README.md) | `smb/server: reserve small buffers for fixed-size replies in compounds` |
| [`compound-security-reply`](compound-security-reply/README.md) | `smb/server: bound compound replies for security queries` |
| [`normalized-name-reply`](normalized-name-reply/README.md) | `smb/server: bound normalized name replies by OutputBufferLength` |
| [`short-name-reply`](short-name-reply/README.md) | `smb/server: use small compound replies for short name queries` |
| [`fixed-query-info-reply`](fixed-query-info-reply/README.md) | `smb/server: bound compound replies for fixed-size QUERY_INFO classes` |
| [`ea-reply`](ea-reply/README.md) | `smb/server: bound extended attribute replies by OutputBufferLength` |
| [`ioctl-reply`](ioctl-reply/README.md) | `smb/server: bound variable IOCTL replies by MaxOutputResponse` |
| [`compound-write-reply`](compound-write-reply/README.md) | `smb/server: bound compound reply space for writes` |
| [`compound-read-reply`](compound-read-reply/README.md) | `smb/server: bound compound reply space for short reads` |
| [`stream-reply`](stream-reply/README.md) | `smb/server: limit stream information replies to the requested length` |
| [`fsctl-reply`](fsctl-reply/README.md) | `smb/server: use small reply buffers for fixed-size FSCTLs` |
| [`security-reply`](security-reply/README.md) | `smb/server: use a small reply buffer for standalone security queries` |
| [`dir-reply`](dir-reply/README.md) | `smb/server: size directory replies by the requested output length` |

复合写测试的脚本位于 [`compound-write-reply/libsmb2/`](compound-write-reply/libsmb2/)。
