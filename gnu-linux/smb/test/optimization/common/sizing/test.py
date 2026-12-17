#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run ksmbd's reply sizing code in userspace using a prepared x86_64 build tree.
Use the unchanged kernel structs, SMB constants, SMB3.1.1 CREATE bound and sizing
functions. Only kvzalloc() is intercepted, to count requested bytes. No SMB
server, module insertion, filesystem traffic or network access is needed.
"""
from pathlib import Path
import argparse, os, shlex, subprocess, tempfile

def git(*args):
    return subprocess.check_output(['git', *args], text=True)

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--base', required=True)
parser.add_argument('--target', default='worktree')
parser.add_argument('--build', required=True, help='path to prepared x86_64 headers')
parser.add_argument('--check', action='store_true', help='check all target sizes against the proposed values')
parser.add_argument('--chains', action='store_true', help='exercise header offsets and padding in the kernel chaining helpers')
opts = parser.parse_args()
root = Path(git('rev-parse', '--show-toplevel').strip())
build = root / opts.build
src_dir = 'fs/smb/server/'
t = Path(__file__).resolve().parent
def read_source(rev, name):
    return (root / src_dir / name).read_text() if rev == 'worktree' else git('show', rev+':'+src_dir+name)

def extract(rev):
    p = read_source(rev, 'smb2pdu.c')
    ops = read_source(rev, 'smb2ops.c')
    prefix = p[:p.index('static void __wbuf(')]
    creates = ops[ops.index('#define SMB2_CREATE_RSP_SIZE'):ops.index('static struct smb_version_values smb21_server_values')]
    start = p.index('static size_t smb2_min_rsp_size(')
    minimum = p[start:p.index('\n}', start)+2]
    start = p.index('#define SMB311_POSIX_QINFO_FIXED_SIZE')
    end = p.index('\n}', p.index('int smb2_allocate_rsp_buf(', start))+2
    stub = """
static size_t recorded_size;
static char dummy;
#undef kvzalloc
#define kvzalloc(sz, flags) (recorded_size = (sz), (void *)&dummy)
"""
    chain = ''
    if opts.chains:
        chain = '#undef pr_err\n#define pr_err(...) do {} while (0)\n#undef ksmbd_debug\n#define ksmbd_debug(...) do {} while (0)\n'
        for function in ['static unsigned int smb2_current_req_len(', 'static bool smb2_get_file_ids(', 'static void init_chained_smb2_rsp(', 'bool is_chained_smb2_message(']:
            pos = p.index(function)
            chain += p[pos:p.index('\n}',pos)+2]+'\n'
    return '\n'.join([prefix, creates, minimum, stub, p[start:end], chain, (t/('chains.c' if opts.chains else 'cases.c')).read_text()])

def run(rev):
    with tempfile.TemporaryDirectory(prefix='ksmbd-sizes-') as tmp:
        cfile = Path(tmp) / 'test.c'
        exe = Path(tmp) / 'test'
        cfile.write_text(extract(rev))
        flags = shlex.split(os.getenv('CC', 'gcc'))+['-nostdinc','-std=gnu11','-fms-extensions','-fno-strict-aliasing','-O2','-D__KERNEL__','-DMODULE','-DCC_USING_FENTRY','-DKBUILD_BASENAME="smb2pdu"','-DKBUILD_MODNAME="ksmbd"','-D__KBUILD_MODNAME=ksmbd']
        for inc in [root/'arch/x86/include', build/'arch/x86/include/generated',root/'include',build/'include',root/'arch/x86/include/uapi',build/'arch/x86/include/generated/uapi',root/'include/uapi',build/'include/generated/uapi',root/src_dir,build/src_dir]:
            flags.append('-I'+str(inc))
        for hdr in ['compiler-version.h','kconfig.h','compiler_types.h']:
            flags.extend(['-include', str(root/'include/linux'/hdr)])
        subprocess.run([*flags, '-o',exe,cfile],check=True)
        if opts.chains:
            print(rev, subprocess.check_output([exe], text=True).strip())
            return
        return {k:tuple(map(int,values)) for k,*values in (line.split() for line in subprocess.check_output([exe],text=True).splitlines())}

before = run(opts.base)
after = run(opts.target)
if opts.chains: raise SystemExit(0)
print(f'Baseline {opts.base}  Target {opts.target}  Allocation requests in bytes (including final padding)')
print(f'{"Case":<33} {"Before":>10} {"After":>10} {"Saved":>10}')
failed = 0
for key, (old,old_exp,new_exp) in before.items():
    new = after[key][0]
    mismatch = old != old_exp or (opts.check and new != new_exp)
    failed += int(mismatch)
    note = f'  expected {old_exp} -> {new_exp}' if mismatch else ''
    print(f'{key:<33} {old:10d} {new:10d} {old-new:10d}{note}')
print(f'{len(before)} cases, {failed} failed. '+('Both columns checked.' if opts.check else 'Only baseline checked. Use --check to assert target sizes too.'))
raise SystemExit(bool(failed))
