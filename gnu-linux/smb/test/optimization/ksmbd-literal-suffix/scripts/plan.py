#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
from random import Random

def plan(label):
    if label == "smoke":
        for tag in ("suffix", "base"):
            yield "check", 1, tag, 3, 3, 1
        return
    if label in ("pincheck", "pinned", "pinmore"):
        rng = Random(7129 if label == "pinmore" else 311)
        for block in range({"pinned": 8, "pincheck": 1, "pinmore": 16}[label]):
            order = ["suffix", "base"]
            rng.shuffle(order)
            for n in (2*block+1, 2*block+2):
                for tag in order:
                    yield ("ab" if label != "pincheck" else "check"), n, tag, (
                        80 if label != "pincheck" else 3), 0, int(n == 1)
                order.reverse()
        return
    assert label in ("tmpfs", "ext4")
    rng = Random(20261219)
    for block in range(1, (14 if label == "tmpfs" else 6) + 1):
        order = ["suffix", "base"]
        if block > 1:
            rng.shuffle(order)
        for n in (block * 2 - 1, block * 2):
            for tag in order:
                yield "ab", n, tag, 120, 250 if block in (1, 3, 5, 6) else 0, int(n == 1)
            order.reverse()
        if label == "tmpfs" and block in (3, 6, 9, 12):
            k = block // 3
            same = ["base", "repeat"]
            for tag in (same if k % 2 else same[::-1]):
                yield "aa", k, tag, 120, 0, 0

if __name__ == "__main__":
    for label in ("smoke", "tmpfs", "ext4", "pincheck", "pinned", "pinmore"):
        with open(label + ".plan", "w") as f:
            for row in plan(label):
                print(*row, file=f)
