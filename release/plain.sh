#!/bin/sh
# Takes `uq mcp` out of the source. Windows and WebAssembly have no fork, and no way to open a folder without following links.
set -eu
cd "$(dirname "$0")/.."
rm -r src/mcp
cp release/plain.blood src/start.blood
grep -v '^  uq mcp ' src/help.blood > help.tmp
mv help.tmp src/help.blood
