// SPDX-License-Identifier: GPL-2.0-only
/* Overwrite a dedicated scratch file on a compress-enabled SMB 3.1.1 mount. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <unistd.h>

enum { write_size = 4 * 1024 * 1024 };

int main(int argc, char **argv)
{
	struct stat st;
	unsigned char *buf;
	long count;
	char *end;
	int fd, rc = 1;

	if (argc != 3) {
		fprintf(stderr, "usage: %s FILE COUNT\n", argv[0]);
		return 2;
	}
	errno = 0;
	count = strtol(argv[2], &end, 10);
	if (errno || *end || count <= 0 || count > INT_MAX) {
		fprintf(stderr, "invalid count: %s\n", argv[2]);
		return 2;
	}

	buf = aligned_alloc(65536, write_size);
	if (!buf) {
		perror("aligned_alloc");
		return 1;
	}
	/* Both halves of the compression sample repeat the same 256 bytes. */
	for (size_t i = 0; i < write_size; i++)
		buf[i] = (unsigned char)i;

	fd = open(argv[1], O_WRONLY | O_CREAT | O_DIRECT | O_NOFOLLOW, 0600);
	if (fd < 0) {
		perror(argv[1]);
		goto out;
	}
	if (fstat(fd, &st)) {
		perror("fstat");
		goto close_fd;
	}
	if (!S_ISREG(st.st_mode) || (st.st_size && st.st_size != write_size)) {
		fprintf(stderr, "expected an empty or 4 MiB regular test file\n");
		goto close_fd;
	}

	for (long i = 0; i < count; i++) {
		ssize_t n = pwrite(fd, buf, write_size, 0);

		if (n < 0) {
			perror("pwrite");
			goto close_fd;
		}
		if (n != write_size) {
			fprintf(stderr, "write %ld returned %zd bytes\n", i + 1, n);
			goto close_fd;
		}
	}
	rc = 0;
close_fd:
	if (close(fd)) {
		perror("close");
		rc = 1;
	}
out:
	free(buf);
	return rc;
}
