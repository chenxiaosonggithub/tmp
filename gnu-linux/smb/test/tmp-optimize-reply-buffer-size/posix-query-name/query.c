// SPDX-License-Identifier: GPL-2.0-only
// Force one metadata refresh per iteration on a previously opened file.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/stat.h>

int main(int argc, char **argv)
{
	struct statx st;
	char *end;
	long count;

	if (argc != 2) {
		fprintf(stderr, "usage: query COUNT 9<file\n");
		return 2;
	}
	errno = 0;
	count = strtol(argv[1], &end, 10);
	if (errno || *end || count < 1)
		return 2;
	for (long i = 0; i < count; i++) {
		if (statx(9, "", AT_EMPTY_PATH | AT_STATX_FORCE_SYNC,
			  STATX_SIZE, &st)) {
			perror("statx");
			return 1;
		}
		if (!(st.stx_mask & STATX_SIZE) || st.stx_size != 5) {
			fprintf(stderr, "unexpected size or mask at query %ld\n", i + 1);
			return 1;
		}
	}
	printf("checked %ld size 5\n", count);
	return 0;
}
