# SPDX-License-Identifier: GPL-2.0-only
from pathlib import Path
for ver in ['old', 'new']:
 src=Path(ver+'.c').read_text()
 start=src.index('static int collect_sample(')
 end=src.index('/*', start)
 f=src[start:end].replace('collect_sample(', ver+'_collect_sample(')
 start=src.index('len = iov_iter_count(data);', end)
 end=src.index('sample = kv', start)
 g=src[start:end].replace('return ret;', 'return 0;')
 g='static size_t '+ver+'''_capacity(const struct iov_iter *data)
{
 const size_t read_size = SZ_2K, max = SZ_4M;
 size_t len;
 '''+g+'return len;\n}\n'
 Path(ver+'.h').write_text(f+g)
