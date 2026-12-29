# Linux 内核中的网络文件系统

## 网络文件系统

对应 [fs/Kconfig:339](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/fs/Kconfig#n339) 中的 `CONFIG_NETWORK_FILESYSTEMS` 配置项。

| 文件系统 | 源码目录 | 说明 |
|---|---|---|
| **NFS** | [`fs/nfs/`](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/fs/nfs) | Linux/Unix 常用的网络文件系统客户端 |
| **NFSD** | [`fs/nfsd/`](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/fs/nfsd) | NFS 服务端 |
| **SMB/CIFS** | [`fs/smb/client/`](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/fs/smb/client) | SMB 客户端，支持访问 Windows、Samba 共享目录 |
| **KSMBD** | [`fs/smb/server/`](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/fs/smb/server) | 内核态 SMB 服务端 |
| **CephFS** | [`fs/ceph/`](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/fs/ceph) | Ceph 分布式文件系统 |
| **AFS** | [`fs/afs/`](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/fs/afs) | Andrew 分布式文件系统 |
| **Coda** | [`fs/coda/`](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/fs/coda) | 支持断网操作和客户端缓存的分布式文件系统 |
| **9P** | [`fs/9p/`](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/fs/9p) | Plan 9 文件系统，常用于 QEMU 虚拟机与宿主机共享目录 |

## 其他分布式、集群文件系统

这些没有归类到 `CONFIG_NETWORK_FILESYSTEMS` 菜单下，但也涉及网络通信。

| 文件系统 | 源码目录 | 说明 |
|---|---|---|
| **OrangeFS** | [`fs/orangefs/`](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/fs/orangefs) | 面向高性能计算的并行分布式文件系统 |
| **GFS2** | [`fs/gfs2/`](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/fs/gfs2) | 共享块设备的集群文件系统 |
| **OCFS2** | [`fs/ocfs2/`](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/fs/ocfs2) | Oracle 开发的共享磁盘集群文件系统 |

## 网络文件系统相关的公共模块

如果是为了研究内核源码，以下目录也值得关注。

| 源码目录 | 功能 |
|---|---|
| [`fs/netfs/`](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/fs/netfs) | 网络文件系统通用 I/O 框架、FS-Cache |
| [`fs/cachefiles/`](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/fs/cachefiles) | 基于本地文件系统的持久化缓存 |
| [`fs/nfs_common/`](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/fs/nfs_common) | NFS 客户端和服务端公共代码 |
| [`fs/lockd/`](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/fs/lockd) | NFS 网络锁管理 |
| [`fs/exportfs/`](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/fs/exportfs) | 文件系统导出支持 |
| [`fs/dlm/`](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/fs/dlm) | 分布式锁管理器 |
| [`net/sunrpc/`](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/net/sunrpc) | NFS 使用的 RPC 协议 |
| [`net/ceph/`](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/net/ceph) | Ceph 网络通信协议 |
| [`net/9p/`](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/net/9p) | 9P 协议及传输层 |
| [`net/rxrpc/`](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/net/rxrpc) | AFS 使用的 RPC 协议 |

# 内核文件系统及相关模块的用户态工具

| 文件系统或模块 | 官方源码仓库 | 常用工具及用途 |
|---|---|---|
| NFS / NFSD | [nfs-utils](https://git.linux-nfs.org/cgit/steved/nfs-utils.git/) | `mount.nfs` 挂载共享，`exportfs` 管理导出目录，`rpc.nfsd` 启动和配置内核 NFS 服务端 |
| NFSv4 | [nfs4-acl-tools](https://git.linux-nfs.org/cgit/steved/nfs4-acl-tools.git/) | `nfs4_getfacl` 和 `nfs4_setfacl` 读取和设置 NFSv4 访问控制列表 |
| SMB/CIFS 客户端 | [cifs-utils](https://git.samba.org/?p=cifs-utils.git) | `mount.cifs` 挂载 SMB 共享，`smbinfo` 查询文件信息 |
| KSMBD 服务端 | [ksmbd-tools](https://github.com/cifsd-team/ksmbd-tools) | `ksmbd.mountd` 处理认证和共享配置，`ksmbd.adduser` 和 `ksmbd.addshare` 管理用户和共享 |
| CephFS | [Ceph](https://github.com/ceph/ceph) | `mount.ceph` 使用内核客户端挂载 CephFS |
| AFS | [kafs-client](https://git.infradead.org/users/dhowells/kafs-client.git) | 配置内核 AFS 客户端，使用 `aklog-kafs` 获取认证令牌 |
| Coda | [Coda](https://github.com/cmusatyalab/coda) | `venus` 管理客户端缓存并与服务端通信 |
| 9P | [diod](https://github.com/chaos/diod) | `diod` 提供 9P2000.L 服务，`mount.diod` 帮助内核客户端挂载共享 |
| OrangeFS | [OrangeFS](https://github.com/waltligon/orangefs) | `pvfs2-client-core` 处理内核客户端请求，`pvfs2-ping` 检查服务端连通性 |
| GFS2 | [gfs2-utils](https://gitlab.com/linux-gfs2/gfs2-utils) | `mkfs.gfs2` 创建文件系统，`fsck.gfs2` 检查和修复文件系统 |
| OCFS2 | [ocfs2-tools](https://github.com/markfasheh/ocfs2-tools) | `mkfs.ocfs2`、`mount.ocfs2` 和 `fsck.ocfs2` 分别用于创建、挂载和检查文件系统 |
| DLM | [dlm](https://gitlab.com/linux-gfs2/dlm) | `dlm_controld` 管理集群锁空间，`dlm_tool` 查看锁空间和锁状态 |
| CacheFiles / FS-Cache | [cachefilesd](https://git.kernel.org/pub/scm/linux/kernel/git/dhowells/cachefilesd.git/) | `cachefilesd` 管理本地磁盘缓存，在空间不足时清理缓存文件 |
| FUSE | [libfuse](https://github.com/libfuse/libfuse) | 提供 FUSE 用户态库和挂载、卸载工具 `fusermount3` |

# 开源用户态网络文件系统与文件共享服务

项目名链接到官方源码仓库或组件目录。平台列举常见使用环境。许可证针对所列开源实现，`+` 表示也可使用该许可证的后续版本。操作系统和额外安装的驱动有各自的许可条款。

## 文件共享服务端

| 项目 | 运行平台 | 主要许可证 | 协议与用途 |
|---|---|---|---|
| [NFS-Ganesha](https://github.com/nfs-ganesha/nfs-ganesha) | Linux、Unix | LGPLv3+ | 用户态 NFSv3、NFSv4 服务端，通过文件系统抽象层（[FSAL](https://github.com/nfs-ganesha/nfs-ganesha/tree/next/src/FSAL)）导出本地目录、CephFS 或 GlusterFS |
| [Samba](https://git.samba.org/?p=samba.git) | Linux、Unix | GPLv3+ | `smbd` 提供 SMB 文件共享，`smbclient` 从命令行访问共享 |
| [UNFS3](https://github.com/unfs3/unfs3) | Linux、macOS、Windows | BSD-3-Clause | 用户态 NFSv3 服务端，主要在 Linux 上开发和测试 |
| [Netatalk](https://github.com/Netatalk/netatalk) | Linux、BSD 等 | GPLv2 | 通过 Apple Filing Protocol（AFP）为 Mac 等客户端提供文件共享 |
| [diod](https://github.com/chaos/diod) | Linux | GPLv2+ | 通过 9P2000.L 导出目录，可配合 Linux 内核 9P 客户端使用 |

## 远程目录挂载

Linux 上的用户态文件系统常通过 FUSE（[`fs/fuse/`](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/fs/fuse)）接收内核请求。Windows 上的 SSHFS-Win 和 NFS-Win 通过 [WinFsp](https://github.com/winfsp/winfsp) 将远程目录映射为驱动器。macOS 上使用 FUSE 挂载通常需要另装驱动，使用系统原生接口的项目见[桌面与移动端文件访问](#桌面与移动端文件访问)。

| 项目 | 客户端平台 | 主要许可证 | 挂载方式 |
|---|---|---|---|
| [SSHFS](https://github.com/libfuse/sshfs) | Linux、BSD、macOS | GPLv2 | 通过 SSH 的 SFTP 子系统挂载远程目录 |
| [fuse-nfs](https://github.com/sahlberg/fuse-nfs) | Linux | GPLv3 | 通过 FUSE 和 libnfs 挂载 NFSv3 或 NFSv4 导出目录 |
| [SSHFS-Win](https://github.com/winfsp/sshfs-win) | Windows | GPLv2+ | SSHFS 的 Windows 移植版，通过 SFTP 访问远程目录 |
| [NFS-Win](https://github.com/winfsp/nfs-win) | Windows | GPLv3 | fuse-nfs 的 Windows 移植版，将 NFS 共享映射为网络驱动器 |
| [rclone mount](https://github.com/rclone/rclone) | Linux、macOS、Windows、FreeBSD | MIT | 挂载 SFTP、WebDAV、S3 等后端，Windows 版使用 WinFsp |

## 分布式文件系统及其用户态客户端

| 项目 | 客户端平台 | 主要许可证 | 实现与用途 |
|---|---|---|---|
| [GlusterFS](https://github.com/gluster/glusterfs) | Linux | GPLv2 或 LGPLv3+ | 将多台服务器上的存储组成卷，客户端通过 FUSE 挂载卷 |
| [Ceph-FUSE](https://github.com/ceph/ceph) | Linux | LGPLv2.1 | `ceph-fuse` 在用户态实现 CephFS 客户端。[`mount.ceph`](#内核文件系统及相关模块的用户态工具) 则调用内核客户端 |
| [JuiceFS 社区版](https://github.com/juicedata/juicefs) | Linux、macOS、Windows | Apache-2.0 | 文件数据存入对象存储，元数据单独管理，多台客户端可共享同一文件系统 |
| [MooseFS 社区版](https://github.com/moosefs/moosefs) | Linux、FreeBSD、macOS | GPLv2 | `mfsmount` 挂载分布式文件系统，文件分块保存在多台存储服务器上 |
| [SeaweedFS](https://github.com/seaweedfs/seaweedfs) | Linux、macOS、Windows、FreeBSD | Apache-2.0 | `weed mount` 连接 Filer，将远程目录树挂载到本机 |
| [Hadoop HDFS 的 fuse-dfs](https://github.com/apache/hadoop/tree/trunk/hadoop-hdfs-project/hadoop-hdfs-native-client/src/main/native/fuse-dfs) | Linux | Apache-2.0 | 通过 FUSE 和 libhdfs 访问 HDFS 文件和目录 |

## 对象存储挂载客户端

下表的开源许可证适用于客户端代码。远端存储服务有各自的使用条款，挂载后的文件操作也可能受对象存储语义限制。

| 项目 | 客户端平台 | 主要许可证 | 存储后端与特点 |
|---|---|---|---|
| [s3fs-fuse](https://github.com/s3fs-fuse/s3fs-fuse) | Linux、macOS、FreeBSD | GPLv2+ | 挂载 S3 及兼容服务的存储桶，保留原有对象格式 |
| [Mountpoint for Amazon S3](https://github.com/awslabs/mountpoint-s3) | Linux | Apache-2.0 | 面向高吞吐量读写的 S3 挂载客户端，支持部分 POSIX 操作 |
| [Cloud Storage FUSE](https://github.com/GoogleCloudPlatform/gcsfuse) | Linux | Apache-2.0 | 通过 `gcsfuse` 挂载 Google Cloud Storage 存储桶 |
| [BlobFuse](https://github.com/Azure/azure-storage-fuse) | Linux | MIT | 通过 FUSE 访问 Azure Blob Storage 容器中的对象 |

## 桌面与移动端文件访问

这些项目把远程文件接入桌面环境或系统文件选择器。Android 的存储访问框架（SAF）和 Apple 的 File Provider 允许应用按授权访问文件，无需将远程目录挂载到全局路径。

| 项目 | 平台 | 主要许可证 | 系统接口与用途 |
|---|---|---|---|
| [GVfs](https://gitlab.gnome.org/GNOME/gvfs) | Linux / GNOME | LGPLv2+ | 为 GIO 应用提供 SMB、SFTP、WebDAV 等远程文件访问后端 |
| [Nextcloud Desktop](https://github.com/nextcloud/desktop) | macOS | GPLv2+ | 通过 [File Provider](https://github.com/nextcloud/documentation/blob/master/user_manual/desktop/macosfileprovider.rst) 在 Finder 中按需下载 Nextcloud 文件 |
| [CloudDrive](https://github.com/dokisekai/CloudDrive) | macOS | AGPLv3 | 通过 File Provider 在 Finder 中访问 WebDAV 目录和 Cryptomator 加密库 |
| [CIFS Documents Provider](https://github.com/wa2c/cifs-documents-provider) | Android | MIT | 通过 SAF 向应用提供 SMB、FTP、FTPS 和 SFTP 访问 |
| [RSAF](https://github.com/chenxiaolong/RSAF) | Android | GPLv3 | 将 rclone 支持的远程存储接入 SAF |
| [Nextcloud iOS](https://github.com/nextcloud/ios) | iOS、iPadOS | GPLv3+，附 App Store 例外 | 通过 File Provider 在系统“文件”应用中访问 Nextcloud |
| [ownCloud iOS](https://github.com/owncloud/ios-app) | iOS、iPadOS | GPLv3 | 通过 File Provider 在系统“文件”应用中访问 ownCloud |

## OpenHarmony（开源鸿蒙）

以下两个用户态组件来自 [OpenHarmony 分布式文件服务](https://github.com/openharmony/filemanagement_dfs_service)，采用 [Apache-2.0](https://github.com/openharmony/filemanagement_dfs_service/blob/master/LICENSE) 许可证。

| 组件 | 职责 |
|---|---|
| [CloudFileDaemon](https://github.com/openharmony/filemanagement_dfs_service/tree/master/services/cloudfiledaemon) | 基于 FUSE 处理云盘文件操作，按需[读取云端文件数据](https://github.com/openharmony/filemanagement_dfs_service/blob/master/services/cloudfiledaemon/src/cloud_disk/file_operations_cloud.cpp) |
| [DistributedFileDaemon](https://github.com/openharmony/filemanagement_dfs_service/tree/master/services/distributedfiledaemon) | 通过分布式软总线接入其他设备，管理跨设备传输和挂载。[HMDFS 文件系统本身在内核中实现](https://github.com/openharmony/filemanagement_dfs_service/blob/master/README_zh.md) |

