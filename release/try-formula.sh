#!/bin/sh
# Installs with Homebrew from dist/ and removes it again: try-formula.sh byq.rb
set -eu
cd "$(dirname "$0")/.."
export HOMEBREW_NO_AUTO_UPDATE=1 HOMEBREW_NO_INSTALL_CLEANUP=1
brew tap-new --no-git local/try
sed "s#https://github.com/.*/\(byq_[a-z0-9_]*\.tar\.gz\)#file://$PWD/dist/\1#" "$1" > "$(brew --repository local/try)/Formula/byq.rb"
brew install local/try/byq
brew test local/try/byq
"$(brew --prefix)/opt/byq/libexec/bin/yq" --version
brew uninstall byq
brew untap local/try
