// SPDX-License-Identifier: GPL-2.0-only
#define _GNU_SOURCE
#include <dirent.h>
#include <err.h>
#include <fcntl.h>
#include <limits.h>
#include <spawn.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define PATH_DIR "/mnt/mf-bench"
#define SECOND 1000000000LL
enum { MAX_WORKERS = 8, MAX_SAMPLES = 100000 };
struct results {
	long long start, stop, cpu_us;
	long long lat[MAX_SAMPLES];
	int scans, pid, size;
};
static struct results *results;
static const int mixed[] = {4096, 8192, 12288, 16384, 24576, 32768, 49152, 65536};
static const char *mode;
static int workers, seconds;
static char *buf;
extern char **environ;

static long long ns(void)
{
	struct timespec t;

	if (clock_gettime(CLOCK_MONOTONIC, &t))
		err(1, "clock");
	return t.tv_sec * SECOND + t.tv_nsec;
}

static long long cpu_us(void)
{
	struct rusage a, b;

	if (getrusage(RUSAGE_SELF, &a) || getrusage(RUSAGE_CHILDREN, &b))
		err(1, "rusage");
	return 1000000LL * (a.ru_utime.tv_sec + a.ru_stime.tv_sec +
			       b.ru_utime.tv_sec + b.ru_stime.tv_sec) +
		a.ru_utime.tv_usec + a.ru_stime.tv_usec +
		b.ru_utime.tv_usec + b.ru_stime.tv_usec;
}

static void real_ls(void)
{
	char *sorted[] = { "ls", PATH_DIR, NULL };
	char *unsorted[] = { "ls", "-U", PATH_DIR, NULL };
	pid_t pid;
	int status, rc;

	rc = posix_spawn(&pid, "/usr/bin/ls", NULL, NULL,
			 !strcmp(mode, "ls") ? sorted : unsorted, environ);
	if (rc)
		errx(1, "spawn ls: %s", strerror(rc));
	if (waitpid(pid, &status, 0) < 0 || !WIFEXITED(status) || WEXITSTATUS(status))
		errx(1, "ls failed");
}

static void direct(int size)
{
	int fd = open(PATH_DIR, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
	int entries = 0;
	ssize_t bytes;

	if (fd < 0)
		err(1, "open");
	while ((bytes = syscall(SYS_getdents64, fd, buf, size)) > 0) {
		for (ssize_t pos = 0; pos < bytes; ) {
			const struct dirent64 *d = (void *)(buf + pos);
			if (bytes - pos < 24 || d->d_reclen != (entries < 2 ? 24 : 32) ||
			    pos + d->d_reclen > bytes)
				errx(1, "unexpected dirent at %d", entries);
			entries++;
			pos += d->d_reclen;
		}
	}
	if (bytes < 0)
		err(1, "getdents64");
	if (close(fd) || entries != 32770)
		errx(1, "count %d", entries);
}

static void once(int size)
{
	if (size)
		direct(size);
	else
		real_ls();
}

static void worker(int i, int ready[2], int go[2])
{
	struct results *r = &results[i];
	long long start_cpu, t, end;
	char byte;
	int out;

	close(ready[0]);
	close(go[1]);
	out = open("/dev/null", O_WRONLY);
	if (out < 0 || dup2(out, STDOUT_FILENO) < 0)
		err(1, "redirect");
	close(out);
	r->pid = getpid();
	r->size = !strcmp(mode, "mixed") ? mixed[i] : !strcmp(mode, "dir4") ? 4096 :
		  !strcmp(mode, "dir32") ? 32768 :
		  !strcmp(mode, "dir1m") ? (1 << 20) : 0;
	if (r->size && !(buf = malloc(r->size)))
		err(1, "malloc");
	once(r->size);
	once(r->size);
	if (write(ready[1], "R", 1) != 1)
		err(1, "ready");
	close(ready[1]);
	if (read(go[0], &byte, 1) != 0)
		err(1, "go");
	close(go[0]);
	start_cpu = cpu_us();
	r->start = t = ns();
	do {
		once(r->size);
		end = ns();
		if (r->scans >= MAX_SAMPLES)
			errx(1, "latency array full");
		r->lat[r->scans++] = end - t;
		t = end;
	} while (end - r->start < SECOND * seconds);
	r->stop = end;
	r->cpu_us = cpu_us() - start_cpu;
	_exit(0);
}

static int cmp(const void *a, const void *b)
{
	long long x = *(const long long *)a, y = *(const long long *)b;
	return (x > y) - (x < y);
}

int main(int argc, char **argv)
{
	int ready[2], go[2], status, total = 0, failed = 0;
	long long first = LLONG_MAX, last = 0, latest = 0, earliest = LLONG_MAX;
	long long *all, cpu = 0;
	char byte;

	if (argc != 4)
		return 2;
	mode = argv[1];
	workers = atoi(argv[2]);
	seconds = atoi(argv[3]);
	if (workers < 1 || workers > MAX_WORKERS || seconds < 11 || seconds > 30 ||
	    (strcmp(mode, "ls") && strcmp(mode, "lsU") && strcmp(mode, "dir4") &&
	     strcmp(mode, "dir32") && strcmp(mode, "dir1m") && strcmp(mode, "mixed")))
		return 2;
	results = mmap(NULL, sizeof(*results)*workers, PROT_READ | PROT_WRITE,
		       MAP_SHARED | MAP_ANONYMOUS, -1, 0);
	if (results == MAP_FAILED || pipe2(ready, O_CLOEXEC) || pipe2(go, O_CLOEXEC))
		err(1, "setup");
	for (int i = 0; i < workers; i++) {
		pid_t pid = fork();
		if (pid < 0)
			err(1, "fork");
		if (!pid)
			worker(i, ready, go);
	}
	close(ready[1]);
	close(go[0]);
	for (int i = 0; i < workers; i++)
		if (read(ready[0], &byte, 1) != 1)
			errx(1, "warmup failed");
	close(ready[0]);
	close(go[1]);
	for (int i = 0; i < workers; i++)
		if (wait(&status) < 0 || !WIFEXITED(status) || WEXITSTATUS(status))
			failed++;
	if (failed)
		errx(1, "failed workers: %d", failed);
	all = malloc(sizeof(*all)*workers*MAX_SAMPLES);
	if (!all)
		err(1, "malloc");
	printf("{\"mode\":\"%s\",\"jobs\":%d,\"seconds\":%d,\"workers\":[",
	       mode, workers, seconds);
	for (int i = 0; i < workers; i++) {
		struct results *r = &results[i];
		if (r->start < first) first = r->start;
		if (r->stop > last) last = r->stop;
		if (r->start > latest) latest = r->start;
		if (r->stop < earliest) earliest = r->stop;
		memcpy(all + total, r->lat, r->scans * sizeof(*all));
		total += r->scans;
		cpu += r->cpu_us;
		printf("%s{\"pid\":%d,\"buf\":%d,\"scans\":%d,\"start_ns\":%lld,"
		       "\"stop_ns\":%lld,\"cpu_us\":%lld}", i ? "," : "",
		       r->pid, r->size, r->scans, r->start, r->stop, r->cpu_us);
	}
	if (earliest - latest <= 10*SECOND)
		errx(1, "insufficient overlap");
	qsort(all, total, sizeof(*all), cmp);
	printf("],\"elapsed_ns\":%lld,\"overlap_ns\":%lld,\"scans\":%d,"
	       "\"p50_ns\":%lld,\"p95_ns\":%lld,\"p99_ns\":%lld,"
	       "\"cpu_us\":%lld}\n", last-first, earliest-latest, total,
	       all[(total-1)/2], all[(total*95-1)/100], all[(total*99-1)/100], cpu);
	return 0;
}
