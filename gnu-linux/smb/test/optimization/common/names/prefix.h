// SPDX-License-Identifier: GPL-2.0-only
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <stddef.h>
#include <errno.h>
#include <limits.h>
#include <stdarg.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <iconv.h>
#include <assert.h>
#if __BYTE_ORDER__ != __ORDER_LITTLE_ENDIAN__
#error needs a little endian host
#endif
typedef uint8_t u8,__u8;
typedef uint16_t u16,__u16,__le16;
typedef uint32_t u32,__u32,__le32,__be32,unicode_t;
typedef unsigned long long u64,__u64,__le64;
#define __packed __attribute__((packed))
#define DECLARE_FLEX_ARRAY(T,n) struct { struct {} empty; T n[]; }
#define __cpu_to_le16(x) ((u16)(x))
#define __cpu_to_be16(x) htons(x)
#define cpu_to_le16(x) ((u16)(x))
#define cpu_to_le32(x) ((u32)(x))
#define cpu_to_le64(x) ((u64)(x))
#define le16_to_cpu(x) ((u16)(x))
#define le32_to_cpu(x) ((u32)(x))
#define le64_to_cpu(x) ((u64)(x))
#define put_unaligned(x,p) (*(p)=(x))
#define put_unaligned_le16(x,p) (*(p)=(x))
#define min(a,b) ((a)<(b)?(a):(b))
#define max(a,b) ((a)>(b)?(a):(b))
#define min_t(t,a,b) min((t)(a),(t)(b))
#define max_t(t,a,b) max((t)(a),(t)(b))
#define round_down(v,n) ((v)&~(__typeof__(v))((n)-1))
#define ALIGN(v,n) round_down((v)+((n)-1),(n))
#define IS_ALIGNED(v,n) (!((v)&((n)-1)))
#define fallthrough __attribute__((fallthrough))
#define KSMBD_DEFAULT_GFP 0
#define KSMBD_NO_FID INT_MAX
#define FILE_READ_ATTRIBUTES_LE 128u
#define XATTR_USER_PREFIX "user."
#define ksmbd_debug(...)
#define pr_err(...)
#define IS_ERR(p) ((uintptr_t)(p)>=(uintptr_t)-4095)
#define PTR_ERR(p) ((intptr_t)(p))
#define ERR_PTR(e) ((void *)(intptr_t)(e))
enum utf16_endian { UTF16_HOST_ENDIAN, UTF16_LITTLE_ENDIAN, UTF16_BIG_ENDIAN };
enum mapchar { UNI_PIPE=1,UNI_COLON,UNI_ASTERISK,UNI_QUESTION,UNI_LESSTHAN,UNI_GRTRTHAN };
