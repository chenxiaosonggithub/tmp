#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run once in a fresh benchmark directory on Ubuntu.
set -euo pipefail
[[ ! -e libsrc && ! -e deps ]] || { echo 'Use a clean directory' >&2; exit 1; }
url=https://archive.ubuntu.com/ubuntu/pool/universe/libs/libsmb2
src=libsmb2_6.2+dfsg.orig.tar.gz
dist=libsmb2_6.2+dfsg-3.debian.tar.xz
dev=libsmb2-dev_6.2+dfsg-3_amd64.deb
mkdir deps
(
    cd deps
    wget -nv "$url/$src" "$url/$dist" "$url/$dev"
    sha256sum -c <<'SUMS'
5fa97ecb099d0cebcf7ba6b0a5e3f84d89eb66aeed7e71111e6dee22699d031b  libsmb2_6.2+dfsg.orig.tar.gz
b525624f9429abcfb6449acf21c1b235d7c28d3ab2063f15874afaddcaaab619  libsmb2_6.2+dfsg-3.debian.tar.xz
2e7f0f4855db7767418bdc24d022b3eac3d9b3c93b1e5984c8f8f235c976dd15  libsmb2-dev_6.2+dfsg-3_amd64.deb
SUMS
    dpkg-deb -x "$dev" .
)
mkdir libsrc
tar -C libsrc --strip-components=1 -xzf "deps/$src"
tar -C libsrc -xf "deps/$dist"
cd libsrc
while read -r name; do
    patch -s -p1 < "debian/patches/$name"
done < debian/patches/series
