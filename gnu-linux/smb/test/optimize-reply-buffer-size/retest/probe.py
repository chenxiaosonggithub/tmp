#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Send short requests for exactly the rows claimed by one commit."""
import argparse
import json
import os
import subprocess

import early
from cases import MODES, PAIRS
from client import COUNTS, SPECIAL, RESULTS, guest, mounted, workload
from memory import claims
from trace_vm import record, request


def probes(ip, tag, order):
    os.sched_setaffinity(0, {1})
    if order == 6:
        subprocess.run(["python3", "-Bu", "direct.py", ip, tag, "trace"], check=True)
        return
    names = [name for name, *_ in claims(order)]
    for special in (False, True):
        group = [name for name in names if (name in SPECIAL or name not in COUNTS) == special]
        if not group:
            continue
        if special:
            subprocess.run(["bash", "run.sh", ip, tag, "switch"], check=True)
        info = guest(tag, "compound" if special else "cifs")
        for name in group:
            for mode in MODES:
                stem = f"{tag}-{name}-{mode}"
                with mounted(ip, mode, name) as mount:
                    if name in ("seek", "fiemap"):
                        early.setup_ranges()
                    with record(stem):
                        workload(name, 4, probe=True)
                    with (RESULTS / (stem + ".json")).open("x") as out:
                        print(json.dumps(dict(**info, **mount)), file=out)
                print("PASS", stem)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("ip")
    p.add_argument("tag", choices=["target", "parent"])
    p.add_argument("order", type=int, choices=range(1, len(PAIRS) + 1))
    args = p.parse_args()
    try:
        probes(args.ip, args.tag, args.order)
    finally:
        request("finish")
