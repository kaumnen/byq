#!/bin/sh
# Runs the action with the files in dist in place of a published release.
set -eu
cd "$(dirname "$0")/.."
temp=$(mktemp -d)
sum() { if command -v sha256sum > /dev/null; then sha256sum "$@"; else shasum -a 256 "$@"; fi; }
(cd dist && sum uq_*) > "$temp/checksums.txt"
cp dist/uq_* "$temp/"
mkdir "$temp/bin"
printf '#!/bin/sh\n# curl -fsSL --retry 3 URL -o FILE\ncp "%s/${4##*/}" "$6"\n' "$temp" > "$temp/bin/curl"
chmod +x "$temp/bin/curl"
printf 'a: {b: 2}\n' > "$temp/sample.yml"

export RUNNER_TEMP="$temp" GITHUB_ACTION_PATH="$PWD" GITHUB_PATH="$temp/path" GITHUB_OUTPUT="$temp/output"
PATH="$temp/bin:$PATH" UQ_CMD="uq .a.b $temp/sample.yml" sh release/action.sh
grep -qx 2 "$temp/output"
rm -r "$temp"
