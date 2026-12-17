// SPDX-License-Identifier: GPL-2.0-only
/*
 * Test companion to compound-client.diff. Run as root on a CIFS mount
 * containing a dedicated 4096-byte file filled entirely with ASCII 'A'.
 * Each successful ioctl represents one verified native compound request.
 */
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

struct smb_query_info {
	uint32_t info_type, file_info_class, additional_information, flags;
	uint32_t input_buffer_length, output_buffer_length;
};

#define CIFS_QUERY_INFO _IOWR(0xcf, 7, struct smb_query_info)

int main(int argc, char **argv)
{
	const char *modes[] = { "flush2", "read256", "query5", "qread256", "read64", "qread64" };
	const char *file = "/mnt/smb-compound-bench";
	struct smb_query_info qi = { .flags = 0x4b534d40 };
	char *end;
	long count;
	int fd;

	if (argc != 3)
		goto usage;
	for (unsigned int i = 0; i < sizeof(modes) / sizeof(*modes); i++)
		if (!strcmp(argv[1], modes[i]))
			qi.info_type = i + 1;
	errno = 0;
	count = strtol(argv[2], &end, 10);
	if (!qi.info_type || errno || *end || count < 1)
		goto usage;
	fd = open(file, O_RDWR | O_NOFOLLOW | O_CLOEXEC);
	if (fd < 0) {
		perror(file);
		return 1;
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
	return 0;

usage:
	fprintf(stderr, "usage: %s flush2|read256|query5|qread256|read64|qread64 COUNT\n", argv[0]);
	return 2;
}
