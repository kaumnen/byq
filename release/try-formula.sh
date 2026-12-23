#!/bin/sh
# Installs with Homebrew from dist/ and removes it again: try-formula.sh uq.rb
set -eu
cd "$(dirname "$0")/.."
export HOMEBREW_NO_AUTO_UPDATE=1 HOMEBREW_NO_INSTALL_CLEANUP=1
brew tap-new --no-git local/try
sed "s#https://github.com/.*/\(uq_[a-z0-9_]*\.tar\.gz\)#file://$PWD/dist/\1#" "$1" > "$(brew --repository local/try)/Formula/uq.rb"
brew install local/try/uq
brew test local/try/uq
"$(brew --prefix)/opt/uq/libexec/bin/yq" --version
brew uninstall uq
brew untap local/try
