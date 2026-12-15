#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
export LC_ALL=C
d=/tmp/s_test/dir-bench
mountpoint -q /tmp/s_test
mkdir "$d"
mkdir "$d"/{small,large}
mkdir "$d"/small/d{0001..2000}
touch "$d"/small/d{0001..2000}/file
touch "$d"/large/f{00001..10000}
sync -f "$d"
find "$d/small" | wc -l
find "$d/large" | wc -l
