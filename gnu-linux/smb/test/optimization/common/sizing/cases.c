// SPDX-License-Identifier: GPL-2.0-only
/* Injected after smb2_allocate_rsp_buf() and its helpers. */
extern int printf(const char *fmt, ...);
struct op {
	__le16 command;
	int len;
	u32 type;
	u32 cls;
	u32 size;
	u32 more;
};
#define OP(id, t) {SMB2_##id, sizeof(struct smb2_##t##_req)}
#define CREATE OP(CREATE, create)
#define CLOSE OP(CLOSE, close)
#define FLUSH OP(FLUSH, flush)
#define WROP OP(WRITE, write)
#define Q(ty, cl, sz) {SMB2_QUERY_INFO, sizeof(struct smb2_query_info_req), ty, cl, sz}
#define FS(cl) Q(SMB2_O_INFO_FILESYSTEM, cl, 16384)
#define FILEQ(cl) Q(SMB2_O_INFO_FILE, cl, 16384)
#define SEC(sz) {SMB2_QUERY_INFO, sizeof(struct smb2_query_info_req), SMB2_O_INFO_SECURITY, 0, sz, OWNER_SECINFO|GROUP_SECINFO|DACL_SECINFO}
#define IO(fn, sz) {SMB2_IOCTL, sizeof(struct smb2_ioctl_req), 0, fn, sz}
#define RDOP(sz) {SMB2_READ, sizeof(struct smb2_read_req), 0, 0, sz}
#define RDMA(sz) {SMB2_READ, sizeof(struct smb2_read_req), 0, 0, sz, SMB2_CHANNEL_RDMA_V1}
#define DIR(sz) {SMB2_QUERY_DIRECTORY, sizeof(struct smb2_query_directory_req), 0, 0, sz}
#define MAX_SIZE (4*1024*1024)
#define FALLBACK 4194756
#define LARGE 4194752
#define run(name, old, new, ...) do { struct op ops[] = {__VA_ARGS__}; test(name, old, new, ops, ARRAY_SIZE(ops)); } while (0)
static void test(const char *name, int expected, int proposed, const struct op *ops, int n)
{
	struct smb_version_values vals = {
		.protocol_id = SMB311_PROT_ID,
		.create_rsp_size = SMB311_CREATE_RSP_SIZE,
		.max_trans_size = MAX_SIZE,
		.max_read_size = MAX_SIZE,
	};
	struct ksmbd_conn conn = { .vals = &vals, .dialect = SMB311_PROT_ID };
	unsigned char reqbuf[2048] __aligned(8) = {};
	struct ksmbd_work work = { .conn = &conn, .request_buf = reqbuf };
	unsigned int off = 0;
	int i, rc;

	for (i = 0; i < n; i++) {
		const struct op *op = &ops[i];
		struct smb2_hdr *h = (void *)(reqbuf + 4 + off);
		unsigned int len = i+1 == n ? op->len : ALIGN(op->len, 8);

		h->Command = op->command;
		h->ProtocolId = SMB2_PROTO_NUMBER;
		h->StructureSize = SMB2_HEADER_STRUCTURE_SIZE;
		if (i+1 < n)
			h->NextCommand = cpu_to_le32(len);
		switch (h->Command) {
		case SMB2_QUERY_INFO: {
			struct smb2_query_info_req *q = (void *)h;
			q->InfoType = op->type;
			q->FileInfoClass = op->cls;
			q->OutputBufferLength = cpu_to_le32(op->size);
			q->AdditionalInformation = cpu_to_le32(op->more);
			break;
		}
		case SMB2_QUERY_DIRECTORY:
			((struct smb2_query_directory_req *)h)->OutputBufferLength = cpu_to_le32(op->size);
			break;
		case SMB2_IOCTL: {
			struct smb2_ioctl_req *io = (void *)h;
			io->CtlCode = cpu_to_le32(op->cls);
			io->MaxOutputResponse = cpu_to_le32(op->size);
			break;
		}
		case SMB2_READ: {
			struct smb2_read_req *r = (void *)h;
			r->Length = cpu_to_le32(op->size);
			r->Channel = cpu_to_le32(op->more);
			break;
		}
		}
		off += len;
	}
	*(__be32 *)reqbuf = cpu_to_be32(off);
	recorded_size = 0;
	rc = smb2_allocate_rsp_buf(&work);
	printf("%s %d %d %d\n", name, rc ? rc : (int)recorded_size, expected, proposed);
}
int main(void)
{
	run("create.fixed.close", 1468, 1468, CREATE, FILEQ(FILE_BASIC_INFORMATION), CLOSE);
	run("create.attribute.close", FALLBACK, 1468, CREATE, FS(FS_ATTRIBUTE_INFORMATION), CLOSE);
	run("create.volume.close", FALLBACK, 1468, CREATE, FS(FS_VOLUME_INFORMATION), CLOSE);
	run("create.alternate.close", FALLBACK, 1468, CREATE, FILEQ(FILE_ALTERNATE_NAME_INFORMATION), CLOSE);
	run("create.normalized.close", FALLBACK, 17476, CREATE, FILEQ(FILE_NORMALIZED_NAME_INFORMATION), CLOSE);
	run("normalized", LARGE, 448, FILEQ(FILE_NORMALIZED_NAME_INFORMATION));
	run("normalized.small", LARGE, 448, Q(SMB2_O_INFO_FILE, FILE_NORMALIZED_NAME_INFORMATION, 7));
	run("create.security16K.close", FALLBACK, 17476, CREATE, SEC(16384), CLOSE);
	run("create.security1K-1.close", FALLBACK, 2116, CREATE, SEC(1023), CLOSE);
	run("create.security96.close", FALLBACK, 1468, CREATE, SEC(96), CLOSE);
	run("create.security4M.close", FALLBACK, 66788, CREATE, SEC(MAX_SIZE), CLOSE);
	run("create.security16K", FALLBACK, 1020, CREATE, SEC(16384));
	run("security", 448, 448, SEC(16384));
	run("create.flush.close", FALLBACK, 1468, CREATE, FLUSH, CLOSE);
	run("create.write.flush.close", FALLBACK, 1916, CREATE, WROP, FLUSH, CLOSE);
	run("flush", 448, 448, FLUSH);
	run("create.reparse.close", 17516, 1468, CREATE, IO(FSCTL_GET_REPARSE_POINT, 16384), CLOSE);
	run("reparse", 16500, 448, IO(FSCTL_GET_REPARSE_POINT, 16384));
	run("snap", 16500, 448, IO(FSCTL_SRV_ENUM_SNAPS, 16384));
	run("snap16", 448, 448, IO(FSCTL_SRV_ENUM_SNAPS, 16));
	run("dfs", LARGE, 448, IO(FSCTL_DFS_GET_REFERRALS, 16384));
	run("dfs.ex", LARGE, 448, IO(FSCTL_DFS_GET_REFERRALS_EX, 16384));
	run("create.dfs.close", FALLBACK, 1468, CREATE, IO(FSCTL_DFS_GET_REFERRALS, 16384), CLOSE);
	run("unsupported-ioctl", LARGE, LARGE, IO(0x00000000, 16384));
	run("create.unknown-ioctl.close", FALLBACK, FALLBACK, CREATE, IO(0x00000000, 16384), CLOSE);
	run("create.unknown-info.close", FALLBACK, 1468, CREATE, Q(255, 0, 16384), CLOSE);
	run("create.unknown-file.close", FALLBACK, 1468, CREATE, FILEQ(255), CLOSE);
	run("create.unknown-fs.close", FALLBACK, 1468, CREATE, FS(255), CLOSE);
	run("create.read4M", FALLBACK, 1020, CREATE, RDOP(MAX_SIZE));
	run("create.read64K", 66188, 1020, CREATE, RDOP(65536));
	run("create.read64K.close", 66636, 66636, CREATE, RDOP(65536), CLOSE);
	run("create.read4M.close", FALLBACK, FALLBACK, CREATE, RDOP(MAX_SIZE), CLOSE);
	run("create.read-RDMA.close", FALLBACK, FALLBACK, CREATE, RDMA(65536), CLOSE);
	run("create.read-oversize.close", FALLBACK, FALLBACK, CREATE, RDOP(MAX_SIZE+1), CLOSE);
	run("create.all.close", 9388, 9388, CREATE, FILEQ(FILE_ALL_INFORMATION), CLOSE);
	run("create.directory.close", 17476, 17476, CREATE, DIR(16384), CLOSE);
	run("create.ea.close", 17476, 17476, CREATE, FILEQ(FILE_FULL_EA_INFORMATION), CLOSE);
	run("create.stream.close", 17476, 17476, CREATE, FILEQ(FILE_STREAM_INFORMATION), CLOSE);
	run("pipe", 16500, 16500, IO(FSCTL_PIPE_TRANSCEIVE, 16384));
	run("ranges", 16500, 16500, IO(FSCTL_QUERY_ALLOCATED_RANGES, 16384));
	run("create.truncated-ioctl", FALLBACK, FALLBACK, CREATE, {SMB2_IOCTL, sizeof(struct smb2_hdr)});
	run("create.truncated-info", FALLBACK, FALLBACK, CREATE, {SMB2_QUERY_INFO, sizeof(struct smb2_hdr)});
	run("create.truncated-read", FALLBACK, FALLBACK, CREATE, {SMB2_READ, sizeof(struct smb2_hdr)});
	run("create.truncated-flush", FALLBACK, FALLBACK, CREATE, {SMB2_FLUSH, sizeof(struct smb2_hdr)});
	run("create.unknown-command", FALLBACK, FALLBACK, CREATE, {cpu_to_le16(0xffff), sizeof(struct smb2_hdr)});
	run("compound-five", FALLBACK, 10284, CREATE, Q(SMB2_O_INFO_FILE,FILE_ALL_INFORMATION,sizeof(struct smb2_file_all_info)+PATH_MAX*2), IO(FSCTL_GET_REPARSE_POINT, 16384), Q(SMB2_O_INFO_FILE,FILE_FULL_EA_INFORMATION,84), CLOSE);
	run("attribute", 448, 448, FS(FS_ATTRIBUTE_INFORMATION));
	run("volume", 448, 448, FS(FS_VOLUME_INFORMATION));
	run("alternate", 448, 448, FILEQ(FILE_ALTERNATE_NAME_INFORMATION));
	run("create.normalized7.close", FALLBACK, 1468, CREATE, Q(SMB2_O_INFO_FILE,FILE_NORMALIZED_NAME_INFORMATION,7), CLOSE);
	run("create.normalized4M.close", FALLBACK, FALLBACK, CREATE, Q(SMB2_O_INFO_FILE,FILE_NORMALIZED_NAME_INFORMATION,MAX_SIZE), CLOSE);
	run("create.security0.close", FALLBACK, 1468, CREATE, SEC(0), CLOSE);
	run("create.security377.close", FALLBACK, 1476, CREATE, SEC(377), CLOSE);
	run("create.security64K.close", FALLBACK, 66628, CREATE, SEC(65536), CLOSE);
	run("create.security4M", FALLBACK, 1020, CREATE, SEC(MAX_SIZE));
	run("read4M", 448, 448, RDOP(MAX_SIZE));
	run("create.read1", 1020, 1020, CREATE, RDOP(1));
	run("create.read1001", 1660, 1020, CREATE, RDOP(1001));
	run("create.read1001.close", 2108, 2108, CREATE, RDOP(1001), CLOSE);
	run("create.read64K.read4M", FALLBACK, 66636, CREATE, RDOP(65536), RDOP(MAX_SIZE));
	run("create.read64K.flush.close", FALLBACK, 67084, CREATE, RDOP(65536), FLUSH, CLOSE);
	run("create.security16K.read4M", FALLBACK, 17476, CREATE, SEC(16384), RDOP(MAX_SIZE));
	run("create.security16K.flush.close", FALLBACK, 17924, CREATE, SEC(16384), FLUSH, CLOSE);
	run("reparse4M", 4194420, 448, IO(FSCTL_GET_REPARSE_POINT, MAX_SIZE));
	run("truncated-ioctl", LARGE, LARGE, {SMB2_IOCTL, sizeof(struct smb2_hdr)});
	run("truncated-info", -EINVAL, -EINVAL, {SMB2_QUERY_INFO, sizeof(struct smb2_hdr)});
	run("short-info", LARGE, LARGE, {SMB2_QUERY_INFO, sizeof(struct smb2_query_info_req)-1});
	run("create.short-read", FALLBACK, FALLBACK, CREATE, {SMB2_READ, sizeof(struct smb2_read_req)-1});
	run("create.short-flush", FALLBACK, FALLBACK, CREATE, {SMB2_FLUSH, sizeof(struct smb2_flush_req)-1});
	run("create.short-info", FALLBACK, FALLBACK, CREATE, {SMB2_QUERY_INFO, sizeof(struct smb2_query_info_req)-1});
	run("create.short-ioctl", FALLBACK, FALLBACK, CREATE, {SMB2_IOCTL, sizeof(struct smb2_ioctl_req)-1});
	run("create.short-close", FALLBACK, FALLBACK, CREATE, {SMB2_CLOSE, sizeof(struct smb2_close_req)-1});
	run("compound-five-small", FALLBACK, 2244, CLOSE, CLOSE, CLOSE, CLOSE, CLOSE);
	run("compound-six", FALLBACK, FALLBACK, CLOSE, CLOSE, CLOSE, CLOSE, CLOSE, CLOSE);
	run("create.lock.close", FALLBACK, 1468, CREATE, OP(LOCK,lock), CLOSE);
	run("echo.echo", FALLBACK, 900, OP(ECHO,echo), OP(ECHO,echo));
	run("tree.connect.create.close", FALLBACK, 1468, OP(TREE_CONNECT,tree_connect), CREATE, CLOSE);
	run("close.tree.disconnect", FALLBACK, 900, CLOSE, OP(TREE_DISCONNECT,tree_disconnect));
	run("tree.disconnect.logoff", FALLBACK, 900, OP(TREE_DISCONNECT,tree_disconnect), OP(LOGOFF,logoff));
	run("close.logoff", FALLBACK, 900, CLOSE, OP(LOGOFF,logoff));
	run("create.short-lock", FALLBACK, FALLBACK, CREATE, {SMB2_LOCK, sizeof(struct smb2_lock_req)-1});
	run("create.short-echo", FALLBACK, FALLBACK, CREATE, {SMB2_ECHO, sizeof(struct smb2_echo_req)-1});
	run("create.short-treeconnect", FALLBACK, FALLBACK, CREATE, {SMB2_TREE_CONNECT, sizeof(struct smb2_tree_connect_req)-1});
	run("create.short-treedisconnect", FALLBACK, FALLBACK, CREATE, {SMB2_TREE_DISCONNECT, sizeof(struct smb2_tree_disconnect_req)-1});
	run("close.short-logoff", FALLBACK, FALLBACK, CLOSE, {SMB2_LOGOFF, sizeof(struct smb2_logoff_req)-1});
	run("resiliency", LARGE, 448, IO(FSCTL_LMR_REQUEST_RESILIENCY,0));
	run("set-reparse", LARGE, 448, IO(FSCTL_SET_REPARSE_POINT,0));
	run("set-integrity", LARGE, 448, IO(FSCTL_SET_INTEGRITY_INFORMATION,0));
	run("pipe-wait", LARGE, 448, IO(FSCTL_PIPE_WAIT,0));
	run("create.resiliency.close", FALLBACK, 1468, CREATE, IO(FSCTL_LMR_REQUEST_RESILIENCY,MAX_SIZE), CLOSE);
	run("create.set-reparse.close", FALLBACK, 1468, CREATE, IO(FSCTL_SET_REPARSE_POINT,MAX_SIZE), CLOSE);
	run("create.set-integrity.close", FALLBACK, 1468, CREATE, IO(FSCTL_SET_INTEGRITY_INFORMATION,MAX_SIZE), CLOSE);
	run("create.pipe-wait.close", FALLBACK, 1468, CREATE, IO(FSCTL_PIPE_WAIT,MAX_SIZE), CLOSE);
	run("create.owner4M.close", FALLBACK, 1468, CREATE, {SMB2_QUERY_INFO, sizeof(struct smb2_query_info_req),SMB2_O_INFO_SECURITY,0,MAX_SIZE,OWNER_SECINFO}, CLOSE);
	run("create.group64K.close", FALLBACK, 1468, CREATE, {SMB2_QUERY_INFO, sizeof(struct smb2_query_info_req),SMB2_O_INFO_SECURITY,0,65536,GROUP_SECINFO}, CLOSE);
	run("create.security80K.close", FALLBACK, 66788, CREATE, SEC(81920), CLOSE);
	run("create.security65691.close", FALLBACK, 66788, CREATE, SEC(65691), CLOSE);
	run("create.security65688.close", FALLBACK, 66780, CREATE, SEC(65688), CLOSE);
	run("create.all0.close", 9388, 1468, CREATE, Q(SMB2_O_INFO_FILE,FILE_ALL_INFORMATION,0), CLOSE);
	run("create.all100.close", 9388, 1468, CREATE, Q(SMB2_O_INFO_FILE,FILE_ALL_INFORMATION,100), CLOSE);
	run("create.all256.close", 9388, 1468, CREATE, Q(SMB2_O_INFO_FILE,FILE_ALL_INFORMATION,256), CLOSE);
	run("create.all376.close", 9388, 1468, CREATE, Q(SMB2_O_INFO_FILE,FILE_ALL_INFORMATION,376), CLOSE);
	run("create.all377.close", 9388, 1476, CREATE, Q(SMB2_O_INFO_FILE,FILE_ALL_INFORMATION,377), CLOSE);
	run("create.all1K.close", 9388, 2116, CREATE, Q(SMB2_O_INFO_FILE,FILE_ALL_INFORMATION,1024), CLOSE);
	run("create.all4K.close", 9388, 5188, CREATE, Q(SMB2_O_INFO_FILE,FILE_ALL_INFORMATION,4096), CLOSE);
	run("create.all4M.close", 9388, 9388, CREATE, Q(SMB2_O_INFO_FILE,FILE_ALL_INFORMATION,MAX_SIZE), CLOSE);
	run("create.all100", 8940, 1020, CREATE, Q(SMB2_O_INFO_FILE,FILE_ALL_INFORMATION,100));
	run("all", 448, 448, FILEQ(FILE_ALL_INFORMATION));
	run("all100", 448, 448, Q(SMB2_O_INFO_FILE,FILE_ALL_INFORMATION,100));
	run("create.read-RDMA", FALLBACK, FALLBACK, CREATE, RDMA(65536));
	run("create.read-oversize", FALLBACK, FALLBACK, CREATE, RDOP(MAX_SIZE+1));
	run("create.oplock.close", FALLBACK, 1468, CREATE, {SMB2_OPLOCK_BREAK, sizeof(struct smb2_oplock_break)}, CLOSE);
	run("create.lease.close", FALLBACK, 1468, CREATE, {SMB2_OPLOCK_BREAK, sizeof(struct smb2_lease_ack)}, CLOSE);
	run("create.short-oplock", FALLBACK, FALLBACK, CREATE, {SMB2_OPLOCK_BREAK, sizeof(struct smb2_oplock_break)-1});
	run("create.all.read4M", FALLBACK, 1468, CREATE, Q(SMB2_O_INFO_FILE,FILE_ALL_INFORMATION,100), RDOP(MAX_SIZE));
	run("create.normalized16K.read4M", FALLBACK, 17476, CREATE, FILEQ(FILE_NORMALIZED_NAME_INFORMATION), RDOP(MAX_SIZE));
	run("create.security64K.read4M", FALLBACK, 66628, CREATE, SEC(65536), RDOP(MAX_SIZE));
	run("create.security64K.all.close", FALLBACK, 67076, CREATE, SEC(65536), Q(SMB2_O_INFO_FILE,FILE_ALL_INFORMATION,100), CLOSE);
	run("create.read4K.sec64K", FALLBACK, 5196, CREATE, RDOP(4096), SEC(65536));
	run("create.read4K.sec64K.close", FALLBACK, 70804, CREATE, RDOP(4096), SEC(65536), CLOSE);
	return 0;
}
