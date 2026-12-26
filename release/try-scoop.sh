#!/bin/sh
# Installs with Scoop from dist/ and removes it again, in Git Bash on Windows: try-scoop.sh
set -eu
cd "$(dirname "$0")/.."
temp=$(mktemp -d)
(cd dist && sha256sum uq_windows_amd64.zip) > "$temp/checksums.txt"
python3 -m http.server 8765 --bind 127.0.0.1 --directory dist > /dev/null 2>&1 &
server=$!
trap 'kill $server' EXIT
release/scoop.sh 0.0.0 "$temp/checksums.txt" | sed 's#https://github.com/.*/\(uq_[a-z0-9_]*\.zip\)#http://127.0.0.1:8765/\1#' > "$temp/uq.json"
cat "$temp/uq.json"
MANIFEST=$(cygpath -w "$temp/uq.json") powershell -NoProfile -ExecutionPolicy Bypass -Command '
    $ErrorActionPreference = "Stop"
    # the server is too busy sometimes
    for ($n = 1; ; $n++) {
        try { Invoke-WebRequest -UseBasicParsing get.scoop.sh -OutFile install.ps1; break }
        catch { if ($n -eq 5) { throw }; Start-Sleep 15 }
    }
    ./install.ps1 -RunAsAdmin
    Remove-Item install.ps1
    $env:PATH = "$HOME\scoop\shims;$env:PATH"
    scoop install $env:MANIFEST
    $file = "$HOME\scoop\apps\uq\current\uq.exe"
    if (Get-Item $file -Stream Zone.Identifier -ErrorAction SilentlyContinue) { throw "marked as downloaded, Windows would warn" }
    $got = uq -n "1 + 1"
    if ($got -ne "2") { throw "uq printed $got" }
    scoop uninstall uq
'
