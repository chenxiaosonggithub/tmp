# SPDX-License-Identifier: GPL-2.0-only
from pathlib import Path
def func(s, sig):
 i=s.index(sig); j=s.index('\n}', i)+2
 return s[i:j]+'\n'
for side in ('old','new'):
 vfs=Path(side+'-vfs.c').read_text()
 pdu=Path(side+'-smb2pdu.c').read_text()
 work=Path(side+'-ksmbd_work.c').read_text()
 fr=func(pdu,'int smb2_read(struct ksmbd_work *work)')
 fr=fr[fr.index('offset = le64_to_cpu(req->Offset);'):]
 out=''
 if side=='old':
  for sig in ['void ksmbd_free_read_buf(','static inline void __ksmbd_iov_pin(','int ksmbd_iov_pin_rsp_read(']:
   assert func(work,sig)==func(Path('new-ksmbd_work.c').read_text(),sig)
   out+=func(work,sig)
  for sig in ['ssize_t ksmbd_vfs_getxattr(', 'ssize_t ksmbd_vfs_getcasexattr(']:
   assert func(vfs,sig)==func(Path('new-vfs.c').read_text(),sig)
   out+=func(vfs,sig)
 for sig in ['static int ksmbd_vfs_stream_read(', 'int ksmbd_vfs_read(', 'static ssize_t ksmbd_vfs_copy_file_range_buffered(']:
  out+=func(vfs,sig)
 out+='''
static int SIDE_read(struct ksmbd_work *work, struct ksmbd_file *fp,
                     struct smb2_read_req *req, struct smb2_read_rsp *rsp, bool is_rdma_channel)
{
 struct ksmbd_conn *conn=work->conn;
 struct folio *folio=NULL;
 size_t length,mincount;
 loff_t offset;
 ssize_t nbytes=0,remain_bytes=0;
 bool async_interim=false,splice=false;
 int err=0,rdma_transform_len=0;
 unsigned int max_read_size=4*SZ_1M;
 void *aux_payload_buf=NULL;
 '''.replace('SIDE',side)+fr
 for n in ['ksmbd_vfs_read','ksmbd_vfs_stream_read','ksmbd_vfs_copy_file_range_buffered']:
  out=out.replace(n,side+'_'+n)
 Path(side+'.h').write_text(out)
