#!/bin/sh
# Prints the manifest for Scoop: scoop.sh 0.1.0 checksums.txt
set -eu
version=$1
sum=$(sed -n 's/^\([0-9a-f]*\) [ *]uq_windows_amd64\.zip$/\1/p' "$2")
test -n "$sum"
cat <<END
{
    "version": "$version",
    "description": "Extremely fast processor for YAML, JSON, XML, TOML and more",
    "homepage": "https://uq.kaumnen.com",
    "license": "MIT",
    "architecture": {
        "64bit": {
            "url": "https://github.com/kaumnen/uq/releases/download/v$version/uq_windows_amd64.zip",
            "hash": "$sum"
        }
    },
    "bin": "uq.exe"
}
END
