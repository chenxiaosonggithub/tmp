#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
import sys
from pathlib import Path

def names(case):
    if case == "docs":
        for i in range(20000):
            ext = ("PDF" if i % 200 else "pdf") if i % 100 == 0 else ("jpg", "csv", "xlsx", "txt")[i % 4]
            yield f"project-{i%47:02d}-2026-12-{1+i%28:02d}-report-revision-{i:06d}.{ext}"
    elif case == "short":
        for i in range(8192):
            yield f"{i:05d}." + ("pDf" if i % 32 == 0 else "jpg")
    elif case == "edge":
        yield from [".pdf", "X.PdF", "a", "x.", "report.pdf.old", "book.pdf.pdf",
                    ".hidden.PDF", "发票.PDF", "文件.txt", "数据.文档", "💾.pdf",
                    "my doc.PDF", "abc.pxf", "pdf", "a" * 251 + ".pdf", "a+file[p].pdf"]
        for i in range(200):
            yield f"check.{i}.pdf"
    elif case == "cached":
        for i in range(32768):
            yield f"{i:08d}"

if __name__ == "__main__":
    root = Path("/tmp/s_test")
    assert root.is_dir() and not root.is_symlink()
    for case in ("docs", "short", "edge", "cached"):
        path = root / case
        entries = list(names(case))
        if sys.argv[1] == "create":
            path.mkdir()
            for name in entries:
                (path / name).touch(exist_ok=False)
        assert set(p.name for p in path.iterdir()) == set(entries)
        if sys.argv[1] == "remove":
            for name in entries:
                (path / name).unlink()
            path.rmdir()
        print(sys.argv[1], case, len(entries))
