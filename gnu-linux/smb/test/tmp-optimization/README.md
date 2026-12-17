# CIFS 与 ksmbd 优化补丁及测试目录

下表按提交从新到旧排列。变基后可用完整的 Subject 在内核仓库中查找补丁。各目录的实测记录和复测配置保留了当时的提交号。

| 整理时的提交号 | 测试目录 | Subject |
| --- | --- | --- |
| `d9cfd3031219` | [`compression-sample`](compression-sample/README.md) | `cifs: size the compression sample buffer for alternate blocks` |
| `8ec37781dbfd` | [`set-info`](set-info/README.md) | `cifs: use small request buffers for short SMB2 SET_INFO` |
| `6e12a7b31f81` | [`query-info`](query-info/README.md) | `cifs: use small request buffers for short SMB2 QUERY_INFO` |
| `2647ce6a194b` | [`zero-holes`](zero-holes/README.md) | `ksmbd: defer zero buffer allocation until the first hole` |
| `48ef9a0abed1` | [`zero-data`](zero-data/README.md) | `ksmbd: size the zero buffer to the FSCTL_SET_ZERO_DATA range` |
| `a71fe973692e` | [`stream-read`](stream-read/README.md) | `ksmbd: reuse the stream xattr buffer for READ replies` |
| `5464a9d85760` | [`short-file-all-reply`](short-file-all-reply/README.md) | `ksmbd: limit compound FILE_ALL_INFORMATION replies to the output size` |
| `749d2289f909` | [`ea-value`](ea-value/README.md) | `ksmbd: read extended attribute values directly into the reply` |
| `77db38a51d9b` | [`snapshot-reparse-reply`](snapshot-reparse-reply/README.md) | `ksmbd: use small replies for snapshot and reparse point queries` |
| `739de0e3ae66` | [`compound-tail-read`](compound-tail-read/README.md) | `ksmbd: skip the payload reservation for a final compound READ` |
| `2d2508e359d8` | [`posix-query-name`](posix-query-name/README.md) | `ksmbd: convert short POSIX query names directly into the reply` |
| `6605b7daee45` | [`file-all-info-reply`](file-all-info-reply/README.md) | `ksmbd: use a small buffer for standalone FILE_ALL_INFORMATION` |
