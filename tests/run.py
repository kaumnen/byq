#!/usr/bin/env python3
"""Compare a binary with the recorded yq results: run.py BINARY [ID_FILTER]"""
import collections, json, os, re, shlex, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
UNSUPPORTED = 3  # uq's exit code for "yq can do this, uq can't yet"


def argv(case):
    flags, expr = shlex.split(case.get("flags") or ""), case.get("expr", "")
    dashes = ["--"] if expr.startswith("-") else []
    if case.get("doc2"):
        return ["ea", *flags, *dashes, expr, "sample.yml", "another.yml"]
    if case.get("doc"):
        return [*flags, *dashes, expr, "sample.yml"]
    return [*flags, "-n", *dashes, expr]


def execute(binary, case, examples, timeout=20):
    # some expressions load ../../examples/...
    with tempfile.TemporaryDirectory() as tmp:
        cwd = os.path.join(tmp, "a", "b")
        os.makedirs(cwd)
        os.symlink(examples, os.path.join(tmp, "examples"))
        for key, name in (("doc", "sample.yml"), ("doc2", "another.yml")):
            if case.get(key):
                with open(os.path.join(cwd, name), "w", encoding="utf-8", newline="") as f:
                    f.write(case[key])
        env = {"PATH": "/usr/bin:/bin", "HOME": tmp, "TZ": "UTC", **(case.get("env") or {})}
        try:
            r = subprocess.run([binary, *argv(case)], cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True,
                               timeout=timeout)
        except subprocess.TimeoutExpired:
            return "timeout", "", ""
        return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")


def alike(want, got, nulls=False):
    """Whether two outputs differ only where uq means to: words like `no` get quotes,
    numbers from json no exponent and all their digits, null has no text in csv and others"""
    def common(s):
        s = re.sub(r"""(["'])(yes|no|on|off)\1""", r"\2", s, flags=re.I)
        s = re.sub(r"\d\.?\d*e[+-]\d+|\d{16,}|\d{7,}\.\d+|0\.0000\d+", lambda m: repr(float(m[0])), s)
        return re.sub(r"""'~'|~|\b(null|Null|NULL)\b|^""$""", "", s, flags=re.M) if nulls else s
    return common(want) == common(got)


def verdict(case, code, stdout):
    if code == UNSUPPORTED:
        return "unsupported"
    if (code, stdout) == (case["exit"], case["stdout"]):
        return "same"
    nulls = re.search("csv|tsv|xml|props|ini|sh", f"{case.get('flags')} {case.get('expr')}")
    return "different on purpose" if code == case["exit"] and alike(case["stdout"], stdout, nulls) else "wrong"


def main():
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    binary = os.path.abspath(sys.argv[1])
    wanted = sys.argv[2] if len(sys.argv) == 3 else ""
    with open(os.path.join(HERE, "cases.jsonl"), encoding="utf-8") as f:
        cases = [c for c in map(json.loads, f) if wanted in c["id"]]
    if not cases:
        sys.exit(f"no case id contains {wanted!r}")
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        results = list(pool.map(lambda c: execute(binary, c, os.path.join(HERE, "examples")), cases))
    count = collections.Counter()
    for case, (code, stdout, stderr) in zip(cases, results):
        kind = verdict(case, code, stdout)
        count[kind] += 1
        if kind == "wrong":
            print(f"{case['id']}: {shlex.join(argv(case))}")
            print(f"  yq   exit {case['exit']} {case['stdout']!r}")
            print(f"  uq  exit {code} {stdout!r} {stderr.strip()[:200]}")
        elif kind == "unsupported" and wanted:
            print(f"{case['id']}: unsupported: {stderr.strip()[:200]}")
    print(f"{count['same']} of {len(cases)} same as yq ({100 * count['same'] / len(cases):.1f}%)")
    print(f"{count['unsupported']} unsupported, {count['wrong']} wrong, {count['different on purpose']} different on purpose")
    sys.exit(1 if count["wrong"] else 0)


if __name__ == "__main__":
    main()
