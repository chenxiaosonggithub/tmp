// SPDX-License-Identifier: GPL-2.0-only
/* Test CIFS_QUERY_INFO on Linux with short ASCII paths on a ksmbd share. */
#include <endian.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/xattr.h>
#include <unistd.h>

struct smb_query_info {
	uint32_t info_type, file_info_class, additional_information;
	uint32_t flags, input_buffer_length, output_buffer_length;
};

#define CIFS_QUERY_INFO _IOWR(0xcf, 7, struct smb_query_info)
#define PASSTHRU_FSCTL 1
#define FSCTL_SRV_ENUM_SNAPS 0x00144064
#define FSCTL_LMR_REQUEST_RESILIENCY 0x001401d4

static uint32_t get32(const unsigned char *p)
{
	uint32_t x;

	memcpy(&x, p, sizeof(x));
	return le32toh(x);
}

static int valid_reply(int test, const unsigned char *p, size_t len,
		       const char *file)
{
	static const unsigned char snaps[16] = { [8] = 2 };
	const char *base = strrchr(file, '/');
	size_t off, n;

	switch (test) {
	case 1:
		return len == 20 && get32(p + 4) && get32(p + 8) == 8 &&
		       !memcmp(p + 12, "N\0T\0F\0S\0", 8);
	case 2:
	case 3:
		off = test == 2 ? 4 : 100;
		base = base ? base + 1 : file;
		n = strlen(base);
		if (len < off + 2 * n || get32(p + off - 4) != len - off ||
		    (len & 1) || (p[off] == '\\') != (test == 3))
			return 0;
		for (size_t i = 0; i < n; i++) {
			size_t at = len - 2 * (n - i);

			if (p[at] != (unsigned char)base[i] || p[at + 1])
				return 0;
		}
		return 1;
	case 4:
		if (len < 28 || p[0] != 1 || get32(p + 12))
			return 0;
		for (int i = 4; i <= 16; i += 4) {
			if (i == 12)
				continue;
			off = get32(p + i);
			if (off < 20 || off > len - 8)
				return 0;
		}
		return 1;
	case 7:
		return len == sizeof(snaps) && !memcmp(p, snaps, len);
	case 14:
		if (len != 3072)
			return 0;
		for (size_t i = 0; i < len; i++)
			if (p[i] != 'E')
				return 0;
		return 1;
	default:
		return 0;
	}
}

static long positive(const char *s)
{
	char *end;
	long n;

	errno = 0;
	n = strtol(s, &end, 10);
	return !errno && !*end && n > 0 && n <= INT_MAX ? n : 0;
}

int main(int argc, char **argv)
{
	struct {
		struct smb_query_info q;
		unsigned char data[16384];
	} req = { 0 };
	unsigned char reference[sizeof(req.data)];
	size_t ref_len = 0;
	long count;
	int expected = 0, fd, test;
	uint32_t limit;

	if (argc != 4 || !(count = positive(argv[3])))
		goto usage;
	test = positive(argv[1]);
	switch (test) {
	case 1: /* FS_ATTRIBUTE_INFORMATION */
		req.q.info_type = 2;
		req.q.file_info_class = 5;
		limit = 64;
		break;
	case 2: /* FILE_NORMALIZED_NAME_INFORMATION */
		req.q.info_type = 1;
		req.q.file_info_class = 48;
		limit = 128;
		break;
	case 3: /* FILE_ALL_INFORMATION */
		req.q.info_type = 1;
		req.q.file_info_class = 18;
		limit = 256;
		break;
	case 4: /* OWNER | GROUP | DACL */
		req.q.info_type = 3;
		req.q.additional_information = 7;
		limit = 16384;
		break;
	case 7:
		req.q.flags = PASSTHRU_FSCTL;
		req.q.info_type = FSCTL_SRV_ENUM_SNAPS;
		limit = 16384;
		break;
	case 8: {
		uint32_t timeout = htole32(30000);

		req.q.flags = PASSTHRU_FSCTL;
		req.q.info_type = FSCTL_LMR_REQUEST_RESILIENCY;
		req.q.output_buffer_length = 8;
		memcpy(req.data, &timeout, sizeof(timeout));
		limit = 16384;
		expected = EOPNOTSUPP;
		break;
	}
	case 14:
		limit = 3072;
		break;
	case 15: /* FILE_ID_INFORMATION */
		req.q.info_type = 1;
		req.q.file_info_class = 59;
		limit = 64;
		expected = EIO;
		break;
	default:
		goto usage;
	}
	fd = open(argv[2], O_RDONLY);
	if (fd == -1) {
		perror(argv[2]);
		return 1;
	}
	for (long i = 0; i < count; i++) {
		ssize_t rc;
		size_t len;

		/* CIFS_QUERY_INFO writes the result size back to this field. */
		req.q.input_buffer_length = limit;
		if (test == 14)
			rc = fgetxattr(fd, "user.bench", req.data, limit);
		else
			rc = ioctl(fd, CIFS_QUERY_INFO, &req);
		if (rc < 0 || expected) {
			int err = rc < 0 ? errno : 0;

			if (err == expected)
				continue;
			fprintf(stderr, "case %d #%ld rc=%zd errno=%d (%s), expected errno=%d\n",
				test, i + 1, rc, err, strerror(err), expected);
			return 1;
		}
		len = test == 14 ? (size_t)rc : req.q.input_buffer_length;
		if (!i && len <= limit && valid_reply(test, req.data, len, argv[2])) {
			memcpy(reference, req.data, len);
			ref_len = len;
		} else if (!i || len != ref_len || memcmp(reference, req.data, len)) {
			fprintf(stderr, "case %d #%ld len=%zu reference=%zu data=",
				test, i + 1, len, ref_len);
			for (size_t k = 0; k < len && k < sizeof(req.data); k++)
				fprintf(stderr, "%02x", req.data[k]);
			if (i && len == ref_len)
				for (size_t k = 0; k < len; k++)
					if (req.data[k] != reference[k]) {
						fprintf(stderr, " offset=%zu expected=%02x got=%02x",
							k, reference[k], req.data[k]);
						break;
					}
			fputc('\n', stderr);
			return 1;
		}
	}
	if (close(fd)) {
		perror("close");
		return 1;
	}
	printf("case=%d count=%ld len=%zu errno=%d\n", test, count, ref_len, expected);
	return 0;
usage:
	fprintf(stderr, "usage: %s {1|2|3|4|7|8|14|15} FILE COUNT\n", argv[0]);
	return 2;
}
