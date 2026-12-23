#!/bin/sh
# The GitHub action: installs uq, then runs $UQ_CMD when there is one.
set -eu

fetch() { if command -v curl > /dev/null; then curl -fsSL --retry 3 "$1" -o "$2"; else wget -q "$1" -O "$2"; fi; }
check() { if command -v sha256sum > /dev/null; then sha256sum -c; else shasum -a 256 -c; fi; }

version=$(sed -n 's/.*"uq \([0-9.]*\), works like yq.*/\1/p' "$GITHUB_ACTION_PATH/src/help.blood")
case "$RUNNER_OS-$RUNNER_ARCH" in
    Linux-X64) name=uq_linux_amd64 ;;
    Linux-ARM64) name=uq_linux_arm64 ;;
    macOS-ARM64) name=uq_darwin_arm64 ;;
    *) echo "::error::there is no uq for $RUNNER_OS on $RUNNER_ARCH"; exit 1 ;;
esac

dir="$RUNNER_TEMP/uq-$version"
if [ ! -x "$dir/bin/uq" ]; then
    url="https://github.com/kaumnen/uq/releases/download/v$version"
    mkdir -p "$dir/bin"
    fetch "$url/$name" "$dir/$name"
    fetch "$url/checksums.txt" "$dir/checksums.txt"
    (cd "$dir" && grep " $name\$" checksums.txt | check)
    chmod +x "$dir/$name"
    mv "$dir/$name" "$dir/bin/uq"
fi
mkdir -p "$dir/yq"
ln -sf ../bin/uq "$dir/yq/yq"

echo "$dir/bin" >> "$GITHUB_PATH"
if [ "$UQ_REPLACE_YQ" = true ]; then echo "$dir/yq" >> "$GITHUB_PATH"; fi

if [ -n "$UQ_CMD" ]; then
    export PATH="$dir/yq:$dir/bin:$PATH"
    set +u
    result=$(eval "$UQ_CMD")
    end=$(od -An -N16 -tx1 /dev/urandom | tr -d ' \n')
    { echo "result<<$end"; printf '%s\n' "$result"; echo "$end"; } >> "$GITHUB_OUTPUT"
fi
