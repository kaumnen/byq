#!/bin/sh
# Prints the licenses of everything byq is made from.
set -eu
cd "$(dirname "$0")/.."
echo "byq is made from parts of other projects. These are their licenses."
echo "The source is at https://github.com/kaumnen/byq"
find src -name 'LICENSE-*' | LC_ALL=C sort | while read -r file; do
    printf '\n\n==== %s ====\n\n' "$file"
    cat "$file"
done
