#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Use the per-case link so the work directory gets the selected case.conf.
set -euo pipefail
[[ $# == 1 ]] || { echo 'usage: bash prepare.sh NEW_DIRECTORY' >&2; exit 2; }
src=$(cd "$(dirname "$0")" && pwd -P)
[[ -f $src/case.conf ]] || { echo 'run prepare.sh from set-info or query-info' >&2; exit 2; }
source "$src/case.conf"
mkdir -- "$1"
mkdir -- "$1/results"
cp -L -- "$src"/{case.conf,info.c,client.sh,server.sh,record-build.sh,paired.sh,summarize.py} "$1/"
printf 'Prepared %s (%s vs %s) in %s\n' "$op" "$target" "$parent" "$1"
