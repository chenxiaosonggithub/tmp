// SPDX-License-Identifier: GPL-2.0-only
/* Used only with the temporary CIFS module built with compound-client.diff. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <unistd.h>

struct smb_query_info {
	uint32_t info_type, file_info_class, additional_information;
	uint32_t flags, input_buffer_length, output_buffer_length;
};

#define CIFS_QUERY_INFO _IOWR(0xcf, 7, struct smb_query_info)

static const char *const modes[] = {
	[1] = "fixed-ioctl-compound",
	[2] = "stream-single",
	[3] = "write",
	[4] = "ranges16-compound",
	[5] = "ranges16k-compound",
	[6] = "ea-single",
	[7] = "normalized-single",
	[8] = "security-pair",
	[9] = "unsupported-ioctl-single",
	[10] = "reparse5",
	[11] = "security-single",
};

int main(int argc, char **argv)
{
	const char *file = "/mnt/smb-series-extra";
	struct smb_query_info qi = { .flags = 0x4b534d41 };
	struct stat st;
	char *end;
	long count;
	int fd;

	if (argc != 3)
		goto usage;
	for (unsigned int i = 1; i < sizeof(modes) / sizeof(*modes); i++)
		if (!strcmp(argv[1], modes[i]))
			qi.info_type = i;
	errno = 0;
	count = strtol(argv[2], &end, 10);
	if (!qi.info_type || errno || *end || count < 1 || count > INT_MAX)
		goto usage;
	if (geteuid()) {
		fprintf(stderr, "Must run as root in the CIFS test guest\n");
		return 1;
	}
	fd = open(file, O_RDWR | O_NOFOLLOW | O_CLOEXEC);
	if (fd < 0) {
		perror(file);
		return 1;
	}
	if (fstat(fd, &st) || !S_ISREG(st.st_mode) || st.st_size != 4096) {
		fprintf(stderr, "%s must be a regular 4096-byte file\n", file);
		close(fd);
		return 1;
	}
	if (qi.info_type == 3) {
		char data[4096], expected[4096];

		memset(expected, 'A', sizeof(expected));
		if (pread(fd, data, sizeof(data), 0) != (ssize_t)sizeof(data) ||
		    memcmp(data, expected, sizeof(data))) {
			fprintf(stderr, "%s must contain 4096 ASCII A bytes\n", file);
			close(fd);
			return 1;
		}
	}
	for (long i = 0; i < count; i++) {
		if (ioctl(fd, CIFS_QUERY_INFO, &qi)) {
			fprintf(stderr, "%s at %ld/%ld: %s\n", argv[1], i + 1,
				count, strerror(errno));
			close(fd);
			return 1;
		}
	}
	if (close(fd)) {
		perror("close");
		return 1;
	}
	printf("verified %s %ld\n", argv[1], count);
	return 0;
usage:
	fprintf(stderr, "usage: %s NAME COUNT\nNAME:", argv[0]);
	for (unsigned int i = 1; i < sizeof(modes) / sizeof(*modes); i++)
		fprintf(stderr, " %s", modes[i]);
	fputc('\n', stderr);
	return 2;
}
