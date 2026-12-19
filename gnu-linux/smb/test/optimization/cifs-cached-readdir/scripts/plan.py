#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
from random import Random

def plan(label):
    rng = Random(20261221)
    if label == "ls":
        modes = ["ls-1", "ls-4", "lsU-1", "lsU-4", "lsU-8"]
        blocks = 3
    elif label == "direct":
        modes = ["dir32-1", "dir32-4", "mixed-8", "dir1m-4"]
        blocks = 3
    elif label == "confirm":
        rng = Random(20261222)
        modes = ["ls-4", "lsU-4"]
        blocks = 2
    elif label == "single":
        rng = Random(20261223)
        modes = ["ls-1"]
        blocks = 2
    else:
        raise ValueError(label)
    for block in range(blocks):
        versions = ["client-resume", "client-base"]
        if block:
            rng.shuffle(versions)
        for pair in [block*2+1, block*2+2]:
            rng.shuffle(modes)
            for version in versions:
                yield pair, version, *modes
            versions.reverse()

if __name__ == "__main__":
    for label in ("ls", "direct", "confirm", "single"):
        with open(label + ".plan", "w") as f:
            for entry in plan(label):
                print(*entry, file=f)
