#!/bin/sh
# Prints the Homebrew formula: formula.sh 0.1.0 checksums.txt
set -eu
version=$1 sums=$2
sha() { awk -v f="byq_$1.tar.gz" '$2 == f { print $1; found = 1 } END { exit !found }' "$sums"; }
mac=$(sha darwin_arm64) intel=$(sha linux_amd64) arm=$(sha linux_arm64)
url="https://github.com/kaumnen/byq/releases/download/v$version"
cat <<END
# typed: true
# frozen_string_literal: true

# Made by release/formula.sh in kaumnen/byq.
class Byq < Formula
  desc "Fast drop-in for yq: reads, changes and converts yaml, json, xml and more"
  homepage "https://github.com/kaumnen/byq"
  version "$version"
  license all_of: ["MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "MPL-2.0"]

  on_macos do
    depends_on arch: :arm64
    on_arm do
      url "$url/byq_darwin_arm64.tar.gz"
      sha256 "$mac"
    end
  end

  on_linux do
    on_intel do
      url "$url/byq_linux_amd64.tar.gz"
      sha256 "$intel"
    end
    on_arm do
      url "$url/byq_linux_arm64.tar.gz"
      sha256 "$arm"
    end
  end

  def install
    bin.install "byq"
    prefix.install "LICENSES.txt"
    (libexec/"bin").install_symlink bin/"byq" => "yq"
  end

  def caveats
    <<~EOS
      To have it as yq too, put this in front of your PATH:
        export PATH="#{opt_libexec}/bin:\$PATH"
    EOS
  end

  test do
    assert_equal "2\n", pipe_output("#{bin}/byq .a.b", "a: {b: 2}\n")
  end
end
END
