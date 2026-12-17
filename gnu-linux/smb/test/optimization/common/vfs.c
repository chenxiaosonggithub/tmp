// SPDX-License-Identifier: GPL-2.0-only
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

struct smb_query_info {
	uint32_t type, cls, extra, flags, input_len, output_len;
};
#define CIFS_QUERY_INFO _IOWR(0xcf, 7, struct smb_query_info)
#define SIZE (4 * 1024 * 1024)
static unsigned char data[SIZE] __attribute__((aligned(4096)));

int main(int argc, char **argv)
{
	struct {
		struct smb_query_info q;
		uint64_t args[2];
	} req = { .q.flags = 1 };
	int test, fd;
	long count;
	char *end;

	if (argc != 4)
		return 2;
	test = atoi(argv[1]);
	count = strtol(argv[3], &end, 10);
	if (*end || count <= 0 || (test != 10 && test != 11 && test != 13))
		return 2;
	fd = open(argv[2], (test == 13 ? O_RDONLY | O_DIRECT : O_RDWR) | O_NOFOLLOW);
	if (fd < 0) {
		perror(argv[2]);
		return 1;
	}
	req.q.type = test == 10 ? 0x000980c8 : 0x000900c4;
	req.q.output_len = test == 10 ? 16 : 1;
	req.args[1] = 4096;
	for (long i = 0; i < count; i++) {
		if (test == 13) {
			ssize_t n = pread(fd, data, SIZE, 0);

			if (n != 1024 || data[0] != 'S' || memcmp(data, data + 1, 1023)) {
				fprintf(stderr, "stream read %ld returned %zd errno=%d\n", i, n, errno);
				return 1;
			}
			data[0] = 0;
			continue;
		}
		for (int j = test == 11; j >= 0; j--) {
			req.args[0] = j;
			if (ioctl(fd, CIFS_QUERY_INFO, &req) < 0) {
				perror("CIFS_QUERY_INFO");
				return 1;
			}
		}
	}
	if (close(fd))
		return 1;
	printf("case=%d count=%ld\n", test, count);
	return 0;
}
