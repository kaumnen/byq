#!/usr/bin/env python3
"""Check that -i in HCL files changes only what has to change: keep_hcl.py BINARY [SECONDS] [SEED] [FILE or FOLDER...]

First the examples below, then random edits. What `-i` wrote and what is printed without it need to have the same data and
the same comments."""
import collections, json, os, random, re, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
import fetch
from fuzz import mutate
from fuzz_formats import FORMATS
from hcl import comments, find
from run import UNSUPPORTED

MAIN = """# head
module   "a" {
    source="x"   # why
    count   =   1


    /* old */
    tags={ a=1,   b = 2 }
    list = [ 1,2 ,3 ]

    ebs {
        size=1
    }
}


locals { x=1 }
"""

# expression, lines that are replaced, lines that come for them
EXAMPLES = [
    (".", "", ""),
    (".module.a.count = 2", "    count   =   1\n", "    count  = 2\n"),
    (".module.a.count = 1", "", ""),
    (".module.a.tags.c = 3", "    tags={ a=1,   b = 2 }\n", "    tags = { a = 1, b = 2, c = 3 }\n"),
    (".module.a.ebs.new = 3", "        size=1\n", "        size=1\n        new  = 3\n"),
    (".module.a.ebs.new.x = 3", "        size=1\n", "        size=1\n        new = {\n            x = 3\n        }\n"),
    ("del(.module.a.list)", "    list = [ 1,2 ,3 ]\n", ""),
    ("del(.module.a.list[0])", "    list = [ 1,2 ,3 ]\n", "    list = [2, 3]\n"),
    ("del(.module.a.source)", '    source="x"   # why\n', ""),
    (".locals.x = 5", "locals { x=1 }\n", "locals { x = 5 }\n"),
    (".locals.x line_comment = \"hi\"", "locals { x=1 }\n", "locals {\n    x = 1 # hi\n}\n"),
    ('(.module | key) = "mod"', 'module   "a" {\n', 'mod "a" {\n'),
]

# file, expression, result
FILES = [
    ('a {\n  b = 1\n  c = 2\n}\n', ".a.long = 3", 'a {\n  b    = 1\n  c    = 2\n  long = 3\n}\n'),
    ('a {\n  b  = 1\n  c   = 2\n}\n', ".a.long = 3", 'a {\n  b  = 1\n  c   = 2\n  long = 3\n}\n'),
    ('a "b" {\n    c=1\n    d   = "x" # y\n}\n', ".a.b.c = 2", 'a "b" {\n    c = 2\n    d   = "x" # y\n}\n'),
    ('a {\n    b = 1\n    c = 2\n}\n', ".a.long = 3", 'a {\n    b    = 1\n    c    = 2\n    long = 3\n}\n'),
    ("a {\n    b = f({\n        c = 1\n    })\n}\nd {\n    e = 1\n}\n", ".d.e = 2", "a {\n    b = f({\n        c = 1\n    })\n}\nd {\n    e = 2\n}\n"),
    ("a {\n    b = f({\n        c = {\n            d = 1\n        }\n    })\n    e = 1\n}\n", '.a.b = {"c": 1}', "a {\n    b = {\n        c = 1\n    }\n    e = 1\n}\n"),
    ("a = 1\nb=2", ".b = 3", "a = 1\nb = 3"),
    ("a=1\nb=2", ".c = 3", "a=1\nb=2\nc = 3"),
    ("a {\n\tb=1\n\tc=2\n}\n", ".a.d.e = 3", "a {\n\tb=1\n\tc=2\n\td = {\n\t\te = 3\n\t}\n}\n"),
    ('\na=1\n\n\nb "c" {\n}\n\n\nd=2\n', ".d = 3", '\na=1\n\n\nb "c" {\n}\n\n\nd = 3\n'),
    ("a=1\nb = <<EOT\n  x  y\n    z\nEOT\nc=2\n", ".c = 3", "a=1\nb = <<EOT\n  x  y\n    z\nEOT\nc = 3\n"),
    ('a=1\nb = "x  y"\n', '.b = "x y"', 'a=1\nb = "x y"\n'),
    ("a=1\nb = <<EOT\nx  y\nEOT\n", '.b |= sub("  ", " ")', "a=1\nb = <<EOT\nx y\nEOT\n"),
    ("\ufeffa=1\nb=2\n", ".b = 3", "\ufeffa=1\nb = 3\n"),
    ('x { a=1 }\nx "y" { a=2 }\n', ".x[1].y.a = 3", 'x { a=1 }\nx "y" { a = 3 }\n'),
    ("a = {\n    b=1 # x\n    c=2\n    b=3\n}\n", ".a.c = 4", "a = {\n    b=1 # x\n    c = 4\n    b=3\n}\n"),
]

# `P` is a path that is there, `V` a value
EDITS = """
P = V
P = V
P = V
P.zz_new = V
P.zz_new = V
P[0] = V
P += [V]
del(P)
del(P)
del(P)
.zz_new = V
.zz_new.a = V
.zz_new.a.b = V
P line_comment = "new"
(P | key) head_comment = "new\\nlines"
(P | key) = "renamed"
P |= sort_keys(.)
sort_keys(.)
(.. | select(tag == "!!int")) += 1
(.. | select(tag == "!!str")) |= . + "z"
del(.. | select(tag == "!!bool"))
... comments = ""
.
""".strip().split("\n")
WORDS = ["1", "2.5", "true", '"x"', '"a  b"', '"# c"', '""', '"${var.x}"', '"x\\ny\\n"', "[]", "{}", "[1, 2]", '{"k": "v"}', '{"k": {"l": [1, {"m": "n"}]}}']


def run(binary, args, cwd=None):
    r = subprocess.run([binary, *args], capture_output=True, cwd=cwd, env={"PATH": "/usr/bin:/bin"}, timeout=60)
    return r.returncode, r.stdout, r.stderr


def edit(uq, expr, text, flags=()):
    with tempfile.TemporaryDirectory() as cwd:
        path = os.path.join(cwd, "a.tf")
        with open(path, "wb") as f:
            f.write(text)
        code, _, err = run(uq, ["-i", *flags, expr, "a.tf"], cwd)
        with open(path, "rb") as f:
            return code, f.read(), err


def examples(uq):
    failed, all_of_them = 0, [(MAIN, expr, MAIN.replace(old, new) if old else MAIN) for expr, old, new in EXAMPLES] + FILES
    for text, expr, want in all_of_them:
        for cr in (False, True):
            a, b = (x.replace("\n", "\r\n").encode() if cr else x.encode() for x in (text, want))
            code, out, err = edit(uq, expr, a)
            if code or out != b:
                failed += 1
                print(f"{expr} on {a!r}\n  want {b!r}\n  got  {out!r} {err.decode()}")
    print(f"{len(all_of_them) * 2 - failed} of {len(all_of_them) * 2} examples are right")
    return failed


def other_layout(rnd, text):
    kind = rnd.random()
    if kind < .25:
        text = re.sub("^( +)", r"\1\1", text, flags=re.M)
    elif kind < .4:
        text = re.sub("^( +)", lambda m: "\t" * (len(m[1]) // 2), text, flags=re.M)
    elif kind < .6:
        text = re.sub(" *= *(?=[^=>\n])", rnd.choice(["=", "  =  "]), text)
    elif kind < .7:
        text = re.sub("\n\n", "\n\n\n", text)
    if rnd.random() < .1:
        text = text.rstrip("\n")
    return text.replace("\r", "").replace("\n", "\r\n") if rnd.random() < .1 else text


def changed(a, b):
    """How many lines are only in one of both."""
    a, b = (collections.Counter(b" ".join(x.split()) for x in t.splitlines()) for t in (a, b))
    return sum(((a - b) + (b - a)).values())


def check(uq, yq, seed, text):
    rnd = random.Random(seed)
    with tempfile.TemporaryDirectory() as cwd:
        def file(name, data):
            with open(os.path.join(cwd, name), "wb") as f:
                f.write(data)
        file("a.tf", text)
        code, plain, _ = run(uq, [".", "a.tf"], cwd)
        if code:
            return "not read", "", 0, 0
        paths = json.loads(run(uq, ["-o", "json", "[.. | path | select(length > 0)]", "a.tf"], cwd)[1] or b"[]")
        path = rnd.choice(paths) if paths else ["a"]
        ref = "." + "".join(f"[{x}]" if isinstance(x, int) else "[" + json.dumps(x).replace("${", "\\u0024{") + "]" for x in path)
        expr = re.sub(r"\bP\b", lambda _: ref, re.sub(r"\bV\b", lambda _: rnd.choice(WORDS), rnd.choice(EDITS)))
        code, want, _ = run(uq, [expr, "a.tf"], cwd)
        got = edit(uq, expr, text)
        if code or got[0]:
            return ("both fail" if code == got[0] and code in (1, UNSUPPORTED) and got[1] == text else "only one fails"), expr, 0, 0
        file("want.tf", want)
        file("got.tf", got[1])
        # a comment in front of a block gets a line of its own when all is printed, it is for the file then
        glued = re.search(rb"\*/[ \t]*\w", text)
        for flags in (["-o", "json"], *([] if glued else [["-o", "yaml"]])):
            if run(uq, [*flags, ".", "want.tf"], cwd)[:2] != run(uq, [*flags, ".", "got.tf"], cwd)[:2]:
                return "other data", expr, 0, 0
        a, b = (run(yq, ["-p", "hcl", "-o", "json", ".", name], cwd)[:2] for name in ("want.tf", "got.tf"))
        if a != b:
            return "other data for yq", expr, 0, 0
        if comments(want) != comments(got[1]):
            return "other comments", expr, 0, 0
        if expr == "." and got[1] != text:
            return "changed by `.`", expr, 0, 0
        return ("whole" if got[1] == want and plain != text and expr != "." else "right"), expr, changed(text, got[1]), changed(plain, want)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    uq, yq = os.path.abspath(sys.argv[1]), fetch.yq()
    seconds, seed = float(sys.argv[2]) if len(sys.argv) > 2 else 20, int(sys.argv[3]) if len(sys.argv) > 3 else 1
    failed = examples(uq)
    rnd, end = random.Random(seed), time.time() + seconds
    texts, tokens, notes, _ = FORMATS["hcl"]
    files = sorted(find(sys.argv[4:]))
    count, lines, shown = collections.Counter(), [0, 0], 0

    def one(job):
        if time.time() > end:
            return job, None
        return job, check(uq, yq, *job)

    def jobs():
        while time.time() < end:
            for _ in range(200):
                if files:
                    with open(rnd.choice(files), "rb") as f:
                        yield rnd.random(), f.read()
                    continue
                text = rnd.choice(texts + [MAIN])
                if rnd.random() < .4:
                    text = mutate(text, rnd, tokens, notes)
                yield rnd.random(), other_layout(rnd, text).encode()
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        while time.time() < end:
            for (_, text), found in pool.map(one, [job for _, job in zip(range(400), jobs())]):
                if found is None:
                    continue
                kind, expr, ours, theirs = found
                count[kind] += 1
                lines[0] += ours
                lines[1] += theirs
                if kind not in ("right", "whole", "both fail", "not read"):
                    failed += 1
                    if shown < 10:
                        shown += 1
                        print(f"{kind}: {expr} on {text[:600]!r}")
    print(", ".join(f"{n} {kind}" for kind, n in count.most_common()), f"| {lines[0]} lines changed, {lines[1]} have to")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
