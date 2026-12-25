#!/usr/bin/env python3
"""Check that -i in TOML files changes only what has to change: keep_toml.py BINARY [SECONDS] [SEED] [FILE or FOLDER...]

First the examples below, then random edits. What `-i` wrote needs to have the data that the expression makes, for uq and for
Python, and no comment may get lost, also not when the whole file is printed. Folders are searched for .toml files."""
import collections, json, os, random, re, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from fuzz import mutate
from fuzz_formats import FORMATS
from run import UNSUPPORTED

try:
    import tomllib
except ImportError:  # before 3.11
    tomllib = None

MAIN = """# License

[package]
name    = "x"   # why
version = '1.0'
n = 1_000
authors = [
    # one
    "a", # why a
    "b",

    # c
    # d
    "c",
    # end
]
short = [ 1,2, 3 ]
hang = ["a",
        "b"]
dep = { version="1", features = ["x"] }

# sect

# b own
[deps] # gone
serde = { version = "1" }
a.b = 0xff
a.c = 2

  # list

[[bin]]
name = 'n'

[bin.sub]
x = 1

[[bin]]
name = "m"

[tool.x.y]
z = \"\"\"
a
b\\\\
\"\"\"

[empty]
# foo = 1

[last]
k=1
"""

# where pairs could end up in another table, or keys in another one
MORE = ['x = [{a = 1}, {b = 2}] # c\ny = 2\n[z]\nw = [{a = 1}]\nv = {b.c = 1, b.d = 2}\n[z.y]\n',
        '"*" = ["a"]\nab = 1\n"a?" = 2\n\n[tool.data]\nmy = ["a"]\n"*" = ["b"]\n[["c*".b]]\nc = 1\n[["c*".b]]\n']

LIST = "[t] # t\na = [ # open\n  1, # one\n  # two\n  2, # l2\n  # end\n] # close\n\n# foot\n"

# expression, lines that are replaced, lines that come for them
EXAMPLES = [
    (".", "", ""),
    ('.package.name = "y"', '"x"   # why', '"y"   # why'),
    ('.package.name = "x"', "", ""),
    ('.package.version = "2"', "'1.0'", "'2'"),
    ('.package.version = "it\'s"', "'1.0'", '"it\'s"'),
    (".package.n += 1", "1_000", "1001"),
    ('.package.authors += ["d"]', '    "c",\n', '    "c",\n    "d",\n'),
    ('.package.authors[1] = "z"', '    "b",\n', '    "z",\n'),
    ("del(.package.authors[0])", '    # one\n    "a", # why a\n', ""),
    ("del(.package.authors[1])", '    "b",\n', ""),
    ('.package.authors |= ["0"] + .', '    # one\n', '    "0",\n    # one\n'),
    (".package.short += [4]", "[ 1,2, 3 ]", "[ 1,2, 3, 4 ]"),
    ("del(.package.short[1])", "[ 1,2, 3 ]", "[ 1,3 ]"),
    ("del(.package.short[2])", "[ 1,2, 3 ]", "[ 1,2 ]"),
    ("del(.package.short[])", "[ 1,2, 3 ]", "[]"),
    (".package.short |= reverse", "[ 1,2, 3 ]", "[ 3, 2, 1 ]"),
    ('.package.hang += ["c"]', '        "b"]\n', '        "b",\n        "c"]\n'),
    ("del(.package.hang[0])", '["a",\n        "b"]', '["b"]'),
    ("del(.package.hang[1])", '["a",\n        "b"]', '["a"]'),
    (".package.dep.x = 1", '["x"] }', '["x"], x=1 }'),
    ('.package.dep.features += ["y"]', '["x"]', '["x", "y"]'),
    ("del(.package.dep.version)", '{ version="1", features', "{ features"),
    (".package.new = true", '["x"] }\n', '["x"] }\nnew = true\n'),
    (".package.new.a = 1", '["x"] }\n', '["x"] }\nnew = { a = 1 }\n'),
    ('.deps.tokio = {"version": "2"}', "a.c = 2\n", 'a.c = 2\ntokio = { version = "2" }\n'),
    (".deps.a.d = 3", "a.c = 2\n", "a.c = 2\na.d = 3\n"),
    ("del(.deps.a)", "a.b = 0xff\na.c = 2\n", ""),
    ("del(.deps)", '# b own\n[deps] # gone\nserde = { version = "1" }\na.b = 0xff\na.c = 2\n\n', ""),
    (".x = 1", "[package]\n", "x = 1\n\n[package]\n"),
    (".new.t = 1", "k=1\n", "k=1\n\n[new]\nt = 1\n"),
    ('.bin += [{"name": "z"}]', 'name = "m"\n', 'name = "m"\n\n[[bin]]\nname = "z"\n'),
    ("del(.bin[1])", '[[bin]]\nname = "m"\n\n', ""),
    (".bin[0].k = 1", "name = 'n'\n", "name = 'n'\nk = 1\n"),
    (".bin[0].new.k = 1", "x = 1\n\n[[", "x = 1\n\n[bin.new]\nk = 1\n\n[["),
    (".tool.x.q = 1", "[tool.x.y]\n", "[tool.x]\nq = 1\n\n[tool.x.y]\n"),
    ('.tool.x.y.z |= sub("a", "c")', '"""\na\n', '"""\nc\n'),
    (".empty.z = 1", "# foo = 1\n", "# foo = 1\nz = 1\n"),
    ("del(.empty)", "[empty]\n# foo = 1\n\n", ""),
    ("del(.last)", "\n[last]\nk=1\n", ""),
    ('.last.b = "x"', "k=1\n", 'k=1\nb="x"\n'),
    ('.package.name line_comment = ""', '"x"   # why', '"x"'),
    ('.package.n line_comment = "new"', "1_000\n", "1_000  # new\n"),
    ('.package.n head_comment = "new"', "n = 1_000\n", "# new\nn = 1_000\n"),
    ('.empty head_comment = "new"', "# foo = 1\n", "# new\n"),
    ('.empty head_comment = ""', "# foo = 1\n", ""),
    ('(.package | key) = "project"', "[package]", "[project]"),
    ('(.bin | key) = "lib"', "bin", "lib"),
    ('(.deps.a | key) = "z"', "a.", "z."),
]

# file, expression, result
FILES = [
    ("a = 1\nb = 2", ".b = 3", "a = 1\nb = 3"),
    ("a = 1\nb = 2", ".c = 3", "a = 1\nb = 2\nc = 3"),
    ("a = 1\nb = 2", "del(.b)", "a = 1"),
    ("b   = 1\na = 2", "sort_keys(.)", "a = 2\nb   = 1"),
    ("a = 1\n[b]\nc = 2", ".d.e = 3", "a = 1\n[b]\nc = 2\n[d]\ne = 3"),
    ("\ufeffa=1\nb=2\n", ".b = 3", "\ufeffa=1\nb=3\n"),
    ("\ufeff[a]\nb=2\n", ".c = 3", "\ufeffc=3\n\n[a]\nb=2\n"),
    ("a     = 1\nlong  = 2\n", ".b = 3", "a     = 1\nlong  = 2\nb     = 3\n"),
    ("a    = 1\nlong = 2\n", ".b = 3 | .longer = 4", "a    = 1\nlong = 2\nb    = 3\nlonger = 4\n"),
    ("[a]\n\tb = 1\n\t[a.c]\n\t\td = 1\n", ".a.c.e = 2 | .a.f.g = 3", "[a]\n\tb = 1\n\t[a.c]\n\t\td = 1\n\t\te = 2\n\t[a.f]\n\t\tg = 3\n"),
    ("[a]\nx = 1\n\n# for b\n[b]\ny = 1\n", ".a.z = 2", "[a]\nx = 1\nz = 2\n\n# for b\n[b]\ny = 1\n"),
    ("[a]\nx = 1\n\n# for b\n[b]\ny = 1\n", ".a.z.q = 2", "[a]\nx = 1\n\n[a.z]\nq = 2\n\n# for b\n[b]\ny = 1\n"),
    ("[a]\nx = 1\n\n# for b\n[b]\ny = 1\n", "del(.b)", "[a]\nx = 1\n"),
    ("[a]\nx = 1\n\n# for b\n[b]\ny = 1\n", "del(.a.x)", "[a]\n\n# for b\n[b]\ny = 1\n"),
    ("[a]\nx = 1\n\ny = 2\n\nz = 3\n", "del(.a.y)", "[a]\nx = 1\n\nz = 3\n"),
    ("a = [\n]\n", '.a += ["x"]', 'a = [\n  "x",\n]\n'),
    ("a = [\n    # 'y',\n]\n", '.a += ["x"]', "a = [\n    # 'y',\n    \"x\",\n]\n"),
    ("a = []\nb = {}\n", '.a += [1, 2] | .b.c = 1', "a = [1, 2]\nb = { c = 1 }\n"),
    ("a = [\n  'x'\n]\n", '.a += ["y"]', "a = [\n  'x',\n  'y'\n]\n"),
    ("a = [\n  'x', # 1\n  'y' # 2\n]\n", "del(.a[1])", "a = [\n  'x' # 1\n]\n"),
    ("a = [\n  1, 2,\n  3, 4,\n]\n", ".a += [5]", "a = [\n  1, 2,\n  3, 4, 5,\n]\n"),
    ("a = [\n  1, 2,\n  3, 4,\n]\n", "del(.a[2,3])", "a = [\n  1, 2,\n]\n"),
    ("a = [\n  1, 2,\n  3, 4,\n]\n", "del(.a[1,2])", "a = [\n  1,\n  4,\n]\n"),
    ('a = [\n  "c", # 3\n  "a", # 1\n  "b" # 2\n]\n', ".a |= sort", 'a = [\n  "a", # 1\n  "b", # 2\n  "c" # 3\n]\n'),
    ("b = 1 # b\n# a\na = 2\n\n[d]\nx = 1\n\n[c]\ny = 1\n", "sort_keys(.)", "# a\na = 2\nb = 1 # b\n\n[c]\ny = 1\n\n[d]\nx = 1\n"),
    ("[b]\nx = 1\n\n[a]\ny = 1\n\n# more\n[b.c]\nz  = 1\n", "sort_keys(.)", "[a]\ny = 1\n\n[b]\nx = 1\n\n# more\n[b.c]\nz  = 1\n"),
    ("[w]\n\n[p]\nv   = 1\ne   = 2\n\n", "sort_keys(..)", "[p]\ne   = 2\nv   = 1\n\n[w]\n"),
    ("a = '''\nx\ny'''\n", '.a = "z\\\\\\ny"', "a = '''\nz\\\ny'''\n"),
    ('a = """x\ny"""\n', '.a |= . + "\\"\\"\\"\\""', 'a = """x\ny""\\"\\""""\n'),
    ('"a b".c = 1\n', '.["a b"].d = 2', '"a b".c = 1\n"a b".d = 2\n'),
    ("a.b = 1\nc = 2\n", "del(.a.b)", "a = {}\nc = 2\n"),
    ("[a.b]\nc = 1\n\n[d]\ne = 1\n", "del(.a.b)", "[a]\n\n[d]\ne = 1\n"),
    ("a.b = 1\nc.d = 2\n", "del(.a.b, .c.d)", "a = {}\nc = {}\n"),
    ("[a]\nb.x = 1\nc = 2\n\n[a.b.d]\ny = 1\n", ".a.b.e = 3 | .a.b.d.y = 2", "[a]\nb.x = 1\nb.e = 3\nc = 2\n\n[a.b.d]\ny = 2\n"),
    ("[a]\nb.x = 1\n\n[a.b.d]\ny = 1\n", ".a.e = 3 | .a.b.d.z = 2", "[a]\nb.x = 1\ne = 3\n\n[a.b.d]\ny = 1\nz = 2\n"),
    ("# only\n", ".a = 1", "# only\na = 1\n"),
    (LIST, '.t.a = [1, 2]', LIST),
    (LIST, '.t.a |= map(. + 1)', LIST.replace("2, #", "3, #").replace("1, #", "2, #")),
    (LIST, '.t.a = [1, 5, 2]', LIST.replace("  # two", "  5,\n  # two")),
    (LIST, '.t.a = [3, 2]', LIST.replace("1, # one", "3,")),
    (LIST, '.t.a = [3, 4]', LIST.replace("1, # one\n  # two\n  2, # l2", "3,\n  4,")),
    (LIST, '.t.a = [2, 1]', LIST.replace("  1, # one\n  # two\n  2, # l2\n", "  # two\n  2, # l2\n  1, # one\n")),
    ("[p]\nb.x = 1 # b\na = 1\n\n[p.q]\nc = 1\n\n[d] # d\ne = 1\n", "sort_keys(..)",
     "[d] # d\ne = 1\n\n[p]\na = 1\nb.x = 1 # b\n\n[p.q]\nc = 1\n"),
    ("[b]\nx = 1\n\n[c] # c\ny = 1\n\n[b.d] # d\nz = 1\n\n[a]\nw = 1\n", "sort_keys(.)",
     "[a]\nw = 1\n\n[b]\nx = 1\n\n[b.d] # d\nz = 1\n\n[c] # c\ny = 1\n"),
    ("[a]\nx = 1\n\n[b] # b\ny = 1\n\n[c]\nz = 1\n\n[a.d]\nw = 1\n", '.b = [{"k": 1}]',
     "[a]\nx = 1\n\n[[b]]\nk = 1\n\n[c]\nz = 1\n\n[a.d]\nw = 1\n"),
    ("[a] # a\nx = 1\n\n[a.b]\ny = 1", ".a.b = []", "[a] # a\nx = 1\nb = []"),
    ("[l]\nu.v = 1 # v\nt.i = 1 # i\n\n[l.t.b] # b\nz = 1\ny = 2\n", "sort_keys(..)", "[l]\nt.i = 1 # i\nu.v = 1 # v\n\n[l.t.b] # b\ny = 2\nz = 1\n"),
    ("[a] # a\nx = 1\n\n[b]\ny = 1\n\n[a.c]\nz = 1\n", ".b.y = 2 | sort_keys(..)", "[a] # a\nx = 1\n\n[b]\ny = 2\n\n[a.c]\nz = 1\n"),
    ("[a] # 1\nx = 1\n[a] # 2\ny = 1\n", ".", "[a] # 1\nx = 1\n[a] # 2\ny = 1\n"),
    ("a = { c = [\n  1, # one\n], b = 2 } # a\n", "sort_keys(..)", "a = { b = 2, c = [\n  1, # one\n] } # a\n"),
    ("[a]\n# in a\n[b]\nx = 1\n", '.b head_comment = "new"', "[a]\n# in a\n# new\n[b]\nx = 1\n"),
    ("[a] # h\n# in a\n[b]\nx  = 1\n", '.a head_comment = "new"', "[a] # h\n# new\n[b]\nx  = 1\n"),
    ("y  = 1\n# up\n[a] # h\n# in a\n[b] # i\nx  = 1\n", '.a head_comment = "new"', "y  = 1\n# new\n[a] # h\n[b] # i\nx  = 1\n"),
    ("y  = 1\n# up\n[a] # h\n# in a\n", '.a head_comment = ""', "y  = 1\n[a] # h\n"),
    ("[[a]]\nx = 1\n\n# second\n[[a]]\nx = 2\n", '.a[1] head_comment = "new"', "[[a]]\nx = 1\n\n# new\n[[a]]\nx = 2\n"),
    ('[p]\nx = ["a"]\n"*" = ["b"]\n\n[q]\ny = 1\n', ".q.y = 2", '[p]\nx = ["a"]\n"*" = ["b"]\n\n[q]\ny = 2\n'),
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
P += [V]
P += {"zz_new": V}
P |= reverse
P |= sort
P |= [V] + .
P |= (to_json | from_json)
P |= map(. + 1)
P |= unique
del(P)
del(P)
del(P)
.zz_new = V
.zz_new.a = V
.zz_new.a.b = V
P line_comment = "new"
P head_comment = "new\\nlines"
P head_comment = ""
(P | key) = "renamed"
P |= sort_keys(.)
sort_keys(.)
sort_keys(..)
(.. | select(tag == "!!int")) += 1
(.. | select(tag == "!!str")) |= . + "z"
del(.. | select(tag == "!!bool"))
... comments = ""
.
""".strip().split("\n")
WORDS = ["1", "2.5", "true", '"x"', '"a  b"', '"# c"', '""', '"it\'s"', '"x\\ny\\n"', "[]", "{}", "[1, 2]", '["p", "q"]', '{"k": "v"}',
         '{"k": {"l": [1, {"m": "n"}]}}', '[{"k": 1}, {"k": 2}]']


FINE = ("right", "whole", "both fail", "not read")


def run(binary, args, cwd=None):
    r = subprocess.run([binary, *args], capture_output=True, cwd=cwd, env={"PATH": "/usr/bin:/bin"}, timeout=60)
    return r.returncode, r.stdout, r.stderr


def edit(uq, expr, text):
    with tempfile.TemporaryDirectory() as cwd:
        path = os.path.join(cwd, "a.toml")
        with open(path, "wb") as f:
            f.write(text)
        code, _, err = run(uq, ["-i", expr, "a.toml"], cwd)
        with open(path, "rb") as f:
            return code, f.read(), err


def examples(uq):
    failed, all_of_them = 0, [(MAIN, expr, MAIN.replace(old, new) if old else MAIN) for expr, old, new in EXAMPLES] + FILES
    for text, expr, want in all_of_them:
        for cr in (False, True):
            a, b = (x.replace("\n", "\r\n").encode() if cr else x.encode() for x in (text, want))
            if cr and "ny" in expr:
                continue  # a line break in the text is not the one of the file
            code, out, err = edit(uq, expr, a)
            if code or out != b:
                failed += 1
                print(f"{expr} on {a!r}\n  want {b!r}\n  got  {out!r} {err.decode()}")
    print(f"{len(all_of_them) * 2 - failed} of {len(all_of_them) * 2} examples are right")
    return failed


def find(names):
    for name in names:
        if os.path.isfile(name):
            yield name
        for folder, _, files in os.walk(name):
            yield from (os.path.join(folder, f) for f in files if f.endswith(".toml") and os.path.isfile(os.path.join(folder, f)))


PARTS = re.compile(rb'"""(?:\\.|[^\\])*?"""+|\'\'\'.*?\'\'\'+|"(?:\\.|[^"\\\n])*"|\'[^\'\n]*\'|(#[^\n]*)', re.S)


def comments(b):
    return collections.Counter(re.sub(rb"\s+", b" ", m[1].lstrip(b"# \t")).strip() for m in PARTS.finditer(b) if m[1])


def python(b):
    """The data as Python reads it, `None` when it can't."""
    if not tomllib:
        return None
    try:
        # no nan equals another one, and Windows line breaks are `\n` for Python
        return tomllib.loads(b.decode().replace("\\r\\n", "\\n"), parse_float=lambda x: str(float(x)))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError, RecursionError):
        return None


def other_layout(rnd, text):
    kind = rnd.random()
    if kind < .15:
        text = re.sub(r"^(?=[\w\"'].*=)", rnd.choice(["  ", "\t"]), text, flags=re.M)
    elif kind < .35:
        text = re.sub(" *= *(?=[^=\n])", rnd.choice(["=", "  =  "]), text)
    elif kind < .45:
        text = text.replace("\n\n", rnd.choice(["\n", "\n\n\n"]))
    elif kind < .6:
        text = text.replace("[ 1,2, 3 ]", rnd.choice(["[\n  1,\n  2,\n  3\n]", "[1,2,3]", "[\n1, 2, # two\n 3 # three\n]", "[1,\n 2,\n 3,]"]))
    if rnd.random() < .1:
        text = text.rstrip("\n")
    return text.replace("\r", "").replace("\n", "\r\n") if rnd.random() < .1 else text


def load(result):
    """An empty file is an empty map."""
    code, out, _ = result
    data = None if code else json.loads(out or b"null")
    return {} if data is None else data


def changed(a, b):
    """How many lines are only in one of both."""
    a, b = (collections.Counter(b" ".join(x.split()) for x in t.splitlines()) for t in (a, b))
    return sum(((a - b) + (b - a)).values())


MARK = "zz_mark   =   "


def marked(rnd, text):
    """Adds a key with odd spaces above or below. They are gone when all of the file was printed again. The comments have to stay."""
    nl = b"\r\n" if b"\r\n" in text else b"\n"
    line = MARK.encode() + b"'m' # zz_note" + nl
    if rnd.random() < .5 and not text.startswith(b"\xef\xbb\xbf"):
        return line + text
    return text + (b"" if text.endswith(b"\n") else nl) + nl + b"[zz_table] # zz_head" + nl + line


def check(uq, seed, text):
    rnd = random.Random(seed)
    if rnd.random() < .7:
        text = marked(rnd, text)
    with tempfile.TemporaryDirectory() as cwd:
        def file(name, data):
            with open(os.path.join(cwd, name), "wb") as f:
                f.write(data)
        file("a.toml", text)
        code, plain, _ = run(uq, [".", "a.toml"], cwd)
        if code:
            return "not read", "", 0, 0
        paths = json.loads(run(uq, ["-o", "json", "[.. | path | select(length > 0)]", "a.toml"], cwd)[1] or b"[]")
        # `*` in an expression is all keys
        path = rnd.choice([x for x in paths if not str(x[-1]).startswith("zz_") and not re.search("[*?]", str(x))] or [["a"]])
        ref = "." + "".join(f"[{x}]" if isinstance(x, int) else "[" + json.dumps(x) + "]" for x in path)
        expr = re.sub(r"\bP\b", lambda _: ref, re.sub(r"\bV\b", lambda _: rnd.choice(WORDS), rnd.choice(EDITS)))
        code, want, _ = run(uq, [expr, "a.toml"], cwd)
        got = edit(uq, expr, text)
        if code or got[0]:
            return ("both fail" if code == got[0] and code in (1, UNSUPPORTED) and got[1] == text else "only one fails"), expr, 0, 0
        if expr == "." and got[1] != text:
            return "changed by `.`", expr, 0, 0
        ours, theirs = changed(text, got[1]), changed(plain, want)
        whole = got[1] == want and (MARK.encode() not in got[1] if MARK.encode() in text else ours > theirs + 5)
        file("want.toml", want)
        file("got.toml", got[1])
        # the data that the expression makes, null is not in the file
        real, plain_data, data = (load(run(uq, ["-o", "json", *args], cwd)) for args in ([expr, "a.toml"], [".", "want.toml"], [".", "got.toml"]))
        if data != real and (data != plain_data or "null" not in json.dumps(real)):
            return "other data as json", expr, 0, 0
        if plain_data != real and "null" not in json.dumps(real):
            return "other data without -i", expr, 0, 0
        if python(text) is not None and python(plain) != python(text):
            return "printed with other data", expr, 0, 0
        if python(text) is not None and python(text) and comments(text) - comments(plain):
            return "printed without some comments", expr, 0, 0
        if not whole:
            a, b = (run(uq, ["-o", "yaml", '... comments = "" | sort_keys(..)', name], cwd)[:2] for name in ("want.toml", "got.toml"))
            if a != b:
                return "other data as yaml", expr, 0, 0
        a, b = python(want), python(got[1])
        if python(text) is not None and a != b:
            return "other data for Python", expr, 0, 0
        after, printed, before = comments(got[1]), comments(want), comments(text)
        if python(text) is not None and not expr.startswith("... comments") and any(x in before and x not in after for x in (b"zz_note", b"zz_head")):
            return "comments of other keys are gone", expr, 0, 0
        if expr.startswith("... comments") and after and not whole:
            return "comments are left", expr, 0, 0
        # behind an item of an array, they go with it
        behind = {re.sub(rb"\s+", b" ", x).strip() for x in re.findall(rb",[ \t]*#+[ \t]*([^\n]*)", text)}
        lost = [x for x in (printed & before) - after if x not in behind]
        missing = [x for x in printed if x not in before and x not in after]
        # tables that become a list both get what was above them
        copied = before if expr.endswith("+ .") else ()
        extra = [x for x in after - before - printed if x not in copied and ('= "new' not in expr or x not in (b"new", b"lines"))]
        if lost or missing or extra:
            return "other comments", expr, 0, 0
        return "whole" if whole else "right", expr, ours, theirs


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    uq = os.path.abspath(sys.argv[1])
    seconds, seed = float(sys.argv[2]) if len(sys.argv) > 2 else 20, int(sys.argv[3]) if len(sys.argv) > 3 else 1
    failed = examples(uq)
    rnd, end = random.Random(seed), time.time() + seconds
    texts, tokens, notes, _ = FORMATS["toml"]
    files = sorted(find(sys.argv[4:]))
    count, lines, shown = collections.Counter(), [0, 0], 0

    def one(job):
        if time.time() > end:
            return job, None
        return job, check(uq, *job)

    def jobs():
        while time.time() < end:
            for _ in range(200):
                if files:
                    with open(rnd.choice(files), "rb") as f:
                        yield rnd.random(), f.read()
                    continue
                text = rnd.choice(texts + [MAIN] * 3 + MORE)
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
                if kind not in FINE:
                    failed += 1
                    if shown < 10:
                        shown += 1
                        print(f"{kind}: {expr} on {text[:1500]!r}")
    print(", ".join(f"{n} {kind}" for kind, n in count.most_common()), f"| {lines[0]} lines changed, {lines[1]} have to")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
