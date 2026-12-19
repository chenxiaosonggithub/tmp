// SPDX-License-Identifier: GPL-2.0-only
#define _GNU_SOURCE
#include <dirent.h>
#include <err.h>
#include <fcntl.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

enum { FILES = 32768, TOTAL = FILES + 2 };
enum mode { RECORD, CHECK, COUNT };
static struct { char name[9]; off_t off; } ref[TOTAL];
static unsigned char seen[FILES];
static char *buf;
static size_t size;

static long long now_ns(void)
{
	struct timespec ts;

	if (clock_gettime(CLOCK_MONOTONIC, &ts))
		err(1, "clock_gettime");
	return ts.tv_sec * 1000000000LL + ts.tv_nsec;
}

static int open_dir(void)
{
	int fd = open("/mnt/cached", O_RDONLY | O_DIRECTORY);

	if (fd < 0)
		err(1, "open /mnt/cached");
	return fd;
}

static void record(int i, const struct dirent64 *d, size_t len)
{
	int n = 0;

	if (i < 2) {
		if (strcmp(d->d_name, i ? ".." : "."))
			errx(1, "expected dot entry at %d", i);
	} else {
		if (len != 8)
			errx(1, "unexpected name %s", d->d_name);
		for (int j = 0; j < 8; j++) {
			unsigned digit = d->d_name[j] - '0';

			if (digit > 9)
				errx(1, "non-digit in %s", d->d_name);
			n = n * 10 + digit;
		}
		if (n >= FILES || seen[n]++)
			errx(1, "unexpected or duplicate file %s", d->d_name);
	}
	if (d->d_off <= (i ? ref[i - 1].off : 0))
		errx(1, "non-increasing d_off at %d", i);
	memcpy(ref[i].name, d->d_name, len + 1);
	ref[i].off = d->d_off;
}

/* The index includes both dot entries. Return zero only at verified EOF. */
static int batch(int fd, int *index, enum mode mode)
{
	const size_t header = offsetof(struct dirent64, d_name);
	ssize_t bytes = syscall(SYS_getdents64, fd, buf, size);

	if (bytes < 0)
		err(1, "getdents64 at %d", *index);
	if (!bytes && *index != TOTAL)
		errx(1, "early EOF at %d", *index);
	for (size_t p = 0; p < (size_t)bytes; ) {
		const struct dirent64 *d = (void *)(buf + p);
		size_t remain = bytes - p;
		int i = (*index)++;

		if (i >= TOTAL || remain <= header || d->d_reclen <= header ||
		    d->d_reclen > remain || d->d_reclen % 8)
			errx(1, "bad record at %d", i);
		if (mode != COUNT) {
			size_t room = d->d_reclen - header;
			size_t len = strnlen(d->d_name, room);

			if (len == room)
				errx(1, "unterminated name at %d", i);
			if (mode == RECORD)
				record(i, d, len);
			else if (d->d_off != ref[i].off || strcmp(d->d_name, ref[i].name))
				errx(1, "name or d_off mismatch at %d (%s)", i, d->d_name);
		}
		p += d->d_reclen;
	}
	return bytes != 0;
}

static void scan(enum mode mode)
{
	int fd = open_dir(), i = 0;

	while (batch(fd, &i, mode))
		;
	if (close(fd))
		err(1, "close");
}

static void seek_to(int fd, int *index, int target)
{
	off_t off = target ? ref[target - 1].off : 0;

	if (lseek(fd, off, SEEK_SET) != off)
		errx(1, "seek failed at %d", target);
	*index = target;
}

static void check_seek(void)
{
	int a = open_dir(), b = open_dir(), i = 0, j;

	seek_to(b, &j, TOTAL / 2);
	for (int k = 0; k < 3; k++) {
		batch(a, &i, CHECK);
		batch(b, &j, CHECK);
	}
	seek_to(a, &i, TOTAL - 3);
	while (batch(a, &i, CHECK))
		;
	batch(a, &i, CHECK);
	seek_to(b, &j, 2);
	batch(b, &j, CHECK);
	seek_to(a, &i, 0);
	while (batch(a, &i, CHECK))
		;
	if (close(a) || close(b))
		err(1, "close");
}

int main(int argc, char **argv)
{
	long long start, elapsed, scans = 0;
	double seconds;
	char *end;

	if (argc != 3)
		errx(1, "usage: %s <bufsize> <seconds>", argv[0]);
	size = strtoul(argv[1], &end, 10);
	if (*end || size < 32 || size > 16777216)
		errx(1, "invalid bufsize");
	seconds = strtod(argv[2], &end);
	if (*end || !(seconds > 0 && seconds <= 86400))
		errx(1, "invalid seconds");
	buf = malloc(size);
	if (!buf)
		err(1, "malloc");

	scan(RECORD);
	check_seek();
	scan(CHECK);
	start = now_ns();
	do {
		scan(COUNT);
		scans++;
		elapsed = now_ns() - start;
	} while (elapsed < seconds * 1e9);
	scan(CHECK);
	printf("{\"bufsize\":%zu,\"scans\":%lld,\"elapsed_ns\":%lld,"
	       "\"entries\":%d,\"checks\":\"ok\"}\n", size, scans, elapsed, FILES);
	free(buf);
	return 0;
}
