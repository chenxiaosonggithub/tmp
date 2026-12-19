#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Repeat both halves of round 4, in the original order, with fresh sync markers.
source ./compare.sh "$1" "$2" 0
round=4
testcase=write
for tag in dequeue-wake base; do one_case; done
