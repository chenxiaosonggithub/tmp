#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Expected names for this fixture. '?' is used only on ASCII extensions."""
import fnmatch
import os
from pathlib import Path
import subprocess
import sys

from fixture import names

def cases():
    for pat in ("*.pdf", "*.PdF", "*.p?f", "*.*.pdf", "*.zip", "*", "*.文档",
                "*pdf", "*book.pdf.pdf", "*[p].pdf", "**.pdf", "X.PdF", "*a", "*.",
                "*💾.pdf", "*pdf.old", "*.txt"):
        yield "edge", pat, 1024
    for d, pat in [("short", "*.pdf"), ("mf-bench", "*.pdf"), ("mf-bench", "*.p?f"),
                   ("mf-bench", "*")]:
        yield d, pat, 65536

def validate(log, server=None):
    for index, (d, pat, limit) in enumerate(cases()):
        path = Path(f"{log}-{index}.txt")
        if server:
            with path.open("xb") as f:
                subprocess.run(["./query", server, d, pat, "0", str(limit)],
                               stdout=f, check=True, timeout=25)
        actual = path.read_text(encoding="utf-8").splitlines()
        # Brackets are literal in the ksmbd glob syntax.
        target = pat.lower().replace("[", "[[]")
        expected = [x for x in [".", "..", *names(d)]
                    if fnmatch.fnmatchcase(x.lower(), target)]
        if sorted(actual) != sorted(expected):
            raise ValueError((d, pat, len(actual), len(expected),
                              sorted(set(actual) ^ set(expected))[:6]))
        if server:
            print(d, pat, limit, len(actual), "ok", flush=True)

if __name__ == "__main__":
    validate(sys.argv[1], sys.argv[2])
