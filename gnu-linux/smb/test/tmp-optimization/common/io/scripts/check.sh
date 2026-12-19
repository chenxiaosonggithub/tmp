#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Run in the kernel tree with the staged directory as first argument.
set -euo pipefail
export LC_ALL=C
d=$(cd "$(dirname "$0")/.." && pwd)
for p in "$d"/patches/*.patch; do
    git apply --check --whitespace=error-all "$p"
    scripts/checkpatch.pl --strict --no-tree --no-signoff "$p"
done
git apply --check --whitespace=error-all "$d"/patches/*.patch
for tag in base decrypt-in-place inline-aux dequeue-wake; do
    echo "$tag"
    objdump -dr "$1/$tag.ko" | awk '
        /^[0-9a-f]+ </ {fn=$2}
        fn=="<smb3_decrypt_req>:" && /R_X86_64_PLT32.*(memmove|ksmbd_crypt_message)/ { print fn,$0 }
        fn=="<ksmbd_conn_try_dequeue_request>:" && /R_X86_64_PLT32.*__wake_up/ { print fn,$0 }
        fn=="<ksmbd_iov_pin_rsp_read>:" && /R_X86_64_PLT32.*kmalloc/ { print fn,$0 }'
done
