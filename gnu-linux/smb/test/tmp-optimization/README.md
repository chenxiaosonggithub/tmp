# CIFS 与 ksmbd 优化补丁及测试目录

按补丁的完整 Subject 查找测试目录。点击目录名可查看测试结果和复测步骤。

| 测试目录 | Subject |
| --- | --- |
| [`compression-sample`](compression-sample/README.md) | `cifs: size the compression sample buffer for alternate blocks` |
| [`set-info`](set-info/README.md) | `cifs: use small request buffers for short SMB2 SET_INFO` |
| [`query-info`](query-info/README.md) | `cifs: use small request buffers for short SMB2 QUERY_INFO` |
| [`zero-holes`](zero-holes/README.md) | `ksmbd: defer zero buffer allocation until the first hole` |
| [`zero-data`](zero-data/README.md) | `ksmbd: size the zero buffer to the FSCTL_SET_ZERO_DATA range` |
| [`stream-read`](stream-read/README.md) | `ksmbd: reuse the stream xattr buffer for READ replies` |
| [`short-file-all-reply`](short-file-all-reply/README.md) | `ksmbd: limit compound FILE_ALL_INFORMATION replies to the output size` |
| [`ea-value`](ea-value/README.md) | `ksmbd: read extended attribute values directly into the reply` |
| [`snapshot-reparse-reply`](snapshot-reparse-reply/README.md) | `ksmbd: use small replies for snapshot and reparse point queries` |
| [`compound-tail-read`](compound-tail-read/README.md) | `ksmbd: skip the payload reservation for a final compound READ` |
| [`posix-query-name`](posix-query-name/README.md) | `ksmbd: convert short POSIX query names directly into the reply` |
| [`file-all-info-reply`](file-all-info-reply/README.md) | `ksmbd: use a small buffer for standalone FILE_ALL_INFORMATION` |
