#!/usr/bin/env python3
"""Read HCL and write it again, the real yq has to see the same in both: hcl.py BINARY [FILE or FOLDER...]

Folders are searched for .tf, .tfvars, .hcl and .nomad files. Without any it makes up its own ones for 30 seconds."""
import collections, os, random, re, sys, time
from concurrent.futures import ThreadPoolExecutor
import fetch
from fuzz import execute, mutate
from fuzz_formats import FORMATS
from run import UNSUPPORTED

ENDINGS = (".tf", ".tfvars", ".hcl", ".nomad")


def find(names):
    for name in names:
        if os.path.isfile(name):
            yield name
        for folder, _, files in os.walk(name):
            yield from (os.path.join(folder, f) for f in files if f.endswith(ENDINGS) and os.path.isfile(os.path.join(folder, f)))


def comments(b):
    return collections.Counter(re.sub(rb"\s+", b" ", x).strip() for x in re.findall(rb"/\*.*?\*/|(?:#|//)[^\n]*", b, re.S))


def check(uq, yq, text):
    code, out, err = execute(uq, ["-p", "hcl", "-o", "hcl", "."], text)
    as_json = ["-p", "hcl", "-o", "json", "."]
    want = execute(yq, as_json, text)
    if b"MarshalJSON" in want[2]:
        return "yq can't"
    if code not in (0, 1, UNSUPPORTED):
        return "crash"
    if code == UNSUPPORTED:
        return "unsupported"
    if want[0] or code:
        return "both fail" if want[0] and code else "only one fails"
    if execute(yq, as_json, out.decode())[:2] != want[:2]:
        return "means something else"
    if comments(text.encode()) != comments(out):
        return "other comments"
    if execute(uq, ["-p", "hcl", "-o", "hcl", "."], out.decode())[1] != out:
        return "changes again"
    return "same bytes" if out == text.encode() else "same"


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    uq, yq = os.path.abspath(sys.argv[1]), fetch.yq()
    count, shown = collections.Counter(), 0
    files = sorted(find(sys.argv[2:]))
    rnd, end = random.Random(1), time.time() + 30
    texts, tokens, notes, _ = FORMATS["hcl"]

    def one(name):
        if name is None:
            return
        try:
            with open(name, encoding="utf-8", newline="") as f:
                text = f.read()
        except UnicodeDecodeError:
            return name, "no utf-8"
        return name, check(uq, yq, text)

    with ThreadPoolExecutor(os.cpu_count()) as pool:
        if sys.argv[2:]:
            found = pool.map(one, files)
        else:
            def made():
                while time.time() < end:
                    docs = [mutate(rnd.choice(texts), rnd, tokens, notes) for _ in range(500)]
                    yield from pool.map(lambda doc: (repr(doc), check(uq, yq, doc)), docs)
            found = made()
        for name, kind in found:
            count[kind] += 1
            if kind not in ("same bytes", "same", "both fail", "unsupported", "yq can't", "no utf-8") and shown < 20:
                shown += 1
                print(f"{kind}: {name}")
    print(", ".join(f"{n} {kind}" for kind, n in count.most_common()))
    sys.exit(1 if shown else 0)


if __name__ == "__main__":
    main()
