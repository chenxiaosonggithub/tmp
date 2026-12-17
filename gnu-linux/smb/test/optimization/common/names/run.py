#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
from pathlib import Path
import os,re,subprocess,sys
target = sys.argv[1]
stage=Path(__file__).resolve().parent
def src(f):
    return subprocess.check_output(["git", "show", target + ":" + f],text=True)
pdu=src('fs/smb/server/smb2pdu.c')
misc=src('fs/smb/server/misc.c')
uni=src('fs/smb/server/unicode.c')
nls=src('fs/nls/nls_base.c')
work=src('fs/smb/server/ksmbd_work.c')
h=src('fs/smb/common/smb2pdu.h')+'\n'+src('fs/smb/common/fscc.h')+'\n'+src('fs/smb/server/smb2pdu.h')
def func(source,name):
    return re.search(r'^[^/*\s][^;{}\n]*?\b'+name+r'\([^;{}]*\)\n\{.*?^\}\n',source,flags=re.S|re.M)[0]
code=(stage/'prefix.h').read_text()+'\n'
identifiers=set(re.findall(r'\w+',pdu))
for source,pattern in [
 (h, r'(?:SMB2_[A-Z0-9_]+(?:_HE)?|SMB311_PROT_ID|SMB_FIND_FILE_POSIX_INFO|__SMB2_HEADER_STRUCTURE_SIZE|FILE_\w+_INFORMATION(?:_SIZE)?|FS_\w+_INFORMATION)'),
 (src('fs/smb/common/smb2status.h'),r'STATUS_\w+'),
 (src('fs/smb/server/xattr.h'),r'(?:STREAM_PREFIX|XATTR_NAME_STREAM|XATTR_NAME_STREAM_LEN)'),
 (src('fs/smb/common/smbglob.h'), r'MAX_CIFS_SMALL_BUFFER_SIZE'),
 (pdu,r'(?:SMB311_POSIX_QINFO_FIXED_SIZE|KSMBD_COMPOUND_SCAN_LIMIT)')]:
    source=source.replace('\\\n',' ')
    for match in re.finditer(r'^#define\s+('+pattern+r')[ \t]+([^\n]+)',source,flags=re.M):
        val=match[2].split('/*')[0].strip()
        if match[1] in identifiers or match[1].endswith('_HE') or match[1] in ('STREAM_PREFIX','XATTR_NAME_STREAM'):
            code+=f'#define {match[1]} {val}\n'
for struct in ('smb2_hdr smb2_err_rsp smb2_query_info_req smb2_query_info_rsp smb2_file_all_info smb2_file_name_info smb311_posix_qinfo smb2_read_req smb2_read_rsp smb2_create_req smb2_create_rsp smb2_close_req smb2_write_req smb2_ioctl_req smb2_query_directory_req smb2_query_directory_rsp smb2_set_info_req').split():
    code += re.search(r'^struct '+struct+r' \{.*?^\} __packed;',h,flags=re.S|re.M)[0]+'\n'
code+=(stage/'mock.h').read_text()+'\n'
code+=nls[nls.index('struct utf8_table {'):nls.index('EXPORT_SYMBOL(utf8_to_utf32)')]
for source,names in [
    (nls,'put_utf16 utf8s_to_utf16s'),
    (uni,'smb_strtoUTF16 smbConvertToUTF16'),
    (misc,'ksmbd_conv_path_to_windows convert_to_nt_pathname get_nlink'),
    (work,'__ksmbd_iov_pin ksmbd_iov_pin_rsp_read ksmbd_iov_pin_rsp'),
    (pdu, 'smb2_set_err_rsp smb2_current_req_len init_chained_smb2_rsp smb2_compound_has_failed smb2_min_rsp_size is_chained_smb2_message init_smb2_rsp_hdr smb2_query_info_rsp_bound smb2_rsp_bound smb2_compound_rsp_size smb2_allocate_rsp_buf smb2_resp_buf_len buffer_check_err get_file_allocation_stat smb2_encode_query_name get_file_all_info smb2_get_normalized_stream_name get_file_normalized_name_info smb2_get_info_file smb2_query_info')]:
    for name in names.split():
        code+=func(source,name)+'\n'
code+=(stage/'main.c').read_text()+'\n'
(stage/'test.c').write_text(code)
subprocess.run(['cc','-Wall','-Werror','-O1','-fno-omit-frame-pointer','-fno-strict-aliasing','-fshort-wchar','-Wno-pointer-sign','-g','-fsanitize=address,undefined','-no-pie','-o','test','test.c'],cwd=stage,check=True)
subprocess.run(['./test'],cwd=stage,check=True,env={**os.environ,'ASAN_OPTIONS':'detect_leaks=1:abort_on_error=1','UBSAN_OPTIONS':'halt_on_error=1'})
