#!/usr/bin/env python3
"""Compare a binary with the recorded yq results: run.py BINARY [ID_FILTER]"""
import collections, json, os, re, shlex, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
UNSUPPORTED = 3  # uq's exit code for "yq can do this, uq can't yet"
WINDOWS = os.name == "nt"
# Git for Windows has an echo.exe
PATH, ECHO = (os.path.dirname(shutil.which("echo") or ""), "echo") if WINDOWS else ("/usr/bin:/bin", "/bin/echo")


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
        env = {"PATH": PATH, "HOME": tmp, "TZ": "UTC", **(case.get("env") or {})}
        try:
            r = subprocess.run([binary, *argv(case)], cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True,
                               timeout=timeout)
        except subprocess.TimeoutExpired:
            return "timeout", "", ""
        return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")


# formats that have no null
FLAT = "(csv|tsv|xml|props|ini|sh)"


def alike(want, got, about, doc):
    """Whether two outputs differ only where uq means to: text like `no` or `22:22` gets quotes, decimals no exponent,
    numbers from json keep their digits and null has no text in csv and others. `about` has the flags and the expression,
    `doc` the input"""
    def common(s):
        s = re.sub(r"\x1b\[\d*m", "", s)
        s = re.sub(r"""(\\*["'])(yes|no|on|off|=|[-+]?\d[\d_]*(:[0-5]?\d)+(\.[\d_]*)?)\1""", r"\2", s, flags=re.I)
        long = r"\d{7,}" if "json" in about or "e+" in want else r"\d{7,15}(?!\d)"
        return re.sub(rf"\d\.?\d*e[+-]\d+|{long}(\.\d+)?|0\.0000\d+", lambda m: repr(float(m[0])), s)

    def without_null(s):
        return re.sub(r"""\s+|\\n|["'\\]|~|null""", "", common(s), flags=re.I)

    if common(want) == common(got):
        return True
    # `!!null x` has a text too, what comes after a pipe can look at it
    odd = "!!null" in doc or re.search(FLAT + r".*\|[^=]", about)
    return bool(re.search(FLAT, about) and (odd or without_null(want) == without_null(got)))


def verdict(case, code, stdout):
    if code == UNSUPPORTED:
        return "unsupported"
    if (code, stdout) == (case["exit"], case["stdout"]):
        return "same"
    about, doc = f"{case.get('flags')} {case.get('expr')}", f"{case.get('doc')}{case.get('doc2')}"
    return "different on purpose" if code == case["exit"] and alike(case["stdout"], stdout, about, doc) else "wrong"


def main():
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    binary = os.path.abspath(sys.argv[1])
    wanted = sys.argv[2] if len(sys.argv) == 3 else ""
    with open(os.path.join(HERE, "cases.jsonl"), encoding="utf-8") as f:
        cases = [json.loads(line.replace("/bin/echo", ECHO)) for line in f]
    cases = [c for c in cases if wanted in c["id"]]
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
