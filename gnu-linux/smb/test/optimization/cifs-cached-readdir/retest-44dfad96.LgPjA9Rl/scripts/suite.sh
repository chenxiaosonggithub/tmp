#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
tag=$1
[[ $tag == resume || $tag == base ]]
bash functional.sh "$tag" >"logs/functional-$tag.log" 2>&1
for group in ls direct confirm single dir4; do
    echo "starting $group-$tag"
    bash run.sh "$group-$tag"
    tail -1 "logs/$group-$tag/client.log"
done
bash trace.sh "$tag" >"logs/trace-$tag.log" 2>&1
echo "all $tag tests done"
