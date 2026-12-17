# SMB 服务端优化补丁与测试目录

下表按提交从新到旧排列。变基后可用完整的 Subject 在内核仓库中查找补丁。各目录的实测记录和复测配置保留了当时的提交号。

| 整理时的提交号 | 测试目录 | Subject |
| --- | --- | --- |
| `7e41189ccd7c` | [`unsupported-query-info-reply`](unsupported-query-info-reply/README.md) | `smb/server: shrink compound replies for unsupported QUERY_INFO classes` |
| `77d398c61928` | [`five-command-reply`](five-command-reply/README.md) | `smb/server: size five-command compounds for reparse point queries` |
| `d5bbd8dd6b5f` | [`unsupported-fsctl-reply`](unsupported-fsctl-reply/README.md) | `smb/server: use small error replies for unsupported FSCTLs` |
| `d5b2f8e95e37` | [`fixed-compound-reply`](fixed-compound-reply/README.md) | `smb/server: reserve small buffers for fixed-size replies in compounds` |
| `8e225b509759` | [`compound-security-reply`](compound-security-reply/README.md) | `smb/server: bound compound replies for security queries` |
| `56b0fa9f0c1b` | [`normalized-name-reply`](normalized-name-reply/README.md) | `smb/server: bound normalized name replies by OutputBufferLength` |
| `c26c7cbfb880` | [`short-name-reply`](short-name-reply/README.md) | `smb/server: use small compound replies for short name queries` |
| `d5bcdaabbba7` | [`fixed-query-info-reply`](fixed-query-info-reply/README.md) | `smb/server: bound compound replies for fixed-size QUERY_INFO classes` |
| `e27284baeb30` | [`ea-reply`](ea-reply/README.md) | `smb/server: bound extended attribute replies by OutputBufferLength` |
| `87d91ed72fd2` | [`ioctl-reply`](ioctl-reply/README.md) | `smb/server: bound variable IOCTL replies by MaxOutputResponse` |
| `4e27dc0daeb4` | [`compound-write-reply`](compound-write-reply/README.md) | `smb/server: bound compound reply space for writes` |
| `f968d810a8a2` | [`compound-read-reply`](compound-read-reply/README.md) | `smb/server: bound compound reply space for short reads` |
| `450bd03d7240` | [`stream-reply`](stream-reply/README.md) | `smb/server: limit stream information replies to the requested length` |
| `2a1b95b38c0a` | [`fsctl-reply`](fsctl-reply/README.md) | `smb/server: use small reply buffers for fixed-size FSCTLs` |
| `0b789575ff36` | [`security-reply`](security-reply/README.md) | `smb/server: use a small reply buffer for standalone security queries` |
| `3c4417626b9e` | [`dir-reply`](dir-reply/README.md) | `smb/server: size directory replies by the requested output length` |

复合写测试的脚本位于 [`compound-write-reply/libsmb2/`](compound-write-reply/libsmb2/)。
