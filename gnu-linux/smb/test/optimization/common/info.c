// SPDX-License-Identifier: GPL-2.0-only
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

int main(int argc, char **argv)
{
	struct statx st;
	char *end;
	long n;

	if (argc != 3) {
		fprintf(stderr, "usage: info set|query COUNT 9<>file\n");
		return 2;
	}
	errno = 0;
	n = strtol(argv[2], &end, 10);
	if (errno || *end || n <= 0)
		return 2;

	if (!strcmp(argv[1], "set")) {
		for (long i = 0; i < n; i++) {
			if (ftruncate(9, 6 - (i & 1))) {
				perror("ftruncate");
				return 1;
			}
		}
	} else if (!strcmp(argv[1], "query")) {
		for (long i = 0; i < n; i++) {
			if (statx(9, "", AT_EMPTY_PATH | AT_STATX_FORCE_SYNC,
				  STATX_SIZE, &st)) {
				perror("statx");
				return 1;
			}
			if (!(st.stx_mask & STATX_SIZE) || st.stx_size != 5) {
				fprintf(stderr, "invalid size at query %ld\n", i + 1);
				return 1;
			}
		}
	} else {
		return 2;
	}
	return 0;
}
