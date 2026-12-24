#!/usr/bin/env python3
"""Download the pinned yq release into .cache."""
import hashlib, os, platform, sys, urllib.request

VERSION = "4.55.1"
SHA256 = {
    "darwin_arm64": "62907c8dd0e5b1679716271c7f9b1e21f09678f0a2d3b02cbad27d86b3189c13",
    "linux_amd64": "6e92be74575f4a03255b0aff9f7fcba37071a26c955387d4f62ca21ed4e190e9",
    "linux_arm64": "69d0349df0e6b6bcedc7261d4672c09169505fbbbce277e4a20dcec8ee7580e9",
    "windows_amd64.exe": "a9d709afb70d6ac5dc1a4e710560158c856b62041ca2759aa7fdb2b1f8929878",
}
CACHE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".cache")


def yq():
    arch = {"arm64": "arm64", "aarch64": "arm64", "x86_64": "amd64", "AMD64": "amd64.exe"}[platform.machine()]
    name = f"{platform.system().lower()}_{arch}"
    path = os.path.join(CACHE, f"yq-{VERSION}{'.exe' if os.name == 'nt' else ''}")
    if not os.path.exists(path):
        url = f"https://github.com/mikefarah/yq/releases/download/v{VERSION}/yq_{name}"
        data = urllib.request.urlopen(url, timeout=60).read()
        got = hashlib.sha256(data).hexdigest()
        if got != SHA256[name]:
            sys.exit(f"yq_{name}: checksum is {got}, expected {SHA256[name]}")
        os.makedirs(CACHE, exist_ok=True)
        with open(path + ".tmp", "wb") as f:
            f.write(data)
        os.chmod(path + ".tmp", 0o755)
        os.replace(path + ".tmp", path)
    return path


if __name__ == "__main__":
    print(yq())
