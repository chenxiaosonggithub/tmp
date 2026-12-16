// SPDX-License-Identifier: GPL-2.0-only
// Run on x86-64 Linux with an open CIFS file on fd 9.
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>

/* fs/smb/client/cifs_ioctl.h. This ioctl uses a trailing data buffer. */
struct smb_query_info {
	uint32_t info_type, file_info_class, additional_information;
	uint32_t flags, input_buffer_length, output_buffer_length;
};

#define CIFS_QUERY_INFO _IOWR(0xcf, 7, struct smb_query_info)

int main(int argc, char **argv)
{
	struct {
		struct smb_query_info info;
		unsigned char data[64];
	} req = { 0 };
	unsigned char reference[40];
	unsigned int len;
	long count;
	char *end;

	if (argc != 3 || (strcmp(argv[1], "fullsize") && strcmp(argv[1], "basic"))) {
		fprintf(stderr, "usage: query fullsize|basic COUNT 9<file\n");
		return 2;
	}
	errno = 0;
	count = strtol(argv[2], &end, 10);
	if (errno || *end || count < 1)
		return 2;

	if (!strcmp(argv[1], "fullsize")) {
		req.info.info_type = 2;		/* SMB2_O_INFO_FILESYSTEM */
		req.info.file_info_class = 7;	/* FS_FULL_SIZE_INFORMATION */
		len = 32;
	} else {
		req.info.info_type = 1;		/* SMB2_O_INFO_FILE */
		req.info.file_info_class = 4;	/* FILE_BASIC_INFORMATION */
		len = 40;
	}
	for (long i = 0; i < count; i++) {
		/* PASSTHRU_QUERY_INFO writes back the actual response length. */
		req.info.input_buffer_length = sizeof(req.data);
		memset(req.data, 0xa5, sizeof(req.data));
		if (ioctl(9, CIFS_QUERY_INFO, &req) < 0) {
			perror("CIFS_QUERY_INFO");
			return 1;
		}
		if (req.info.input_buffer_length != len ||
		    (i && memcmp(reference, req.data, len))) {
			fprintf(stderr, "unexpected reply #%ld, %u bytes\n",
				i + 1, req.info.input_buffer_length);
			return 1;
		}
		if (!i)
			memcpy(reference, req.data, len);
	}
	printf("reply %s %ld %u ", argv[1], count, len);
	for (unsigned int j = 0; j < len; j++)
		printf("%02x", reference[j]);
	putchar('\n');
	return 0;
}
