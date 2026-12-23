#!/bin/sh
# Packs a binary the way yq names its files: pack.sh BINARY linux_amd64
set -eu
binary=$1 name=byq_$2
cd "$(dirname "$0")/.."
mkdir -p dist/$name
cp "$binary" dist/$name/byq
cp LICENSE dist/$name/
release/licenses.sh > dist/$name/LICENSES.txt
cp "$binary" dist/$name.bin
tar -czf dist/$name.tar.gz -C dist/$name byq LICENSE LICENSES.txt
rm -r dist/$name
mv dist/$name.bin dist/$name
