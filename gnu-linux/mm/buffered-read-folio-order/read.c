// SPDX-License-Identifier: GPL-2.0-only
#include <errno.h>
#include <stdint.h>
#include <time.h>
#include <unistd.h>

static uint64_t ns(clockid_t id)
{
	struct timespec ts;

	clock_gettime(id, &ts);
	return ts.tv_sec * 1000000000ULL + ts.tv_nsec;
}

int read_test(int fd, char *buf, size_t len, size_t bs, uint64_t *elapsed)
{
	uint64_t wall, cpu;
	size_t off = 0;

	cpu = ns(CLOCK_THREAD_CPUTIME_ID);
	wall = ns(CLOCK_MONOTONIC_RAW);
	while (off < len) {
		ssize_t got = read(fd, buf + off, bs);

		if (got < 0)
			return -errno;
		if ((size_t)got != (len - off < bs ? len - off : bs))
			return -EIO;
		off += got;
	}
	elapsed[0] = ns(CLOCK_MONOTONIC_RAW) - wall;
	elapsed[1] = ns(CLOCK_THREAD_CPUTIME_ID) - cpu;
	return 0;
}
