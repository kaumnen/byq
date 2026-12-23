#!/usr/bin/env python3
"""Time a binary and similar tools on 11 MB of yaml: bench.py BINARY

Downloads the tools into .cache, prints the table of the readme."""
import hashlib, io, json, os, platform, shutil, subprocess, sys, tarfile, tempfile, time, urllib.request, zipfile

import fetch

DIR = os.path.join(fetch.CACHE, "bench")
SECONDS = 2  # for each tool and task
FILE = (
    "https://raw.githubusercontent.com/github/rest-api-description/f95a79452bdf3101fda195f9f088f469158c705a"
    "/descriptions/api.github.com/api.github.com.yaml",
    "1bba83d422ffcbe4d0f6402854096cecf907c9cdae38af8e80e01f5e429dc878",
)
JAQ = "https://github.com/01mf02/jaq/releases/download/v3.2.0/jaq-"
GOJQ = "https://github.com/itchyny/gojq/releases/download/v0.12.21/gojq_v0.12.21_"
DASEL = "https://github.com/TomWright/dasel/releases/download/v3.12.1/dasel_"
TOOLS = {
    "darwin_arm64": {
        "jaq": (JAQ + "aarch64-apple-darwin", "646dccce6fc943852310dd457640c4abf3f837b0fb12417cb1240b8f384e7cce"),
        "gojq": (GOJQ + "darwin_arm64.zip", "9b011774ce2593d8248a19047b54b5f400ba3eb36c6d0eab783594d3ce8f2a29"),
        "dasel": (DASEL + "darwin_arm64", "ff8bd90d7020fc265a36fa1db196b9fe2605fe3409c1bcc6e6c7b739f7769970"),
    },
    "linux_amd64": {
        "jaq": (JAQ + "x86_64-unknown-linux-gnu", "6582748a780154f2db96856bf97a075bb38357769d3462c8ab8dfc514cb415e0"),
        "gojq": (GOJQ + "linux_amd64.tar.gz", "065ba52401a5fdc1f3e475ba392c55783c5752a4779c0a1e8359fc94a7b53e5f"),
        "dasel": (DASEL + "linux_amd64", "faa0c23edcd91c400a9ce401a0b2ab0840a969b0c287fef6a79db498e0724001"),
    },
}
# needs jq
PYTHON_YQ = ["yq==4.4.5", "PyYAML==6.0.5", "xmltodict==1.1.1", "tomlkit==0.15.3", "argcomplete==3.9.3"]
NAMES = {
    "jaq": "[jaq](https://github.com/01mf02/jaq) 3.2.0",
    "gojq": "[gojq](https://github.com/itchyny/gojq) 0.12.21",
    "dasel": "[dasel](https://github.com/TomWright/dasel) 3.12.1",
    "yq": f"[yq](https://github.com/mikefarah/yq) {fetch.VERSION}",
    "yq, python": "[yq](https://github.com/kislyuk/yq) 4.4.5, python",
}
READ, CHANGE = ".info.version", '.info.version = "2"'
TASKS = {
    "read a value": {
        "uq": [READ],
        "jaq": ["--from", "yaml", READ],
        "gojq": ["--yaml-input", READ],
        "dasel": ["-i", "yaml", "-o", "json", READ[1:]],
        "yq": [READ],
        "yq, python": [READ],
    },
    "change a value": {
        "uq": [CHANGE],
        "jaq": ["--from", "yaml", "--to", "yaml", CHANGE],
        "gojq": ["--yaml-input", "--yaml-output", CHANGE],
        "dasel": ["-i", "yaml", "-o", "yaml", "--root", CHANGE[1:]],
        "yq": [CHANGE],
        "yq, python": ["-Y", CHANGE],
    },
    "to json": {
        "uq": ["-o", "json", "."],
        "jaq": ["--from", "yaml", "."],
        "gojq": ["--yaml-input", "."],
        "dasel": ["-i", "yaml", "-o", "json"],
        "yq": ["-o", "json", "."],
        "yq, python": ["."],
    },
}


def download(name, url, sha):
    path = os.path.join(DIR, f"{name}-{sha[:12]}")
    if not os.path.exists(path):
        data = urllib.request.urlopen(url, timeout=60).read()
        got = hashlib.sha256(data).hexdigest()
        if got != sha:
            sys.exit(f"{url}: checksum is {got}, expected {sha}")
        if url.endswith(".zip"):
            z = zipfile.ZipFile(io.BytesIO(data))
            data = z.read(next(n for n in z.namelist() if os.path.basename(n) == name))
        elif url.endswith(".tar.gz"):
            t = tarfile.open(fileobj=io.BytesIO(data))
            data = t.extractfile(next(m for m in t if os.path.basename(m.name) == name)).read()
        with open(path + ".tmp", "wb") as f:
            f.write(data)
        os.chmod(path + ".tmp", 0o755)
        os.replace(path + ".tmp", path)
    return path


def python_yq():
    venv = os.path.join(DIR, "venv")
    path = os.path.join(venv, "bin", "yq")
    if not os.path.exists(path):
        subprocess.run([sys.executable, "-m", "venv", "--clear", venv], check=True)
        subprocess.run([os.path.join(venv, "bin", "pip"), "install", "-q", "--disable-pip-version-check", "--no-deps", *PYTHON_YQ], check=True)
    return path


def run(argv, source, out):
    with open(source, "rb") as i, open(out, "wb") as o:
        start = time.perf_counter()
        p = subprocess.run(argv, stdin=i, stdout=o, stderr=subprocess.PIPE)
        took = time.perf_counter() - start
    if p.returncode:
        sys.exit(f"{' '.join(argv)}: exit {p.returncode} {p.stderr.decode(errors='replace')[:500]}")
    return took


def result(task, out, yq):
    if task == "change a value":
        data = subprocess.run([yq, "-o", "json", ".", out], stdout=subprocess.PIPE, check=True).stdout
        return json.loads(data)
    with open(out, "rb") as f:
        data = f.read()
    return data.decode().strip().strip('"') if task == "read a value" else json.loads(data)


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    machine = {"arm64": "arm64", "aarch64": "arm64", "x86_64": "amd64"}.get(platform.machine())
    system = f"{platform.system().lower()}_{machine}"
    if system not in TOOLS:
        sys.exit(f"no downloads for {system}")
    os.makedirs(DIR, exist_ok=True)
    source = download("openapi.yaml", *FILE)
    bins = {"uq": os.path.abspath(sys.argv[1])}
    bins.update((name, download(name, *where)) for name, where in TOOLS[system].items())
    bins["yq"] = fetch.yq()
    if shutil.which("jq"):
        bins["yq, python"] = python_yq()
    else:
        print("no jq, skipping the python yq", file=sys.stderr)

    best, notes = {}, []
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "out")
        for task, args in TASKS.items():
            spent, data = dict.fromkeys(bins, 0), {}
            # one run each in turns, so that a slow moment does not hit only one of them
            while left := [b for b in bins if spent[b] < SECONDS]:
                for b in left:
                    took = run([bins[b], *args[b]], source, out)
                    spent[b] += took
                    best[b, task] = min(took, best.get((b, task), took))
                    if b not in data:
                        data[b] = result(task, out, bins["yq"])
            notes += [(b, task) for b in bins if data[b] != data["yq"]]

    print("| | " + " | ".join(TASKS) + " |\n|---|" + "---:|" * len(TASKS))
    for b in bins:
        times = [best[b, t] for t in TASKS]
        cells = [f"{t * 1000:.0f} ms" if t < 1 else f"{t:.1f} s" for t in times]
        if b == "uq":
            cells = [f"**{c}**" for c in cells]
        print(f"| {NAMES.get(b, '**uq**')} | " + " | ".join(cells) + " |")
    if notes:
        print("\nNot the same data as yq: " + ", ".join(f"{b} ({task})" for b, task in notes))
    sys.exit(any(b == "uq" for b, _ in notes))


if __name__ == "__main__":
    main()
