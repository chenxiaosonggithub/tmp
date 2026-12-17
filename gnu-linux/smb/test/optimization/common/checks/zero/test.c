// SPDX-License-Identifier: GPL-2.0-only
#define _GNU_SOURCE
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <unistd.h>
#include <string.h>
#include <limits.h>

#define min(a,b) ((a) < (b) ? (a) : (b))
#define min_t(T,a,b) min((T)(a),(T)(b))
#define WRITE 1
#define FILE_ATTRIBUTE_SPARSE_FILE_LE 1
#define GFP_KERNEL 0
#define FALLOC_FL_PUNCH_HOLE 2
#define FALLOC_FL_KEEP_SIZE 1
#define SZ_64K 65536U
struct cred { int dummy; };
struct connection { int posix_extensions; };
struct ksmbd_work { struct connection *tcon; };
struct ci { int m_fattr; };
struct file { const struct cred *f_cred; loff_t size; int i_mode; };
struct ksmbd_file { struct file *filp; struct ci *f_ci; };

static struct record {
  int rc, n_seeks, syncs, writes, punches, checks;
  loff_t written, positions[100];
  size_t requested[100];
} observed;
static struct alloc_record { size_t size; int calls, balance; } alloc;
static int elevated, fail_alloc, fail_write, fail_sync, fail_lock;
static size_t short_write;
static loff_t seeks[20];
static struct file *file_inode(struct file *f) { return f; }
static loff_t i_size_read(struct file *f) { return f->size; }
static const struct cred *override_creds(const struct cred *c) { assert(!elevated++); return c; }
static void revert_creds(const struct cred *old) { assert(elevated-- == 1); }
static void smb_break_all_levII_oplock(struct ksmbd_work *w, struct ksmbd_file *fp, int x) { }
static int check_lock_range(struct file *f, loff_t b, loff_t e, int flag) { observed.checks++; return fail_lock; }
static int vfs_fallocate(struct file *f, int flags, loff_t off, loff_t len) { assert(elevated); observed.punches++; return 0; }
static void *kvzalloc(size_t size, int gfp) {
  assert(!alloc.calls++ && size <= SZ_64K);
  alloc.size = size;
  if (fail_alloc) return NULL;
  alloc.balance++;
  return calloc(1, size);
}
static void kvfree(void *buf) { if(buf) alloc.balance--; free(buf); }
static int file_write_and_wait(struct file *f) { return ++observed.syncs == fail_sync ? -EIO : 0; }
static loff_t vfs_llseek(struct file *f, loff_t p, int how) {
  assert(elevated && observed.n_seeks < 20);
  assert(how == (observed.n_seeks % 2 ? SEEK_DATA : SEEK_HOLE));
  return seeks[observed.n_seeks++];
}
static ssize_t kernel_write(struct file *f, char *buf, size_t len, loff_t *pos) {
  assert(elevated && buf && len > 0 && len <= alloc.size);
  assert(observed.writes < 100 && *pos <= f->size - (loff_t)len);
  for (size_t i=0; i < len; i++) assert(buf[i] == 0);
  observed.positions[observed.writes] = *pos;
  observed.requested[observed.writes++] = len;
  if (fail_write == 1) return 0;
  if (fail_write == 2) return -ENOSPC;
  len = min(short_write, len);
  observed.written += len;
  *pos += len;
  return len;
}
#include "zero.h"
static int num;
static void run(int holes, loff_t size, loff_t offset, loff_t length, int sparse, int rc, size_t bytes, loff_t written)
{
  struct connection conn = {0};
  struct ksmbd_work work = { &conn };
  struct file file = { NULL, size, S_IFREG };
  struct ci ci = {sparse};
  struct ksmbd_file fp = { &file, &ci };
  struct record old = {0};

  for (int after = 0; after <= 1; ++after) {
    memset(&observed, 0, sizeof observed);
    memset(&alloc, 0, sizeof alloc);
    if (holes) observed.rc = after ? ksmbd_vfs_zero_holes(&fp) : old_ksmbd_vfs_zero_holes(&fp);
    else observed.rc = after ? ksmbd_vfs_zero_data(&work, &fp, offset, length) :
                               old_ksmbd_vfs_zero_data(&work, &fp, offset, length);
    assert(alloc.balance == 0 && !elevated);
    if (!after) {
      old = observed;
    } else {
      assert(observed.rc == rc && observed.written == written && alloc.size == bytes && alloc.calls == !!bytes);
      if (!fail_alloc) assert(memcmp(&observed, &old, sizeof old) == 0);
    }
  }
  num++;
}

#define hole_case(size,rc,cap,written,...) do { \
  loff_t vals[] = { __VA_ARGS__ }; \
  memset(seeks,0,sizeof seeks); \
  memcpy(seeks,vals,sizeof(vals)); \
  run(1,size,0,0,0,rc,cap,written); \
} while(0)

int main(void)
{
  short_write = SIZE_MAX;
  for (loff_t len = 1; len < 4 * SZ_64K; len *= 2) {
    for (int i = -1; i <= 1; ++i) {
      if (len+i <= 0) continue;
      run(0, 1LL<<34, 1LL<<33, len+i, 0, 0, min(len+i, SZ_64K), len+i);
      run(0, len+i, 0, 1LL<<33, 0, 0, min(len+i, SZ_64K), len+i);
      hole_case((1LL<<33)+len+i,0,min(len+i,SZ_64K),len+i,1LL<<33,-ENXIO);
    }
  }
  run(0, 128, 128, 4096, 0, 0, 0, 0);
  run(0, 128, 129, 4096, 0, 0, 0, 0);
  run(0, 8192, 128, 4096, 1, 0, 0, 0);
  fail_lock=1; run(0, 4096, 0, 4096, 0, -EAGAIN, 0, 0); fail_lock=0;
  hole_case(0,0,0,0,0);
  hole_case(1000000,0,0,0,-ENXIO);
  hole_case(1000000,0,0,0,1000000);
  hole_case(1000000,-EINVAL,0,0,-EINVAL);
  hole_case(1000000,-EINVAL,0,0,128,-EINVAL);
  hole_case(1000000,-EIO,0,0,128,128);
  hole_case(1000000,0,1000,1000,999000,1000001);
  hole_case(1000000,0,SZ_64K,200001,3,4,100000,300000,-ENXIO);
  hole_case(1000000,-EIO,SZ_64K,1,3,4,-EIO);
  short_write=4093;
  hole_case(120000,0,SZ_64K,80001,12,13,40000,-ENXIO);
  hole_case(120000,0,20000,15001,100000,100001,105000,-ENXIO);
  run(0, 120000, 1200, 70000, 0, 0, SZ_64K, 70000);
  run(0, 120000, 115000, 70000, 0, 0, 5000, 5000);
  fail_sync=1; hole_case(1000000,-EIO,0,0,1000000);
  fail_sync=2; hole_case(1000000,-EIO,0,0,1000000); fail_sync=0;
  fail_write=1;
  run(0, 8192, 6000, 8192, 0, -EIO, 2192, 0);
  hole_case(8192,-EIO,2192,0,6000,-ENXIO);
  fail_write=2;
  run(0, 8192, 6000, 8192, 0, -ENOSPC, 2192, 0);
  hole_case(8192,-ENOSPC,2192,0,6000,-ENXIO);
  fail_write=0; fail_alloc=1;
  run(0, 8192, 6000, 8192, 0, -ENOMEM, 2192, 0);
  hole_case(8192,-ENOMEM,2192,0,6000,-ENXIO);
  hole_case(8192,0,0,0,8192);
  printf("PASS: %d zero range / sparse hole cases\n",num);
}
