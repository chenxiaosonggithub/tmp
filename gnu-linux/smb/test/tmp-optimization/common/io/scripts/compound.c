// SPDX-License-Identifier: GPL-2.0-only
/* Read a pre-existing test file containing byte i % 251 at offset i. */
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

struct check {
	int done;
	size_t offset;
	size_t size;
	uint8_t buf[4096];
};

static void result(struct smb2_context *ctx, int status, void *data, void *arg)
{
	struct check *check = arg;
	struct smb2_read_reply *reply = data;

	if (status || !data || check->done) {
		fprintf(stderr, "reply error status=%#x at %zu, %s\n",
			status, check->offset, smb2_get_error(ctx));
		exit(1);
	}
	if (check->size && check->size != reply->data_length) {
		fprintf(stderr, "length mismatch at %zu\n", check->offset);
		exit(1);
	}
	for (size_t i = 0; i < check->size; i++) {
		if (check->buf[i] != (i + check->offset) % 251) {
			fprintf(stderr, "data mismatch at %zu\n", i + check->offset);
			exit(1);
		}
	}
	check->done = 1;
}

static int run(struct smb2_context *ctx, const char *file)
{
	struct smb2_create_request open_req = {
		.name = file,
		.impersonation_level = SMB2_IMPERSONATION_IMPERSONATION,
		.desired_access = SMB2_GENERIC_READ,
		.share_access = SMB2_FILE_SHARE_READ,
		.create_disposition = SMB2_FILE_OPEN,
		.create_options = SMB2_FILE_NON_DIRECTORY_FILE,
	};
	struct smb2_close_request close_req = {0};
	struct check checks[] = {
		{0}, {.offset = 7, .size = 4096}, {.offset = 4301, .size = 1003},
		{.offset = 6100, .size = 317}, {0},
	};
	struct smb2_pdu *head, *next;

	head = smb2_cmd_create_async(ctx, &open_req, result, &checks[0]);
	if (!head)
		return -1;
	for (int i = 1; i <= 3; i++) {
		struct smb2_read_request req = {
			.offset = checks[i].offset, .length = checks[i].size,
			.buf = checks[i].buf,
		};

		memcpy(req.file_id, compound_file_id, sizeof(req.file_id));
		next = smb2_cmd_read_async(ctx, &req, result, &checks[i]);
		if (!next)
			return -1;
		smb2_add_compound_pdu(ctx, head, next);
	}
	memcpy(close_req.file_id, compound_file_id, sizeof(close_req.file_id));
	next = smb2_cmd_close_async(ctx, &close_req, result, &checks[4]);
	if (!next)
		return -1;
	smb2_add_compound_pdu(ctx, head, next);
	smb2_queue_pdu(ctx, head);
	for (int i = 0; i < 5; i++) {
		while (!checks[i].done) {
			struct pollfd fd = {
				.fd = smb2_get_fd(ctx), .events = smb2_which_events(ctx),
			};
			int n = poll(&fd, 1, 5000);

			if (n < 0 && errno == EINTR)
				continue;
			if (n <= 0 || smb2_service(ctx, fd.revents) < 0)
				return -1;
		}
	}
	return 0;
}

int main(int argc, char **argv)
{
	struct smb2_context *ctx;

	if (argc != 4 || !getenv("PASSWD") ||
	    (strcmp(argv[3], "plain") && strcmp(argv[3], "seal")))
		return 2;
	ctx = smb2_init_context();
	if (!ctx)
		return 1;
	smb2_set_version(ctx, SMB2_VERSION_0311);
	smb2_set_authentication(ctx, 1); /* NTLMSSP in libsmb2 6.2 */
	smb2_set_user(ctx, "root");
	smb2_set_password(ctx, getenv("PASSWD"));
	smb2_set_seal(ctx, !strcmp(argv[3], "seal"));
	if (smb2_connect_share(ctx, argv[1], "test", "root") ||
	    smb2_get_dialect(ctx) != SMB2_VERSION_0311)
		goto fail;
	for (int i = 0; i < 100; i++)
		if (run(ctx, argv[2]))
			goto fail;
	if (smb2_disconnect_share(ctx))
		goto fail;
	smb2_destroy_context(ctx);
	printf("%s SMB3.1.1 verified 100 x CREATE + READ(4096,1003,317) + CLOSE\n",
	       argv[3]);
	return 0;
fail:
	fprintf(stderr, "%s\n", smb2_get_error(ctx));
	return 1;
}
