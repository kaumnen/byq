#!/bin/sh
# Prints the licenses of everything uq is made from.
set -eu
cd "$(dirname "$0")/.."
echo "uq is made from parts of other projects. These are their licenses."
echo "The source is at https://github.com/kaumnen/uq"
find src -name 'LICENSE-*' | LC_ALL=C sort | while read -r file; do
    printf '\n\n==== %s ====\n\n' "$file"
    cat "$file"
done
