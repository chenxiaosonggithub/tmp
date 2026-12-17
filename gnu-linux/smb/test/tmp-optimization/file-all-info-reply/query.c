// SPDX-License-Identifier: GPL-2.0-only
// SEEK_END revalidates the length on the open CIFS handle in both modes.
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

int main(int argc, char **argv)
{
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
		off_t size = lseek(9, 0, SEEK_END);

		if (size < 0) {
			perror("lseek");
			return 1;
		}
		if (size != 5) {
			fprintf(stderr, "unexpected length at query %ld\n", i + 1);
			return 1;
		}
	}
	printf("checked %ld size 5\n", count);
	return 0;
}
