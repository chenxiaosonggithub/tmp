// SPDX-License-Identifier: GPL-2.0-only
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <stdbool.h>
#include <stddef.h>
#include <string.h>
#include <assert.h>
#include <errno.h>
#include <sys/types.h>
typedef uint32_t __be32;
typedef int64_t s64;
#define KSMBD_DEFAULT_GFP 0
#define ksmbd_debug(...) do{}while(0)
#define pr_err(...) do{}while(0)
#define ksmbd_counter_add(...) do{}while(0)
#define S_ISDIR(x) (x)
#define FILE_READ_DATA_LE 1
#define FILE_EXECUTE_LE 2
#define FMODE_READ 1
#define READ 1
#define ESHARE 1000
#define STATUS_END_OF_FILE 10
#define STATUS_INVALID_DEVICE_REQUEST 11
#define STATUS_FILE_LOCK_CONFLICT 12
#define STATUS_FILE_CLOSED 13
#define STATUS_ACCESS_DENIED 14
#define STATUS_SHARING_VIOLATION 15
#define STATUS_INVALID_PARAMETER 16
#define STATUS_INVALID_HANDLE 17
#define SMB2_READFLAG_REQUEST_COMPRESSED 2
#define SMB2_READFLAG_RESPONSE_RDMA_TRANSFORM 1
#define SMB3_COMPRESS_NONE 0
#define unlikely(x) (x)
#define le64_to_cpu(x) (x)
#define le32_to_cpu(x) (x)
#define cpu_to_le16(x) (x)
#define cpu_to_le32(x) (x)
#define min(a,b) ((a)<(b)?(a):(b))
#define min_t(t,a,b) min((t)(a),(t)(b))
#define ALIGN(n,k) (((n)+(k)-1)&~((__typeof__(n))(k)-1))
#define SZ_1M 1048576UL
#define PAGE_SIZE 4096UL
struct folio{};
struct mnt_idmap{};
struct cred{};
struct inode{int i_mode;};
struct dentry{};
struct file {
 struct cred *f_cred;
 struct {struct dentry *dentry;} f_path;
 struct inode i;
 int f_mode;
 loff_t f_pos;
};
struct ksmbd_file {
 struct file *filp;
 struct {char* name; size_t size; ssize_t pos;} stream;
 int daccess, is_posix_ctxt;
};
struct ksmbd_conn {int connection_type,compress_algorithm;};
struct list_head {struct list_head *next;};
struct aux_read {struct list_head entry;void *buf;struct folio *folio;};
struct ksmbd_work {
 struct ksmbd_conn *conn;
 struct list_head aux_read_list;
 struct {void *iov_base; size_t iov_len;} iov[8];
 int iov_cnt,iov_idx;
 void *response_buf;
 bool compress_response;
};
struct smb2_read_req {int64_t Offset; uint32_t Length,MinimumCount,Flags;};
struct smb2_read_rsp {
 struct {uint32_t Status;char pad[60];} hdr;
 uint16_t StructureSize;
 uint8_t DataOffset, Reserved;
 uint32_t DataLength,DataRemaining,Flags;
 char Buffer[];
};
_Static_assert(offsetof(struct smb2_read_rsp, Buffer)==80, "");
#define ksmbd_stream_fd(fp) ((fp)->stream.name!=NULL)
#define file_inode(f) (&(f)->i)
#define file_mnt_idmap(f) NULL
#define override_creds(x) (x)
#define revert_creds(x) (void)(x)
#define check_lock_range(...) 0
#define inc_rfc1001_len(buf,n) (*(__be32*)(buf)+=(n))
#define list_add(item,head) ((head)->next=(item))
#define folio_put(f) assert(0)
#define ksmbd_fd_put(...) do{}while(0)
#define release_async_work(...) assert(0)
#define smb2_set_err_rsp(...) do{}while(0)
#define smb2_set_splice_payload(...) do{}while(0)
#define smb2_read_splice_eligible(w,r) true
enum failure {OK,NOATTR,GETFAIL,VALNOMEM,REALLOCFAIL,AUXFAIL,IOVFAIL,PREPFAIL,RDMAFAIL,WRITEFAIL,STATFAIL};
static enum failure failure;
static size_t attr_len;
static char src[65536],sink[65536];
static unsigned int live;
static bool reuse;
static size_t aux_capacity,old_alloc,aligned_alloc_size,buf_alloc,rdma_len;
static char *value;
static bool was_reused,was_moved;
static void *alloc(size_t n) {
 void *p=malloc(n?:1);assert(p);live++;memset(p,0xab,n);return p;
}
static void release(void *p){if(p&&p!=(void*)1){assert(live);live--;free(p);}}
#define kvfree release
#define kfree release
#define kmalloc_obj(t,...) (failure==AUXFAIL ? NULL : alloc(sizeof(t)))
#define kvmalloc(n,...) (buf_alloc=(n), alloc(n))
#define krealloc(p,n,...) resize(p,n)
static void *resize(void *p,size_t n) {
 assert(n && p==value);
 aligned_alloc_size=n;
 if(failure==REALLOCFAIL) return NULL;
 if(reuse){
   assert(n<=ALIGN(old_alloc,8));was_reused=true;return p;
 }
 void *q=alloc(n);memcpy(q,p,min(old_alloc,n));release(p);
 was_moved=true;
 return q;
}
static void *kmalloc(size_t n,int gfp) {
 old_alloc=n;
 if(failure==VALNOMEM)return NULL;
 value=alloc(reuse?ALIGN(n,8):n);
 return value;
}
static ssize_t ksmbd_vfs_listxattr(struct dentry *dent,char **out) {
 const char key[]="user.DosStream.stream:$DATA";
 if(failure==NOATTR)return 0;
 *out=alloc(sizeof(key));memcpy(*out,key,sizeof(key));return sizeof(key);
}
#define ksmbd_vfs_xattr_len(i,d,n) (failure==STATFAIL ? -(ssize_t)EIO : (ssize_t)attr_len)
static ssize_t vfs_getxattr(const struct mnt_idmap *i,struct dentry *d,char *name,void *b,size_t n) {
 if(failure==GETFAIL)return -EIO;
 assert(n==attr_len);memcpy(b,src,n);return n;
}
static int kernel_read(struct file *f,void *p,size_t n,loff_t *off){
 assert(p);if((size_t)*off>=attr_len)return 0;
 size_t bytes=min(n,attr_len-(size_t)*off);
 memcpy(p,src+*off,bytes);*off+=bytes;return bytes;
}
static int ksmbd_vfs_write(struct ksmbd_work *w,struct ksmbd_file *fp,char *buf,size_t count,loff_t *pos,bool sync,ssize_t *written){
 if(failure==WRITEFAIL)return -EIO;
 size_t n=min(count,4031);
 assert((size_t)*pos+n<=sizeof(sink));memcpy(sink+*pos,buf,n);*written=n;*pos+=n;return 0;
}
static void *smb2_alloc_read_buf(size_t n,bool splice,struct folio **f){
 aux_capacity=n;
 return n?alloc(n):((void*)1);
}
#define ksmbd_reserve_iov(...) (failure==IOVFAIL)
#define smb2_prep_rdma_read(...) (failure==PREPFAIL?-EIO:0)
static ssize_t smb2_read_rdma(struct ksmbd_work *w,struct smb2_read_req *req,void *p,size_t n) {
 assert(n); if(failure==RDMAFAIL)return -EIO;
 assert(n<=sizeof(sink));memcpy(sink,p,n);rdma_len=n;return n;
}
