#!/bin/sh
# Packs a binary for a release: pack.sh BINARY linux_amd64
set -eu
binary=$1 name=uq_$2 exe=
case $2 in windows_*) exe=.exe ;; esac
cd "$(dirname "$0")/.."
mkdir -p dist/$name
cp "$binary" dist/$name/uq$exe
cp LICENSE dist/$name/
release/licenses.sh > dist/$name/LICENSES.txt
cp "$binary" dist/$name.bin
if [ -n "$exe" ]; then
    # its tar can write zip files
    (cd dist/$name && "$SYSTEMROOT/System32/tar.exe" -acf ../$name.zip uq.exe LICENSE LICENSES.txt)
else
    tar -czf dist/$name.tar.gz -C dist/$name uq LICENSE LICENSES.txt
fi
rm -r dist/$name
mv dist/$name.bin dist/$name$exe
