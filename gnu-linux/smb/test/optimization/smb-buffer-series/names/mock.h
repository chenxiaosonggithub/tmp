// SPDX-License-Identifier: GPL-2.0-only
struct nls_table { const char *charset; int (*char2uni)(const char *,int,wchar_t*); };
struct ksmbd_share_config { const char *path; unsigned path_sz; };
struct path { const char *name; char *dentry; };
struct file { struct path f_path; int f_pos; };
struct inode_info { u32 m_fattr; };
struct stream_info { const char *name; size_t size, pos; };
struct ksmbd_file { struct file *filp; struct inode_info *f_ci; struct stream_info stream; u32 daccess, coption; bool allocation_size_set, is_posix_ctxt; u64 create_time, change_time, allocation_size; };
struct kstat { int mode, nlink; u64 atime,mtime,size,blocks,ino; };
struct smb_version_values { unsigned max_trans_size, max_read_size, create_rsp_size; };
struct ksmbd_conn { const struct nls_table *local_nls; u16 dialect; struct smb_version_values *vals; };
struct tree { struct ksmbd_share_config *share_conf; bool posix_extensions; };
struct kvec { void *iov_base; size_t iov_len; };
struct folio {};
struct aux_read { struct aux_read *entry; void *buf; struct folio *folio; };
struct ksmbd_work {
 struct tree *tcon;
 struct ksmbd_conn *conn;
 void *request_buf, *response_buf;
 unsigned response_sz, next_smb2_rcv_hdr_off, next_smb2_rsp_hdr_off, curr_smb2_rsp_hdr_off;
 struct kvec iov[16]; unsigned iov_idx, iov_cnt;
 struct aux_read *aux_read_list;
 bool compound_fid_present,compound_fid_missing,send_no_response;
 u64 compound_fid,compound_pfid,compound_sid;
 u32 compound_status;
};
enum fault { OK, TMP, PATH, ADS, PIN, AUX, STAT, DIALECT, ACCESS };
static enum fault fault;
static int allocated, refs, credentials, temp_allocs, new_iov, pin_fail;
static struct ksmbd_file *file_pointer;
static void *xalloc(size_t bytes) { void *p = malloc(bytes); assert(p); ++allocated; return p; }
static void *alloc_tmp(size_t bytes) { ++temp_allocs; return fault==TMP ? NULL : xalloc(bytes); }
static void release(void *p) { if(p){ assert(allocated>0); --allocated; free(p); } }
static void clean(void *loc) { void *p; memcpy(&p,loc,sizeof p); release(p); }
static char *kstrndup(const char *s, size_t len, int f) { char *p=xalloc(len+1); memcpy(p,s,len); p[len]=0; return p; }
static char *kasprintf(int f,const char *fmt,...) { if(fault==ADS) return NULL; va_list a; va_start(a,fmt); char *p=NULL; assert(vasprintf(&p,fmt,a)>=0); va_end(a); ++allocated; return p; }
#define __free(f) __attribute__((cleanup(clean)))
#define no_free_ptr(ptr) ({ __typeof__(ptr) x=(ptr); (ptr)=NULL; x; })
#define kmalloc_objs(t,n,flags) alloc_tmp(sizeof(t)*(n))
#define kmalloc_obj(t,flags) (fault==AUX ? NULL : xalloc(sizeof(t)))
#define kmalloc(n,flags) xalloc(n)
#define kvzalloc(n,flags) calloc(1,n)
#define kvfree(p) release(p)
#define kfree(p) release(p)
#define list_add(entry,head) do { assert(!*(head)); *(head)=(struct aux_read*)(entry); ++new_iov; } while (0)
static void strreplace(char *s, int from, int to){ for(;*s;s++) if(*s==from) *s=to; }
static char *d_path(const struct path *path,char *out,int n) { if(fault==PATH || strlen(path->name)>=n) return ERR_PTR(-EACCES); return strcpy(out,path->name); }
static ssize_t ksmbd_vfs_listxattr(const char *s, char **out) { if(!s) return 0; *out=kstrndup(s,strlen(s),0); return strlen(s)+1; }
static int vfs_getattr(const struct path *p,struct kstat *st, int mask,int flags){ *st=(struct kstat){.nlink=1,.blocks=12,.mode=S_IFREG,.size=100}; return fault==STAT?-EIO:0; }
#define AT_STATX_SYNC_AS_STAT 0
#define file_write_and_wait(f) 0
#define ksmbd_inode_file_pending_delete(f) false
#define ksmbd_fd_stream_pending_delete(f) false
#define ksmbd_UnixTimeToNT(t) (t)
#define ksmbd_stream_fd(f) ((f)->stream.name!=NULL)
#define ksmbd_stream_eof(f) 29
#define ksmbd_lookup_fd_slow(w,id,pid) ((void)(pid),++refs,file_pointer)
#define ksmbd_fd_put(w,f) (--refs)
#define test_share_config_flag(...) 0
#define ksmbd_override_fsids(w) (++credentials,0)
#define ksmbd_revert_fsids(w) (--credentials)
#define has_file_id(id) ((id)<KSMBD_NO_FID)
static bool smb2_get_file_ids(struct smb2_hdr *h,unsigned n,u64 *id,u64 *pid) { struct smb2_query_info_req *q=(void*)h; assert(h->Command==SMB2_QUERY_INFO && n>=sizeof(*q)); *id=q->VolatileFileId; *pid=q->PersistentFileId; return true; }
static int ksmbd_reserve_iov(struct ksmbd_work *w,int n) { assert(w->iov_cnt+n<16); return fault==PIN && !pin_fail++ ? -ENOMEM:0; }
static unsigned get_rfc1002_len(const void *p) { return ntohl(*(const u32*)p); }
static void inc_rfc1001_len(void *p,unsigned plus) { *(u32*)p=htonl(get_rfc1002_len(p)+plus); }
#define smb_get_msg(buf) ((void *)((char *)(buf)+4))
#define ksmbd_req_buf_next(w) (smb_get_msg((w)->request_buf)+(w)->next_smb2_rcv_hdr_off)
#define ksmbd_resp_buf_next(w) (smb_get_msg((w)->response_buf)+(w)->next_smb2_rsp_hdr_off)
#define WORK_BUFFERS(w,r,s) do { (r)=ksmbd_req_buf_next(w); (s)=ksmbd_resp_buf_next(w); } while(0)
static int never(void) { abort(); }
#define smb2_ioctl_rsp_bound(...) never()
#define smb2_get_info_file_pipe(...) never()
#define get_file_access_info(...) never()
#define get_file_basic_info(...) never()
#define get_file_standard_info(...) never()
#define get_file_alignment_info(...) never()
#define get_file_alternate_info(...) never()
#define get_file_stream_info(...) never()
#define get_file_internal_info(...) never()
#define get_file_network_open_info(...) never()
#define get_file_ea_info(...) never()
#define smb2_get_ea(...) never()
#define get_file_position_info(...) never()
#define get_file_mode_info(...) never()
#define get_file_compression_info(...) never()
#define get_file_attribute_tag_info(...) never()
#define find_file_posix_info(...) never()
#define smb2_get_info_filesystem(...) never()
#define smb2_get_info_sec(...) never()
#define DACL_SECINFO 4
#define U16_MAX 65535
struct smb_ntsd { char dummy[20]; };
struct smb_sid { char dummy[68]; };
struct smb2_logoff_req {};
struct smb2_tree_connect_req {};
struct smb2_tree_disconnect_req {};
struct smb2_flush_req {};
struct smb2_lock_req {};
struct smb2_echo_req {};
struct smb2_oplock_break {};
