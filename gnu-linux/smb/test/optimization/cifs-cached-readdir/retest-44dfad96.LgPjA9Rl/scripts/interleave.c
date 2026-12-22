// SPDX-License-Identifier: GPL-2.0-only
/* Verify independent readers of a prewarmed CIFS directory. */
#define _GNU_SOURCE
#include <dirent.h>
#include <err.h>
#include <errno.h>
#include <fcntl.h>
#include <sched.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>

enum { FILES = 32768, TOTAL = FILES + 2, READERS = 8, MAX_BATCH = 65536 };
static const size_t sizes[READERS] = { 512, 1024, 2048, 3072, 4096, 8192, 16384, 32768 };
static struct {
	ino64_t ino;
	off64_t off;
	unsigned char type;
	char name[9];
} ref[TOTAL];
static unsigned char seen[FILES];
static char *buf;
static int reader = -1;

static int open_dir(const char *path)
{
	int fd = open(path, O_RDONLY | O_DIRECTORY);

	if (fd < 0)
		err(1, "open %s", path);
	return fd;
}

static void record(int i, const struct dirent64 *d)
{
	if (i < 2) {
		if (strcmp(d->d_name, i ? ".." : "."))
			errx(1, "expected dot entry at %d", i);
	} else {
		int n = 0;

		if (strlen(d->d_name) != 8)
			errx(1, "unexpected name %s", d->d_name);
		for (int k = 0; k < 8; k++) {
			unsigned int digit = d->d_name[k] - '0';

			if (digit > 9)
				errx(1, "non-digit in %s", d->d_name);
			n = n * 10 + digit;
		}
		if (n >= FILES || seen[n]++)
			errx(1, "unexpected or repeated file %s", d->d_name);
	}
	if (d->d_off <= (i ? ref[i - 1].off : 0))
		errx(1, "non-increasing offset at %d", i);
	strcpy(ref[i].name, d->d_name);
	ref[i].off = d->d_off;
	ref[i].ino = d->d_ino;
	ref[i].type = d->d_type;
}

static int batch(int fd, int *index, size_t size)
{
	const size_t header = offsetof(struct dirent64, d_name);
	ssize_t bytes = syscall(SYS_getdents64, fd, buf, size);

	if (bytes < 0)
		err(1, "reader %d getdents64 at %d", reader, *index);
	if (!bytes && *index != TOTAL)
		errx(1, "reader %d early EOF at %d", reader, *index);
	for (size_t p = 0; p < (size_t)bytes; ) {
		const struct dirent64 *d = (void *)(buf + p);
		size_t left = bytes - p;
		int i = *index;

		if (i >= TOTAL || left <= header || d->d_reclen <= header ||
		    d->d_reclen > left || d->d_reclen % 8 ||
		    !memchr(d->d_name, 0, d->d_reclen - header))
			errx(1, "reader %d invalid record at %d", reader, i);
		if (reader < 0)
			record(i, d);
		else if (strcmp(ref[i].name, d->d_name) || ref[i].off != d->d_off ||
			 ref[i].ino != d->d_ino || ref[i].type != d->d_type)
			errx(1, "reader %d mismatch at %d (%s)", reader, i, d->d_name);
		(*index)++;
		p += d->d_reclen;
	}
	return bytes != 0;
}

static void seek_to(int fd, int *index, int target)
{
	off64_t off = target ? ref[target - 1].off : 0;

	if (lseek64(fd, off, SEEK_SET) != off)
		err(1, "reader %d seek to %d", reader, target);
	*index = target;
}

static void check_reader(const char *path, int gate[2])
{
	int fd = open_dir(path), i;
	size_t size = sizes[reader];
	char byte;

	/* The last child to open its own directory releases all readers. */
	close(gate[1]);
	if (read(gate[0], &byte, 1) != 0)
		err(1, "start barrier");
	close(gate[0]);

	seek_to(fd, &i, 2 + reader * (FILES / READERS));
	for (int k = 0; k < 3; k++) {
		batch(fd, &i, size);
		sched_yield();
	}
	seek_to(fd, &i, TOTAL - 1);
	while (batch(fd, &i, size))
		;
	batch(fd, &i, size);

	/* Retry the first non-dot entry after a buffer too small for it. */
	seek_to(fd, &i, 2);
	if (syscall(SYS_getdents64, fd, buf, 24) != -1 || errno != EINVAL)
		errx(1, "reader %d expected EINVAL", reader);
	batch(fd, &i, size);
	seek_to(fd, &i, 1);
	batch(fd, &i, size);

	seek_to(fd, &i, 0);
	while (batch(fd, &i, size))
		;
	batch(fd, &i, size);
	if (close(fd))
		err(1, "reader %d close", reader);
}

int main(int argc, char **argv)
{
	const char *path = argc > 1 ? argv[1] : "/mnt/mf-bench";
	int gate[2], status, fd, i = 0, failed = 0;

	if (argc > 2)
		errx(2, "usage: %s [path]", argv[0]);
	buf = malloc(MAX_BATCH);
	if (!buf)
		err(1, "malloc");
	fd = open_dir(path);
	while (batch(fd, &i, MAX_BATCH))
		;
	if (close(fd))
		err(1, "reference close");
	if (pipe(gate))
		err(1, "pipe");
	for (int n = 0; n < READERS; n++) {
		pid_t pid = fork();

		if (pid < 0)
			err(1, "fork");
		if (!pid) {
			reader = n;
			check_reader(path, gate);
			_exit(0);
		}
	}
	close(gate[0]);
	close(gate[1]);
	for (int n = 0; n < READERS; n++) {
		if (wait(&status) < 0)
			err(1, "wait");
		if (!WIFEXITED(status) || WEXITSTATUS(status))
			failed++;
	}
	free(buf);
	if (failed)
		errx(1, "%d readers failed", failed);
	printf("{\"readers\":%d,\"files\":%d,\"checks\":\"ok\"}\n", READERS, FILES);
	return 0;
}
