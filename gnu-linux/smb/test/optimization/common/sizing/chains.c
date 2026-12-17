// SPDX-License-Identifier: GPL-2.0-only
/*
 * Model pinned reply sizes, then run the kernel's actual chaining helpers.
 * Offsets may include separately pinned data. Only the inline bytes must
 * fit in the response allocation for a terminal read / security query.
 */
extern void *calloc(size_t, size_t);
extern void free(void *);
extern void exit(int);
extern int printf(const char *fmt, ...);
struct span {
	__le16 cmd;
	unsigned int req_len, inline_bytes, external_bytes;
	u32 cl, requested;
};
#define CHECK(cond) do { if (!(cond)) { printf("failed chain %d, check %s\n", count, #cond); exit(1); } } while (0)
#define chain(...) do { struct span spans[] = {__VA_ARGS__}; walk(spans, ARRAY_SIZE(spans)); } while (0)
#define PRE {SMB2_CREATE,sizeof(struct smb2_create_req),SMB311_CREATE_RSP_SIZE-4}
#define POST {SMB2_CLOSE,sizeof(struct smb2_close_req),sizeof(struct smb2_close_rsp)}
#define FLUSH_RSP {SMB2_FLUSH,sizeof(struct smb2_flush_req),sizeof(struct smb2_flush_rsp)}
#define SECURITY(bytes) {SMB2_QUERY_INFO,sizeof(struct smb2_query_info_req),sizeof(struct smb2_query_info_rsp),bytes}
#define QUERY(cl, bytes, asked) {SMB2_QUERY_INFO,sizeof(struct smb2_query_info_req),sizeof(struct smb2_query_info_rsp)+(bytes),0,cl,asked}
#define REPARSE {SMB2_IOCTL,sizeof(struct smb2_ioctl_req),sizeof(struct smb2_ioctl_rsp)+sizeof(struct reparse_data_buffer),0,FSCTL_GET_REPARSE_POINT,16384}
#define DATA(bytes) {SMB2_READ,sizeof(struct smb2_read_req),sizeof(struct smb2_read_rsp),bytes}
static int count;
static void walk(struct span *s, unsigned int n)
{
	struct smb_version_values vals = {
		.protocol_id = SMB311_PROT_ID,
		.create_rsp_size = SMB311_CREATE_RSP_SIZE,
		.max_trans_size = 4*1024*1024,
		.max_read_size = 4*1024*1024,
	};
	struct ksmbd_conn conn = { .vals = &vals, .dialect = SMB311_PROT_ID };
	unsigned char req[2048] __aligned(8) = {};
	struct kvec vec[12] = {};
	struct ksmbd_work work = { .conn = &conn, .request_buf = req, .iov = vec };
	unsigned int i, offset = 0, rsp = 0;
	struct smb2_hdr *requests[12];

	count++;
	for (i = 0; i < n; i++) {
		struct smb2_hdr *h = (void *)(req + 4 + offset);
		requests[i] = h;
		h->Command = s[i].cmd;
		h->ProtocolId = SMB2_PROTO_NUMBER;
		h->StructureSize = SMB2_HEADER_STRUCTURE_SIZE;
		if (i + 1 < n)
			h->NextCommand = cpu_to_le32(ALIGN(s[i].req_len,8));
		if (i)
			h->Flags = SMB2_FLAGS_RELATED_OPERATIONS;
		if (h->Command == SMB2_READ) {
			struct smb2_read_req *r = (void *)h;
			r->Length = cpu_to_le32(s[i].external_bytes);
		}
		if (h->Command == SMB2_QUERY_INFO) {
			struct smb2_query_info_req *q = (void *)h;
			q->InfoType = s[i].cl ? SMB2_O_INFO_FILE : SMB2_O_INFO_SECURITY;
			q->FileInfoClass = s[i].cl;
			q->OutputBufferLength = cpu_to_le32(s[i].requested ?: s[i].external_bytes);
			if (!s[i].cl)
				q->AdditionalInformation = cpu_to_le32(OWNER_SECINFO | GROUP_SECINFO | DACL_SECINFO);
		}
		if (h->Command == SMB2_IOCTL) {
			struct smb2_ioctl_req *io = (void *)h;
			io->CtlCode = cpu_to_le32(s[i].cl);
			io->MaxOutputResponse = cpu_to_le32(s[i].requested);
		}
		offset += ALIGN(s[i].req_len, 8);
	}
	*(__be32 *)req = cpu_to_be32(offset);
	CHECK(smb2_allocate_rsp_buf(&work) == 0);
	work.response_buf = calloc(1, recorded_size);
	CHECK(work.response_buf != NULL);
	for (i = 0; i < n; i++) {
		struct smb2_hdr *h = ksmbd_resp_buf_next(&work);
		unsigned int wire_bytes = s[i].inline_bytes + s[i].external_bytes;
		bool has_next = i + 1 < n;

		CHECK(ksmbd_req_buf_next(&work) == requests[i]);
		CHECK(work.next_smb2_rsp_hdr_off == rsp);
		CHECK(4 + rsp + s[i].inline_bytes <= work.response_sz);
		if (!s[i].external_bytes)
			CHECK(4 + rsp + ALIGN(s[i].inline_bytes,8) <= recorded_size);
		h->Command = s[i].cmd;
		vec[++work.iov_idx] = (struct kvec){h, s[i].inline_bytes};
		if (s[i].external_bytes)
			vec[++work.iov_idx].iov_len = s[i].external_bytes;
		inc_rfc1001_len(work.response_buf, wire_bytes);
		CHECK(is_chained_smb2_message(&work) == has_next);
		CHECK(le32_to_cpu(h->NextCommand) == (has_next ? ALIGN(wire_bytes,8) : 0));
		CHECK(work.curr_smb2_rsp_hdr_off == rsp);
		CHECK(vec[work.iov_idx].iov_len == ALIGN(s[i].external_bytes ?: s[i].inline_bytes,8));
		rsp += ALIGN(wire_bytes,8);
		CHECK(get_rfc1002_len(work.response_buf) == rsp);
	}
	free(work.response_buf);
}
int main(void)
{
	unsigned int i;
	chain(PRE, FLUSH_RSP, POST);
	chain(PRE, DATA(4*1024*1024));
	chain(PRE, DATA(65536), DATA(4*1024*1024));
	chain(PRE, SECURITY(65688), POST);
	chain(PRE, SECURITY(65688), DATA(4*1024*1024));
	chain(PRE, QUERY(FILE_ALL_INFORMATION,8290,8293), REPARSE, QUERY(FILE_FULL_EA_INFORMATION,84,84), POST);
	chain(PRE, QUERY(FILE_ALL_INFORMATION,100,100), FLUSH_RSP, DATA(65536), POST);
	chain(PRE, QUERY(FILE_NORMALIZED_NAME_INFORMATION,1022,1023), POST);
	for (i = 0; i < 16; i++) {
		chain(PRE, QUERY(FILE_ALL_INFORMATION,370+i,370+i), POST);
		chain(PRE, QUERY(FILE_ALL_INFORMATION,1024+i,1024+i), FLUSH_RSP, POST);
		chain(PRE, QUERY(FILE_NORMALIZED_NAME_INFORMATION,370+2*i,371+2*i), POST);
		chain(PRE, QUERY(FILE_NORMALIZED_NAME_INFORMATION,1024+2*i,1024+2*i), DATA(4*1024*1024));
		chain(PRE, DATA(360+i), POST);
		chain(PRE, DATA(65536+i));
		chain(PRE, DATA(65536+i), FLUSH_RSP, POST);
		chain(PRE, SECURITY(368+4*i), POST);
		chain(PRE, SECURITY(4096+4*i));
		chain(PRE, SECURITY(4096+4*i), DATA(4*1024*1024));
		chain(PRE, DATA(65536+i), SECURITY(4096+4*i), POST);
	}
	printf("%d chains checked\n", count);
	return 0;
}
