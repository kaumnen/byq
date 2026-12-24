#!/usr/bin/env python3
"""Run the examples in docs/ and the readme: docs.py BINARY [--write]

```yaml app.yaml   is a file for the examples below it
```sh              is run, the next block without a file name is what it has to print
--write puts what it prints there."""
import difflib, glob, os, re, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLOCK = re.compile(r"^```(\w*)(?: (\S+))?\n(.*?)^```\n", re.M | re.S)


def run(command, cwd, binary):
    env = {"PATH": f"{cwd}/.bin:/usr/bin:/bin", "HOME": cwd, "TZ": "UTC", "LC_ALL": "C.UTF-8"}
    p = subprocess.run(["sh", "-ec", command], cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=20)
    return p.returncode, p.stdout.decode()


def language(command):
    """what GitHub should highlight the output as"""
    last = command.strip().split("\n")[-1]
    names = {"props": "properties", "shell": "ini", "kyaml": "yaml", "base64": "text", "tf": "hcl"}
    if found := re.search(r"-o (\w+)", last):
        return names.get(found[1], found[1])
    if not re.search(r"^(\w+=\S+ )?uq |\| uq |^cat ", last) or "while" in last or "||" in last:
        return "text"
    found = re.search(r"\.(json|xml|toml|ini|csv|tf)$", last)
    return names.get(found[1], found[1]) if found else "yaml"


def page(path, binary, write):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    blocks = [m for m in BLOCK.finditer(text)]
    out, at, ran, bad = [], 0, 0, 0
    with tempfile.TemporaryDirectory() as tmp:
        os.mkdir(f"{tmp}/.bin")
        os.symlink(binary, f"{tmp}/.bin/uq")
        for i, m in enumerate(blocks):
            lang, name, body = m.groups()
            if name:
                os.makedirs(os.path.dirname(f"{tmp}/{name}"), exist_ok=True)
                with open(f"{tmp}/{name}", "w", encoding="utf-8") as f:
                    f.write(body)
            if lang != "sh" or name:
                continue
            ran += 1
            code, got = run(body, tmp, binary)
            got = got if got.endswith("\n") or not got else got + "\n"
            nxt = blocks[i + 1] if i + 1 < len(blocks) else None
            shown = nxt if nxt and text[m.end():nxt.start()] == "\n" and nxt[1] != "sh" and not nxt[2] else None
            want = shown[3] if shown else ""
            if write:
                end = shown.end() if shown else m.end()
                block = f"\n```{language(body)}\n{got}```\n" if got else ""
                out += [text[at:m.end()], block]
                at = end
            if code or (got != want and not write):
                bad += 1
                print(f"{os.path.relpath(path, ROOT)}: {body.strip()}\n  exit {code}")
                print("".join(f"  {l}\n" for l in difflib.unified_diff(want.splitlines(), got.splitlines(), "docs", "uq", lineterm="")))
    if write:
        with open(path, "w", encoding="utf-8") as f:
            f.write("".join(out) + text[at:])
    return ran, bad


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    binary, ran, bad = os.path.abspath(sys.argv[1]), 0, 0
    for path in sorted(glob.glob(f"{ROOT}/docs/*.md")) + [f"{ROOT}/README.md"]:
        r, b = page(path, binary, "--write" in sys.argv)
        ran, bad = ran + r, bad + b
    print(f"{ran} examples, {bad} wrong")
    sys.exit(bad > 0)


if __name__ == "__main__":
    main()
