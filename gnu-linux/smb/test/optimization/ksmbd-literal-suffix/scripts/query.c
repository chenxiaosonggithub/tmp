// SPDX-License-Identifier: GPL-2.0-only
/* SMB 3.1.1 full directory scans. A zero scan count prints the warmup names. */
#include <endian.h>
#include <err.h>
#include <errno.h>
#include <poll.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <smb2/smb2.h>
#include <smb2/libsmb2.h>
#include <smb2/libsmb2-raw.h>
#include <smb2/smb2-errors.h>

enum command { OPEN, QUERY, CLOSE };
static struct smb2_context *ctx;
static smb2_file_id fid;
static int done, eof, record, dump, entries, pages;
static uint8_t reference[8 * 1024 * 1024];
static size_t used, expected;
static int expected_pages;

static long long ns(void)
{
	struct timespec t;

	if (clock_gettime(CLOCK_MONOTONIC, &t))
		err(1, "clock");
	return t.tv_sec * 1000000000LL + t.tv_nsec;
}

static uint32_t get32(const uint8_t *p)
{
	uint32_t x;

	memcpy(&x, p, sizeof(x));
	return le32toh(x);
}

/* FILE_ID_FULL_DIR_INFORMATION. Ignore metadata that can change on access. */
static void check_page(const struct smb2_query_directory_reply *reply)
{
	const uint8_t *p = reply->output_buffer;
	uint32_t n = reply->output_buffer_length;

	pages++;
	for (;;) {
		uint32_t next, size;

		if (n < 80 || !p)
			errx(1, "short response");
		next = get32(p);
		size = get32(p + 60);
		if (!size || size % 2 || size > n - 80 ||
		    (next && (next < 80 + size || next > n || next % 8)) ||
		    size + 4 > sizeof(reference) - used)
			errx(1, "bad record at %d", entries);
		if (record) {
			memcpy(reference + used, p + 60, 4);
			memcpy(reference + used + 4, p + 80, size);
		} else if (memcmp(reference + used, p + 60, 4) ||
			   memcmp(reference + used + 4, p + 80, size)) {
			errx(1, "different name/order at %d", entries);
		}
		if (dump) {
			const char *name = smb2_utf16_to_utf8((const uint16_t *)(p + 80),
							      size / 2);
			if (!name)
				errx(1, "decode");
			puts(name);
			free((void *)name);
		}
		used += size + 4;
		entries++;
		if (!next)
			break;
		p += next;
		n -= next;
	}
}

static void result(struct smb2_context *smb, int status, void *data, void *arg)
{
	enum command op = (enum command)(uintptr_t)arg;

	if (op == QUERY && (uint32_t)status == SMB2_STATUS_NO_MORE_FILES)
		eof = 1;
	else if (status || !data)
		errx(1, "op %d status %#x %s", op, status, smb2_get_error(smb));
	else if (op == OPEN)
		memcpy(fid, ((struct smb2_create_reply *)data)->file_id, sizeof(fid));
	else if (op == QUERY)
		check_page(data);
	done = 1;
}

static void wait_for(struct smb2_pdu *pdu)
{
	if (!pdu)
		errx(1, "build command: %s", smb2_get_error(ctx));
	done = 0;
	smb2_queue_pdu(ctx, pdu);
	while (!done) {
		struct pollfd fd = {
			.fd = smb2_get_fd(ctx), .events = smb2_which_events(ctx),
		};
		int n = poll(&fd, 1, 5000);

		if (n < 0 && errno == EINTR)
			continue;
		if (n <= 0 || smb2_service(ctx, fd.revents) < 0)
			errx(1, "poll/service: %s", smb2_get_error(ctx));
	}
}

static void scan(const char *dir, const char *pattern, int limit)
{
	struct smb2_create_request o = {
		.name = dir,
		.impersonation_level = SMB2_IMPERSONATION_IMPERSONATION,
		.desired_access = SMB2_GENERIC_READ,
		.share_access = SMB2_FILE_SHARE_READ | SMB2_FILE_SHARE_WRITE |
				SMB2_FILE_SHARE_DELETE,
		.create_disposition = SMB2_FILE_OPEN,
		.create_options = SMB2_FILE_DIRECTORY_FILE,
	};
	struct smb2_close_request c = {0};

	entries = pages = eof = used = 0;
	wait_for(smb2_cmd_create_async(ctx, &o, result, (void *)OPEN));
	while (!eof) {
		struct smb2_query_directory_request q = {
			.file_information_class = SMB2_FILE_ID_FULL_DIRECTORY_INFORMATION,
			.output_buffer_length = limit,
			.name = pattern,
		};

		memcpy(q.file_id, fid, sizeof(fid));
		wait_for(smb2_cmd_query_directory_async(ctx, &q, result, (void *)QUERY));
	}
	memcpy(c.file_id, fid, sizeof(fid));
	wait_for(smb2_cmd_close_async(ctx, &c, result, (void *)CLOSE));
	if (record) {
		expected = used;
		expected_pages = pages;
		record = 0;
	} else if (expected != used || expected_pages != pages) {
		errx(1, "unexpected result size or pages");
	}
}

#ifdef PIN_TEST
#include <unistd.h>
/* Ask the server to set affinity before the first warmup scan. */
static void await_pin(void)
{
	FILE *f = fopen(getenv("READY"), "wx");

	if (!f || fclose(f))
		err(1, "ready");
	for (int i = 0; i < 500; i++) {
		if (access(getenv("PINNED"), F_OK) == 0)
			return;
		usleep(20000);
	}
	errx(1, "server pin timeout");
}
#endif

int main(int argc, char **argv)
{
	long long start, elapsed = 0, scans = 0;
	int batches, limit;

	if (argc != 6 || !getenv("PASSWD"))
		errx(2, "usage: %s server dir pattern batches limit", argv[0]);
	batches = atoi(argv[4]);
	limit = atoi(argv[5]);
	if (batches < 0 || limit < 1024 || limit > 65536)
		return 2;
	ctx = smb2_init_context();
	if (!ctx)
		return 1;
	smb2_set_version(ctx, SMB2_VERSION_0311);
	smb2_set_authentication(ctx, 1);
	smb2_set_user(ctx, "root");
	smb2_set_password(ctx, getenv("PASSWD"));
	if (smb2_connect_share(ctx, argv[1], "test", "root") ||
	    smb2_get_dialect(ctx) != SMB2_VERSION_0311)
		errx(1, "connect: %s", smb2_get_error(ctx));
#ifdef PIN_TEST
	if (!getenv("READY") || !getenv("PINNED"))
		return 2;
	await_pin();
#endif
	record = 1;
	dump = batches == 0;
	scan(argv[2], argv[3], limit);
	if (!dump)
		for (int i = 1; i < 6; i++)
			scan(argv[2], argv[3], limit);
	start = ns();
	while (scans < batches) {
		scan(argv[2], argv[3], limit);
		scans++;
		elapsed = ns() - start;
	}
	if (smb2_disconnect_share(ctx))
		errx(1, "disconnect: %s", smb2_get_error(ctx));
	smb2_destroy_context(ctx);
	if (!dump)
		printf("{\"entries\":%d,\"pages\":%d,\"scans\":%lld,"
		       "\"elapsed_ns\":%lld,\"checks\":\"ok\"}\n",
		       entries, pages, scans, elapsed);
	return 0;
}
