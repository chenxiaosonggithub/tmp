// SPDX-License-Identifier: GPL-2.0-only
#include "mock.h"
#include "old.h"
#include "new.h"
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
static char name[]="user.DosStream.stream:$DATA";
static struct file fid={ .f_mode=FMODE_READ };
static struct ksmbd_conn conn={ .connection_type=1,.compress_algorithm=2 };
static unsigned int tested,buffered;
static struct ksmbd_file initfile(bool stream) {
 return (struct ksmbd_file){.filp=&fid,.stream={stream?name:NULL,sizeof(name),-1},.daccess=FILE_READ_DATA_LE};
}
static void reset(void) {
 assert(!live);
 aux_capacity=old_alloc=aligned_alloc_size=buf_alloc=rdma_len=0;
 value=NULL; was_reused=was_moved=false;
}
struct result { int rc,status;uint32_t datalen,remaining; ssize_t newpos; bool compressed; };
static struct result run(bool isnew, bool stream, struct smb2_read_req req, bool rdma) {
 reset();
 struct ksmbd_file fp=initfile(stream);
 __be32 hdr=0;
 struct ksmbd_work w={.conn=&conn,.response_buf=&hdr};
 struct smb2_read_rsp rsp={};
 int rc=(isnew?new_read:old_read)(&w,&fp,&req,&rsp,rdma);
 if(isnew && stream)assert(aux_capacity==0);
 if(!rc) {
  assert(w.iov_cnt >= 2 && w.iov[1].iov_base==&rsp);
  assert(hdr==80+rsp.DataLength);
  if(rdma){
   assert(w.iov_cnt==2 && !w.aux_read_list.next && !live && rdma_len==rsp.DataRemaining);
   assert(!memcmp(sink,src+req.Offset,rdma_len));
  } else if(rsp.DataLength){
   assert(w.iov_cnt==3 && w.iov[2].iov_len==rsp.DataLength);
   assert(w.aux_read_list.next && live==2);
   struct aux_read *ar=(struct aux_read *)w.aux_read_list.next;
   assert(ar->buf==w.iov[2].iov_base && !ar->folio);
   size_t n=rsp.DataLength,align=ALIGN(n,8);
   assert(n==min(attr_len-req.Offset,(size_t)req.Length));
   assert(!memcmp(ar->buf,src+req.Offset,n));
   for(size_t k=n;k<align;k++) assert(!((uint8_t *)ar->buf)[k]);
   if(isnew && stream) {
    assert(aligned_alloc_size==align && (reuse?was_reused:was_moved));
    assert(!reuse || value==ar->buf);
   } else assert(aux_capacity==ALIGN((size_t)req.Length,8));
   ksmbd_free_read_buf(ar->buf,ar->folio);
   kfree(ar);
  } else assert(!w.aux_read_list.next && w.iov_cnt==2);
 } else assert(!w.aux_read_list.next);
 assert(!live);
 return (struct result){rc,rsp.hdr.Status,rsp.DataLength,rsp.DataRemaining,fp.stream.pos,w.compress_response};
}
static void compare(bool stream,size_t size,loff_t offset,uint32_t length,uint32_t mincount,bool rdma, enum failure how) {
 struct smb2_read_req req={offset,length,mincount,2};
 attr_len=size;failure=how;
 struct result a=run(false,stream,req,rdma);
 size_t aux_old=aux_capacity;
 struct result b=run(true,stream,req,rdma);
 assert(a.rc==b.rc && a.status==b.status && a.datalen==b.datalen && a.remaining==b.remaining && a.newpos==b.newpos && a.compressed==b.compressed);
 if(length==4*SZ_1M && size==11 && offset==0 && !mincount && how==OK && !rdma && stream && reuse)
  printf("payload allocation %zu -> %zu, xattr request %zu, aligned buffer %zu, payload %u, reused %d\n",aux_old,aux_capacity,old_alloc,aligned_alloc_size,b.datalen,was_reused);
 tested++;
}
static void verify_copy(bool stream,size_t count,size_t off,size_t dst, enum failure how) {
 attr_len=65435;failure=how;
 ssize_t prev=0;
 for(unsigned int i=0;i<2;i++){
  reset();
  struct ksmbd_file fp=initfile(stream),dp=initfile(true);
  struct ksmbd_work w={.conn=&conn};
  memset(sink,0xdd,sizeof(sink));
  ssize_t rc=(i?new_ksmbd_vfs_copy_file_range_buffered:old_ksmbd_vfs_copy_file_range_buffered)(&w,&fp,&dp,off,dst,count);
  assert(!live && !aligned_alloc_size && !was_moved && !was_reused);
  if(i)assert(rc==prev);
  prev=rc;
  if(how==OK && off+count<=attr_len){
   assert(rc==(ssize_t)count && !memcmp(sink+dst,src+off,count));
  } else assert(rc<0);
 }
 buffered++;
}
int main(void) {
 for(size_t i=0;i<sizeof(src);i++)src[i]=(char)(i*131u+i/31u);
 size_t sizes[]={0,1,2,7,8,9,11,15,16,17,31,32,33,53,255,256,257,4095,4096,4097,65535,65536};
 for(int iter=0;iter<2;iter++){
  reuse=iter;
  for(size_t i=0;i<ARRAY_SIZE(sizes);i++){
    size_t s=sizes[i];
    int64_t offsets[]={-1,0,1,2,3,7,8,9,15,16,(int64_t)s-1,(int64_t)s,(int64_t)s+1,INT64_MAX};
    for(size_t j=0;j<ARRAY_SIZE(offsets);j++)
     for(size_t k=0;k<ARRAY_SIZE(sizes);k++){
      compare(true,s,offsets[j],sizes[k],0,false,OK);
      compare(true,s,offsets[j],sizes[k],sizes[k],false,OK);
     }
    compare(true,s,0,4*SZ_1M,0,false,OK);
    compare(true,s,1,4*SZ_1M,0,false,OK);
    compare(true,s,0,4*SZ_1M+1,0,false,OK);
    compare(false,s,0,65536,0,false,OK);
    compare(false,s,9,40,0,false,OK);
    compare(false,s,0,0,0,false,OK);
    if(s>1) {
     compare(true,s,1,65536,0,true,OK);
     compare(true,s,1,65536,0,true,PREPFAIL);
     compare(true,s,1,65536,0,true,RDMAFAIL);
     compare(true,s,1,65536,0,true,IOVFAIL);
    }
    for(int f=NOATTR;f<=STATFAIL;f++){
      if(f==REALLOCFAIL)continue;
      compare(true,s,0,65536,0,false,f);
    }
    attr_len=s; failure=REALLOCFAIL;
    if(s)assert(run(true,true,(struct smb2_read_req){0,65536,0,0},false).rc==-ENOMEM);
  }
  for(unsigned j=0;j<2;j++){
    verify_copy(j,16384,51,1,OK);
    verify_copy(j,1024,10,53,OK);
    verify_copy(j,65535,0,0,OK);
    verify_copy(j,512,0,0,WRITEFAIL);
  }
  verify_copy(true,99,0,1,GETFAIL);
  verify_copy(true,99,0,1,VALNOMEM);
 }
 printf("%u paired read tests + %u paired buffered copies + 42 krealloc failures passed\n",tested,buffered);
 return 0;
}
