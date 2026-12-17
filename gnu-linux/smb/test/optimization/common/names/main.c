// SPDX-License-Identifier: GPL-2.0-only
enum { ALL=FILE_ALL_INFORMATION, NORM=FILE_NORMALIZED_NAME_INFORMATION, MAXTRANS=4*1024*1024 };
static int nonzero_padding, requests_total, commands, external, copied, inline_short, num_errors, truncated, num_ads;
static unsigned commands_by_class[256];
static iconv_t conv;
static size_t independent_reference(const char *path, char *ads, int kind, char *out, size_t capacity, size_t *original_len)
{
 char name[PATH_MAX+300];
 size_t n = snprintf(name,sizeof name,"%s%s%s%s",kind==ALL?"\\":"", path, ads && kind==NORM?":":"",ads && kind==NORM?ads:"");
 assert(n<sizeof name);
 for(size_t i=0; i<n; i++) if(name[i]=='/') name[i]='\\';
 *original_len=n;
 char *p=name;
 size_t free_bytes=capacity;
 assert(iconv(conv,&p,&n,&out,&free_bytes)==0 && n==0);
 return capacity-free_bytes;
}
static void run(int first, unsigned requested, const char *path, char *ads, int ncmd, int mixed, enum fault f)
{
 char local_path[PATH_MAX], attr[256]={0}, wanted[256]={0};
 struct nls_table nls={.charset="utf8"};
 struct smb_version_values vals={.max_trans_size=MAXTRANS,.max_read_size=MAXTRANS};
 struct ksmbd_conn conn={ &nls, f==DIALECT ? 0x302 : SMB311_PROT_ID,&vals };
 struct ksmbd_share_config share={.path="/s", .path_sz=2};
 struct tree tree={&share};
 struct ksmbd_work work={.tcon=&tree,.conn=&conn};
 struct inode_info ci={0};
 struct file file={.f_path.name=local_path,.f_pos=54321};
 struct ksmbd_file fp={.filp=&file,.f_ci=&ci,.daccess=f==ACCESS ? 0 : FILE_READ_ATTRIBUTES_LE};
 assert(snprintf(local_path,sizeof local_path,"/s%s%s", *path?"/":"",path)<(int)sizeof local_path);
 if(ads){
  assert(snprintf(attr,sizeof attr,"%s%s:$DATA",XATTR_NAME_STREAM,ads)<(int)sizeof attr);
  strcpy(wanted,attr);
  if(wanted[XATTR_NAME_STREAM_LEN]=='S') wanted[XATTR_NAME_STREAM_LEN]='s';
  file.f_path.dentry=attr;
  fp.stream=(struct stream_info){wanted,strlen(wanted)+1,98765};
 }
 file_pointer=&fp;
 fault=f; temp_allocs=new_iov=pin_fail=0;
 assert(!refs && !allocated && !credentials);
 enum { REQ=sizeof(struct smb2_query_info_req) };
 _Static_assert(REQ==104 && sizeof(struct smb2_query_info_rsp)==72 && offsetof(struct smb2_file_all_info,FileName)==100 && sizeof(struct smb2_file_name_info)==4,"unexpected layout");
 size_t needed=4;
 work.request_buf=calloc(1,4+ncmd*REQ); assert(work.request_buf);
 *(u32 *)work.request_buf=htonl(ncmd*REQ);
 for(int i=0;i<ncmd;i++) {
   struct smb2_query_info_req *req=smb_get_msg(work.request_buf)+i*REQ;
   req->FileInfoClass=(mixed && (i%2)) ? (first==ALL?NORM:ALL):first;
   req->OutputBufferLength=requested; req->InfoType=SMB2_O_INFO_FILE;
   req->hdr.ProtocolId=SMB2_PROTO_NUMBER; req->hdr.StructureSize=SMB2_HEADER_STRUCTURE_SIZE;
   req->hdr.Command=SMB2_QUERY_INFO; req->hdr.NextCommand=i==ncmd-1 ? 0:REQ;
   req->hdr.MessageId=i; req->StructureSize=41;
   req->VolatileFileId=101; req->PersistentFileId=202;
   size_t max_out=req->FileInfoClass==ALL?100+2*PATH_MAX:MAXTRANS;
   size_t bytes=72+min(max_out,requested);
   needed+=ALIGN(max(444u,bytes),8);
 }
 assert(!smb2_allocate_rsp_buf(&work));
 if(ncmd==1) assert(work.response_sz==448);
 else if(requested<MAXTRANS) assert(work.response_sz==min(needed,MAXTRANS+448u));
 assert(!init_smb2_rsp_hdr(&work));
 size_t wire_len=0;
 for (int i=0; i<ncmd; ++i) {
   const struct smb2_query_info_req *req=ksmbd_req_buf_next(&work);
   struct smb2_query_info_rsp *rsp=ksmbd_resp_buf_next(&work);
   assert(req->hdr.MessageId==(u64)i && rsp->hdr.MessageId==(u64)i);
   const int k=req->FileInfoClass;
   unsigned fixed=k==ALL?100:4, minimum=k==ALL?104:8, allowed=k==ALL ? requested : requested&~1u;
   char ref[2*PATH_MAX+600]={0};
   size_t source_len;
   size_t namesz=independent_reference(path,ads,k,ref,sizeof ref,&source_len);
   size_t full=fixed+namesz, result=min(full,allowed);
   int hdr=72+fixed;
   int avail=work.response_sz-4-wire_len-hdr;
   int old_tmp=temp_allocs;
   assert(avail>=0);
   bool spills=namesz>(size_t)avail;
   unsigned before=work.iov_idx;
   unsigned status=allowed<minimum ? STATUS_INFO_LENGTH_MISMATCH : result<full ? STATUS_BUFFER_OVERFLOW : STATUS_SUCCESS;
   int expected_rc=allowed<minimum ? -EINVAL : 0;
   if(f==TMP || f==PIN || f==ADS || f==AUX) { status=STATUS_INSUFFICIENT_RESOURCES; expected_rc=-ENOMEM; }
   if(f==PATH || f==ACCESS) { status=STATUS_ACCESS_DENIED; expected_rc=-EACCES; }
   if(f==DIALECT) { status=STATUS_NOT_SUPPORTED; expected_rc=-EOPNOTSUPP; }
   if(f==STAT) { status=STATUS_UNEXPECTED_IO_ERROR; expected_rc=-EIO; }
   unsigned rc=smb2_query_info(&work);
   assert((int)rc==expected_rc && rsp->hdr.Status==status);
   assert(!refs && !credentials && !work.send_no_response);
   assert(work.iov[before+1].iov_base==rsp);
   if(!f) assert((temp_allocs-old_tmp)==((source_len+1)*2>(size_t)avail));
   unsigned response_len=rc ? 73 : result+72;
   if(rc) {
     assert(work.iov_idx==before+1 && work.iov[work.iov_idx].iov_len==73 && !work.aux_read_list);
     num_errors++;
   } else {
     assert(rsp->OutputBufferLength==result && rsp->OutputBufferOffset==72 && rsp->StructureSize==9);
     if(k==ALL){
       struct smb2_file_all_info *all=(void*)rsp->Buffer;
       assert(all->FileNameLength==namesz && all->CurrentByteOffset==(ads?98765:54321) && all->EndOfFile==(ads?29:100));
     } else assert(((struct smb2_file_name_info*)rsp->Buffer)->FileNameLength==namesz);
     const size_t sent=result-fixed;
     if(ncmd==1 && spills) {
       assert(work.iov_idx==before+2 && work.iov[before+1].iov_len==(size_t)hdr);
       assert(work.iov[before+2].iov_len==sent && work.aux_read_list && work.aux_read_list->buf==work.iov[before+2].iov_base);
       assert(!memcmp(work.iov[before+2].iov_base,ref,sent));
       external++;
     } else {
       assert(work.iov_idx==before+1 && work.iov[work.iov_idx].iov_len==response_len && !work.aux_read_list);
       assert(!memcmp(rsp->Buffer+fixed,ref,sent));
       if(spills) copied++;
       else inline_short++;
     }
     if(result<full) truncated++;
   }
   assert(allocated==(work.aux_read_list ? 2:0));
   assert(get_rfc1002_len(work.response_buf)==wire_len+response_len);
   bool next=is_chained_smb2_message(&work);
   assert(next==(i+1<ncmd));
   unsigned aligned=ncmd==1 ? response_len : ALIGN(response_len,8);
   assert(rsp->hdr.NextCommand==(next?aligned:0));
   if(ncmd>1) {
      assert(work.iov[work.iov_idx].iov_len==aligned);
      assert(wire_len+aligned+4<=work.response_sz);
      if(!rc) for(size_t j=response_len;j<aligned;j++) if(((u8*)rsp)[j]) {
         ++nonzero_padding;
         break;
      }
   }
   wire_len+=aligned;
   assert(get_rfc1002_len(work.response_buf)==wire_len);
   assert(work.iov_cnt==work.iov_idx+1);
   size_t total=0; for(unsigned j=0;j<work.iov_cnt;j++) total+=work.iov[j].iov_len;
   assert(total==wire_len+4);
   commands++; commands_by_class[k]++; num_ads+=!!ads;
 }
 assert(new_iov==!!work.aux_read_list);
 if(work.aux_read_list) { release(work.aux_read_list->buf); release(work.aux_read_list); }
 free(work.response_buf); free(work.request_buf); assert(!allocated);
 ++requests_total;
}
int main(void) {
 conv=iconv_open("UTF-16LE","UTF-8"); assert(conv!=(iconv_t)-1);
 const unsigned requests[]={0,1,3,4,6,7,8,9,10,11,95,99,100,101,102,103,104,105,106,107,108,109,110,111,112,113,127,128,129,255,256,257,369,370,371,372,373,374,375,376,377,443,444,445,446,447,448,449,490,511,512,513,1023,1024,2047,2048,4095,4096,8190,8191,8192,8193,8290,8291,8292,8704,65536};
 const size_t lens[]={0,1,2,3,7,8,133,134,135,136,137,138,182,183,184,185,186,187,188,189,251,507,1017,4092};
 char path[PATH_MAX], long_ads[221];
 memset(long_ads,'S',220); long_ads[220]=0;
 for(unsigned k=0;k<2;k++) {
  int kind=k ? NORM : ALL;
  for(unsigned i=0;i<sizeof lens/sizeof *lens;i++) {
   memset(path,'x',lens[i]); path[lens[i]]=0;
   for(unsigned j=240;j<lens[i];j+=241) path[j]='/';
   for(unsigned j=0;j<sizeof requests/sizeof *requests;j++) {
    run(kind,requests[j],path,NULL,1,0,OK);
    run(kind,requests[j],path,NULL,2,0,OK);
    run(kind,requests[j],path,"Stream",3,1,OK);
    if(i%3==0 || lens[i]==4092) run(kind,requests[j],path,long_ads,5,1,OK);
   }
  }
  for(unsigned i=0;i<80;i++) memcpy(path+i*3,"汉",3);
  strcpy(path+240,"/目录/😀");
  for(unsigned j=0;j<sizeof requests/sizeof *requests;j++) {
   run(kind,requests[j],path,NULL,1,0,OK);
   run(kind,requests[j],path,"Stream混合😺",1,0,OK);
   run(kind,requests[j],path,"Stream混合😺",2,0,OK);
   run(kind,requests[j],path,long_ads,4,1,OK);
  }
  memset(path,'t',4092); path[4092]=0;
  for(int j=240;j<4092;j+=241) path[j]='/';
  run(kind,128,path,NULL,1,0,TMP);
  run(kind,128,path,NULL,2,0,TMP);
  run(kind,512,path,NULL,1,0,PIN);
  run(kind,512,path,NULL,1,0,AUX);
  run(kind,512,path,NULL,1,0,PATH);
  run(kind,128,path,"Stream",1,0,kind==ALL ? STAT:ADS);
  run(kind,128,path,NULL,1,0,kind==ALL ? ACCESS:DIALECT);
  run(kind,MAXTRANS,path,long_ads,1,0,OK);
  run(kind,MAXTRANS,path,long_ads,2,0,OK);
 }
 iconv_close(conv);
 printf("PASS: %d requests, %d commands (normalized %d, all %d), %d ADS. Inline %d, standalone extra iov %d, compound copy %d, truncated %d, expected errors %d.\n",requests_total,commands,commands_by_class[NORM],commands_by_class[ALL],num_ads,inline_short,external,copied,truncated,num_errors);
 printf("Compound name replies with nonzero alignment padding: %d\n", nonzero_padding);
 if(getenv("CHECK_ZERO_PAD")) assert(!nonzero_padding);
}
