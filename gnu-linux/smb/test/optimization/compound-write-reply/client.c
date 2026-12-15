// SPDX-License-Identifier: GPL-2.0-only
/* Time one outstanding related CREATE + WRITE + CLOSE at a time. */
#include <errno.h>
#include <inttypes.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <smb2/smb2.h>
#include <smb2/libsmb2.h>
#include <smb2/libsmb2-raw.h>

static uint8_t payload[1024];

struct response {
	const char *name;
	int done;
};

static void check_reply(struct smb2_context *ctx, int status, void *data,
			void *opaque)
{
	struct response *r = opaque;

	(void)ctx;
	if (status || r->done) {
		fprintf(stderr, "%s status=%#x duplicate=%d\n", r->name,
			(unsigned int)status, r->done);
		exit(1);
	}
	if (!strcmp(r->name, "WRITE")) {
		struct smb2_write_reply *reply = data;

		if (!reply || reply->count != sizeof(payload)) {
			fprintf(stderr, "Missing or short WRITE reply\n");
			exit(1);
		}
	}
	r->done = 1;
}

static void fail(struct smb2_context *ctx, const char *what)
{
	fprintf(stderr, "%s: %s\n", what, smb2_get_error(ctx));
	exit(1);
}

static void compound(struct smb2_context *ctx, const char *path, int first)
{
	struct smb2_create_request open = {
		.impersonation_level = SMB2_IMPERSONATION_IMPERSONATION,
		.desired_access = SMB2_GENERIC_READ | SMB2_GENERIC_WRITE,
		.file_attributes = SMB2_FILE_ATTRIBUTE_NORMAL,
		.share_access = SMB2_FILE_SHARE_READ | SMB2_FILE_SHARE_WRITE |
				SMB2_FILE_SHARE_DELETE,
		.create_disposition = first ? SMB2_FILE_CREATE : SMB2_FILE_OPEN_IF,
		.create_options = SMB2_FILE_NON_DIRECTORY_FILE | SMB2_FILE_SEQUENTIAL_ONLY,
		.name = path,
	};
	struct smb2_write_request write = {
		.buf = payload, .length = sizeof(payload), .offset = 0,
	};
	struct smb2_close_request close = {0};
	struct response replies[] = {{"CREATE", 0}, {"WRITE", 0}, {"CLOSE", 0}};
	struct smb2_pdu *pdu, *next;

	memcpy(write.file_id, compound_file_id, sizeof(write.file_id));
	memcpy(close.file_id, compound_file_id, sizeof(close.file_id));
	pdu = smb2_cmd_create_async(ctx, &open, check_reply, &replies[0]);
	if (!pdu)
		fail(ctx, "CREATE");
	next = smb2_cmd_write_async(ctx, &write, 0, check_reply, &replies[1]);
	if (!next)
		fail(ctx, "WRITE");
	smb2_add_compound_pdu(ctx, pdu, next);
	next = smb2_cmd_close_async(ctx, &close, check_reply, &replies[2]);
	if (!next)
		fail(ctx, "CLOSE");
	smb2_add_compound_pdu(ctx, pdu, next);
	smb2_queue_pdu(ctx, pdu);

	while (!replies[0].done || !replies[1].done || !replies[2].done) {
		struct pollfd fd = {
			.fd = smb2_get_fd(ctx), .events = smb2_which_events(ctx),
		};
		int n = poll(&fd, 1, 10000);

		if (n < 0 && errno == EINTR)
			continue;
		if (n <= 0 || smb2_service(ctx, fd.revents) < 0)
			fail(ctx, "SMB poll/service failed or timed out");
	}
}

static int64_t now_ns(void)
{
	struct timespec t;

	if (clock_gettime(CLOCK_MONOTONIC, &t)) {
		perror("clock_gettime");
		exit(1);
	}
	return t.tv_sec * INT64_C(1000000000) + t.tv_nsec;
}

int main(int argc, char **argv)
{
	struct smb2_context *ctx;
	const char *password = getenv("PASSWD");
	const char *path;
	int runs, n;

	if (argc != 3 || !password) {
		fprintf(stderr, "Set PASSWD and run %s SERVER pilot|bench|trace\n", argv[0]);
		return 2;
	}
	if (!strcmp(argv[2], "bench")) {
		path = "cw-4b0f5654ccce-bench.dat";
		n = 120000;
		runs = 10;
	} else if (!strcmp(argv[2], "pilot")) {
		path = "cw-4b0f5654ccce-pilot.dat";
		n = 2000;
		runs = 0;
	} else if (!strcmp(argv[2], "trace")) {
		path = "cw-4b0f5654ccce-trace.dat";
		n = 10;
		runs = 0;
	} else {
		return 2;
	}

	setvbuf(stdout, NULL, _IOLBF, 0);
	memset(payload, 'W', sizeof(payload));
	ctx = smb2_init_context();
	if (!ctx)
		return 1;
	smb2_set_version(ctx, SMB2_VERSION_0311);
	/* libsmb2 6.2 does not expose SMB2_SEC_NTLMSSP in public headers. */
	smb2_set_authentication(ctx, 1);
	smb2_set_user(ctx, "root");
	smb2_set_password(ctx, password);
	if (smb2_connect_share(ctx, argv[1], "test", "root"))
		fail(ctx, "connect");
	if (smb2_get_dialect(ctx) != SMB2_VERSION_0311)
		fail(ctx, "expected SMB 3.1.1");
	printf("dialect=%#x path=%s bytes=%zu\n", smb2_get_dialect(ctx), path,
	       sizeof(payload));
	/* Exclusive creation, outside the clock. Never replace an existing file. */
	compound(ctx, path, 1);
	if (!runs) {
		int trace = !strcmp(argv[2], "trace");

		if (trace) {
			puts("READY: enable server trace, then press Enter");
			if (getchar() != '\n')
				return 1;
		}
		for (int i = 0; i < n; i++)
			compound(ctx, path, 0);
		if (trace) {
			puts("DONE: disable server trace, then press Enter");
			if (getchar() != '\n')
				return 1;
		}
	} else {
		for (int j = 0; j <= runs; j++) {
			int64_t start = now_ns();

			for (int i = 0; i < n; i++)
				compound(ctx, path, 0);
			int64_t elapsed = now_ns() - start;

			printf("%s %d %d %" PRId64 "\n", j ? "sample" : "warmup",
			       j, n, elapsed);
		}
	}
	if (smb2_disconnect_share(ctx))
		fail(ctx, "disconnect");
	smb2_destroy_context(ctx);
	printf("verified %d CREATE+WRITE(1024)+CLOSE including setup\n",
	       1 + n * (runs ? runs + 1 : 1));
	return 0;
}
