#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run the old matcher and the actual selection/predicate from the new tree."""
from pathlib import Path
import subprocess
import tempfile

def extract(path, first, last):
    text = Path(path).read_text()
    begin = text.index(first)
    return text[begin:text.index(last, begin + len(first))]

pdu = "fs/smb/server/smb2pdu.c"
head = """
#include <stdio.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
"""
ctype = extract("include/linux/ctype.h", "#define _U", "#define toupper")
table = extract("lib/ctype.c", "const unsigned char _ctype[]", "EXPORT_SYMBOL")
helper = extract("lib/string.c", "int strncasecmp(", "EXPORT_SYMBOL").replace("strncasecmp", "kernel_strncasecmp")
original = extract("fs/smb/server/misc.c", "int match_pattern(", "\n}\n") + "\n}\n"
selector = extract(pdu, "\tif (srch_ptr[0] == '*'", "\tdir_fp->readdir_data.private")
test = extract(pdu, "\tif (priv->suffix_len)", "\n\td_info->name\t")
test = test.replace("strncasecmp(", "kernel_strncasecmp(")
body = r"""
static bool skip(const char *name, int namlen, char *srch_ptr)
{
    struct state { char *search_pattern; int suffix_len; };
    struct state query_dir_private = { .search_pattern = srch_ptr };
    struct state *priv = &query_dir_private;
    SELECTOR
    TEST
    return false;
}
static long long checks;
static void compare(char *name, int len, char *pat)
{
    bool before = match_pattern(name, len, pat);
    if (before == skip(name, len, pat)) {
        fprintf(stderr, "mismatch %lld, len %d\n", checks, len);
        _Exit(1);
    }
    checks++;
}
static int make_word(char *buf, int code, const char *alphabet)
{
    int n = 0, base = strlen(alphabet);
    while (code) {
        code--;
        buf[n++] = alphabet[code % base];
        code /= base;
    }
    return n;
}
int main(void)
{
    char name[256], pat[258] = "*";
    /* Single-byte case folds and all high-bit bytes, including non-UTF-8. */
    for (int x = 1; x <= 255; x++) {
        for (int y = 1; y <= 255; y++) {
            name[0] = x;
            pat[1] = y;
            compare(name, 1, pat);
        }
    }
    /* All words of lengths 0..5 and suffix expressions of lengths 0..3. */
    for (int x = 0; x < 9331; x++) {
        int len = make_word(name, x, "aAb.\xc2\xe2");
        name[len] = 'X'; /* bounded input without a trailing NUL */
        for (int y = 0; y < 585; y++) {
            int n = make_word(pat + 1, y, "aAb.\xc2\xe2*?");
            pat[1+n] = 0;
            compare(name, len, pat);
        }
    }
    memset(name, 'a', sizeof(name));
    memset(pat+1, 'A', 256);
    for (int len = 256; len > 0; len--) {
        pat[len+1] = 0;
        compare(name, 255, pat);
        pat[len] = 'b';
        compare(name, 255, pat);
    }
    printf("%lld cases, no differences\n", checks);
}
"""
source = "\n".join([head, "#include <stdlib.h>", ctype, table, helper, original,
                    body.replace("SELECTOR", selector).replace("TEST", test)])
with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as tmp:
    for char_type in ("signed", "unsigned"):
        exe = Path(tmp, "verify")
        subprocess.run(["gcc", "-O2", "-std=c11", "-Wall", "-Wextra", "-Werror",
                        "-f" + char_type + "-char", "-x", "c", "-", "-o", str(exe)],
                       text=True, input=source, check=True)
        print(char_type, flush=True)
        subprocess.run([exe], check=True)
