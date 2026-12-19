// SPDX-License-Identifier: GPL-2.0-only
#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
#include <stdio.h>
#include <assert.h>
#include <string.h>
#include <errno.h>
#include <sys/types.h>
#define SZ_2K 2048UL
#define SZ_4M 4194304UL
#define DIV_ROUND_UP(n,d) (((n)+(d)-1)/(d))
#define min(a,b) ((a)<(b)?(a):(b))
#define umin(a,b) min((size_t)(a),(size_t)(b))
#define unlikely(x) (x)
typedef unsigned char u8;
static size_t PAGE_SIZE;
struct iov_iter { size_t count, pos; };
static size_t iov_iter_count(const struct iov_iter *p) { return p->count; }
static void iov_iter_advance(struct iov_iter *p, size_t n) {
 assert(n<=p->count);
 p->count-=n;
 p->pos+=n;
}
static size_t written, cap, fault_pos=SIZE_MAX;
static size_t calls;
static u8 *dest;
static u8 original[16*1024*1024];
static size_t copy_from_iter(u8 *dst, size_t n, struct iov_iter *p) {
 assert(dst==dest+written);
 assert(n<=p->count && n<=cap-written);
 if (n) {
  assert(p->pos == written*2);
  assert(n==SZ_2K);
  if(p->pos == fault_pos) n--;
  memcpy(dst, original+p->pos, n);
  written+=n;
  iov_iter_advance(p,n);
 }
 return n;
}
#include "old.h"
#include "new.h"
static u8 *before, *after;
static void test(size_t len) {
 struct iov_iter it={.count=len};
 size_t old=old_capacity(&it), new=new_capacity(&it);
 int o=0, n=0;
 assert(new<=old && new<=SZ_4M);
 if(old){
  assert(new);
  cap=old; written=0; dest=before;
  o=old_collect_sample(&it, old, before);
  assert(it.pos==0 && it.count==len);
  cap=new; written=0; dest=after;
  n=new_collect_sample(&it, new, after);
  assert(it.pos==0 && it.count==len);
 }
 assert(o==n);
 if(o>=0){
  assert((size_t)o<=new);
  if (PAGE_SIZE==4096) assert((size_t)o==new);
  assert(memcmp(before,after,o)==0);
 } else assert(o==-EFAULT);
 calls++;
}
static size_t randomval(void){
 static uint32_t x=121;
 x^=x<<13; x^=x>>17; x^=x<<5;
 return x;
}
int main(void) {
 for(size_t k=0;k<sizeof(original);k++) original[k]=randomval();
 before=malloc(SZ_4M+SZ_2K); after=malloc(SZ_4M);
 assert(before && after);
 for(PAGE_SIZE=4096;PAGE_SIZE<=65536;PAGE_SIZE*=2){
  for(size_t n=0;n<=12288;n++) test(n);
  size_t b[]={ PAGE_SIZE-1, PAGE_SIZE, PAGE_SIZE+1, PAGE_SIZE*2, PAGE_SIZE*3, SZ_4M, 2*SZ_4M, 3*SZ_4M, sizeof(original)-SZ_2K*3-1 };
  for(size_t i=0;i<sizeof(b)/sizeof(b[0]);i++)
   for(int m=-3;m<=3;m++)
    for(int k=-1;k<=1;k++){
     ssize_t n=(ssize_t)b[i]+m*2048+k;
     if(n>=0) test(n);
    }
  for(int j=0;j<200;j++) test(randomval()%sizeof(original));
  test(sizeof(original));
  for(size_t off=0;off<65536;off+=4096) {
   fault_pos=off;
   test(PAGE_SIZE+65536);
  }
  fault_pos=SIZE_MAX;
  for(size_t len=0;len<=sizeof(original);len++){
   struct iov_iter it={.count=len};
   size_t new=new_capacity(&it);
   size_t theoretical=(len/4096+(len%4096>=2048))*SZ_2K;
   assert(new==min(theoretical,SZ_4M) && new<=old_capacity(&it));
  }
  printf("Page %zu KiB OK\n", PAGE_SIZE/1024);
 }
 printf("%zu sample and length comparisons passed\n",calls);
 for(size_t len=4096;len<=16*1024*1024;len*=4){
  struct iov_iter it={.count=len};
  printf("%lu bytes: %lu -> %lu\n", len,old_capacity(&it),new_capacity(&it));
 }
 free(before); free(after);
 return 0;
}
