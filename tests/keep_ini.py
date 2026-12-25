#!/usr/bin/env python3
"""Check that -i in INI files changes only what has to change: keep_ini.py BINARY [SECONDS] [SEED] [FILE or FOLDER...]

First the examples below, then random edits. What `-i` wrote needs to have the data that the expression makes, for uq and for the
small reader below, and no comment may get lost. Folders are searched for INI files."""
import collections, json, os, random, re, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from fuzz import mutate
from fuzz_formats import FORMATS
from run import UNSUPPORTED

MAIN = """; license

[DEFAULT]
base  = /srv
data  = %(base)s/data

; the db
[db] ; main
host    = localhost   ; only for tests
port    = 5432
; user  = me

# loose

[empty]
; x = 1

[tool:x]
\ta: "x y"
\tb: `k;`    # bq
\tlong: one \\
\t  two

[text]
a = \"\"\"one
 ; two
\"\"\"
none =

[last]
- = a
- = b
k=1

; end
"""

# expression, lines that are replaced, lines that come for them
EXAMPLES = [
    (".", "", ""),
    (".db.port = 5433", "5432", "5433"),
    (".db.port = 5432", "", ""),
    ('.db = {"host": "localhost", "port": 5432}', "", ""),
    ('.db = {"host": "x"}', "localhost   ; only for tests\nport    = 5432\n", "x   ; only for tests\n"),
    ('.db.host = "a;b"', "localhost ", "`a;b` "),
    ('.db.host = "\\"a b\\""', "localhost ", '"a b" '),
    ('.["tool:x"].a = "\'c\'"', '"x y"', "'c'"),
    ('.db.host = "a`b"', "localhost ", "a`b "),
    ('.db.host = " a"', "localhost ", '" a" '),
    ('.db.host = ""', "localhost ", " "),
    (".db.host = null", "localhost ", " "),
    (".db.new = 1", "; user  = me\n", "; user  = me\nnew     = 1\n"),
    (".db.longer_name = 1", "; user  = me\n", "; user  = me\nlonger_name = 1\n"),
    ('.base = "/x"', "= /srv", "= /x"),
    ('.data = "%(base)s/x"', "%(base)s/data", "%(base)s/x"),
    (".new = 1", "/data\n", "/data\nnew   = 1\n"),
    (".empty.z = 1", "; x = 1\n", "; x = 1\nz = 1\n"),
    ('.["tool:x"].c = "it;s"', "\t  two\n", "\t  two\n\tc: `it;s`\n"),
    ('.["tool:x"].b = "z"', "`k;`", "`z`"),
    ('.["tool:x"].a = "z"', '"x y"', '"z"'),
    ('.["tool:x"].long = "z"', "one \\\n\t  two", "z"),
    (".text.none = 1", "none =\n", "none = 1\n"),
    ('.text.a |= sub("two", "2")', "; two", "; 2"),
    ('.last["#2"] = "c"', "- = b", "- = c"),
    ('.last["#3"] = "c"', "k=1\n", "k=1\n`#3`=c\n"),
    ('del(.last["#1"])', "- = a\n", ""),
    ("del(.last)", "[last]\n- = a\n- = b\nk=1\n\n", ""),
    ("del(.db.host)", "host    = localhost   ; only for tests\n", ""),
    ("del(.db.port)", "port    = 5432\n", ""),
    ("del(.db)", "; the db\n[db] ; main\nhost    = localhost   ; only for tests\nport    = 5432\n; user  = me\n\n", ""),
    ("del(.empty)", "[empty]\n; x = 1\n\n", ""),
    ("del(.base, .data)", "base  = /srv\ndata  = %(base)s/data\n", ""),
    (".empty.z = 1 | .empty.long = 2", "; x = 1\n", "; x = 1\nz    = 1\nlong = 2\n"),
    (".new.a = 1", "k=1\n", "k=1\n\n[new]\na=1\n"),
    ('(.db | key) = "database"', "[db]", "[database]"),
    ('(.db.host | key) = "h"', "host    =", "h       ="),
    ('(.db.port | key) = "port_number"', "port    =", "port_number ="),
    ('.db.host line_comment = "new"', "; only for tests", "; new"),
    ('.db.host line_comment = "new;"', "; only for tests", "; new;"),
    ('.db.host line_comment = ""', "   ; only for tests", ""),
    ('.db.port line_comment = "new"', "5432", "5432 ; new"),
    ('.db.port line_comment = "new\\\\"', "port ", "; new\\\nport "),
    ('.db.port line_comment = "a\\nb"', "port ", "; a\n; b\nport "),
    ('.["tool:x"].b line_comment = "`"', "\tb: `k;`    # bq", "\t; `\n\tb: `k;`"),
    ('.db.port head_comment = "new"', "port ", "; new\nport "),
    ('.db line_comment = "new"', "; main", "; new"),
    ('.db line_comment = "[new]"', "[db] ; main", "; [new]\n[db]"),
    ('.db head_comment = "new"', "; the db", "; new"),
    ('(.db | key) head_comment = ""', "; the db\n", ""),
    ('(.empty | key) head_comment = ""', "# loose\n\n", ""),
    ('(.empty | key) foot_comment = ""', "; x = 1\n", ""),
    ('.db.host foot_comment = "new"', "for tests\n", "for tests\n; new\n\n"),
    ('.last foot_comment = "new"', "k=1\n", "k=1\n; new\n"),
    ('.empty foot_comment = "new"', "; x = 1\n", "; new\n"),
    ('. head_comment = "new"', "; license", "; new"),
    ('. foot_comment = "new"', "; end", "; new"),
]

# values that end with `\`
SLASHES = '[a]\nb = "C:\\c\\"\nd = `"e" \\`\nf = g\\ ; h\ni = 1\n'

# file, expression, result
FILES = [
    ("a = 1\nb = 2", ".b = 3", "a = 1\nb = 3"),
    ("a = 1\nb = 2", ".c = 3", "a = 1\nb = 2\nc = 3"),
    ("a = 1\nb = 2", "del(.b)", "a = 1"),
    ("a = 1\nb = 2", "del(.a)", "b = 2"),
    ("a = 1\n[b]\nc = 2", "del(.b)", "a = 1"),
    ("a = 1\n[b]\nc = 2", ".d.e = 3", "a = 1\n[b]\nc = 2\n[d]\ne = 3"),
    ("a = 1\n[b]", ".b.c = 3", "a = 1\n[b]\nc = 3"),
    ("\ufeffa=1\nb=2\n", ".b = 3", "\ufeffa=1\nb=3\n"),
    ("\ufeff[a]\nb=2\n", ".c = 3", "\ufeffc=3\n\n[a]\nb=2\n"),
    ("; top\n[a]\nb=2\n", ".c = 3", "c=3\n\n; top\n[a]\nb=2\n"),
    ("; top\n\n[a]\nb=2\n", ".c = 3", "; top\n\nc=3\n\n[a]\nb=2\n"),
    ("; only\n", ".a = 1", "; only\na = 1\n"),
    ("; only\n", ".a.b = 1", "; only\n\n[a]\nb = 1\n"),
    ("", ".a.b = 1", "[a]\nb = 1\n"),
    ("a=\n", ".a = 1", "a=1\n"),
    ("a = \n", ".a = 1", "a = 1\n"),
    ("a = ; c\n", ".a = 1", "a = 1 ; c\n"),
    ("b=1\na=\n", ".a = 1", "b=1\na=1\n"),
    ("a     = 1\nlong  = 2\n", ".b = 3", "a     = 1\nlong  = 2\nb     = 3\n"),
    ("a    = 1\nlong = 2\n", ".b = 3 | .longer = 4", "a    = 1\nlong = 2\nb    = 3\nlonger = 4\n"),
    ("a = 1\nlong = 2\n", ".b = 3", "a = 1\nlong = 2\nb = 3\n"),
    ('a = "x"\nb = "y"\n', ".c = 3", 'a = "x"\nb = "y"\nc = "3"\n'),
    ("a = 1\n\nb = 2\n", ".c = 3", "a = 1\n\nb = 2\n\nc = 3\n"),
    ("a = 1\n\nb = 2\n\nc = 3\n", "del(.b)", "a = 1\n\nc = 3\n"),
    ("[a]\nx = 1\n\n; for b\n[b]\ny = 1\n", ".a.z = 2", "[a]\nx = 1\nz = 2\n\n; for b\n[b]\ny = 1\n"),
    ("[a]\nx = 1\n\n; for b\n[b]\ny = 1\n", "del(.b)", "[a]\nx = 1\n"),
    ("[a]\nx = 1\n\n; for b\n[b]\ny = 1\n", "del(.a.x)", "[a]\n\n; for b\n[b]\ny = 1\n"),
    ("[a]\nx = 1\n; y = 2\n\n[b]\ny = 1\n", "del(.a.x)", "[a]\n; y = 2\n\n[b]\ny = 1\n"),
    ("[a]\nx = 1\n\n; loose\n\n[b]\ny = 1\n", "del(.b)", "[a]\nx = 1\n\n; loose\n"),
    ("[a]\nx = 1\n\n; loose\n\n[b]\ny = 1\n", "del(.a)", "; loose\n\n[b]\ny = 1\n"),
    ("[b]\ny=1\n\n; a\n[a] ; h\nx=1 ; x\n\n[c]\n", "sort_keys(.)", "; a\n[a] ; h\nx=1 ; x\n\n[b]\ny=1\n\n[c]\n"),
    ("[s]\nb   = 1 ; b\n; a\na = 2\n\n; loose\n\nA=3", "sort_keys(..)", "[s]\nA=3\n; a\na = 2\n\n; loose\n\nb   = 1 ; b"),
    ("b=1\na=2\n[z]\nq=1\n[y]\n; y\n", "sort_keys(..)", "a=2\nb=1\n[y]\n; y\n[z]\nq=1\n"),
    ("z=1\n[DEFAULT]\na=1\n[c]\nx=1\n[b]\nx=1\n", "sort_keys(.) | .b.x = 2", "a=1\n[DEFAULT]\nz=1\n[b]\nx=2\n[c]\nx=1\n"),
    ("[a]\nx = 1 ; one\n[b]\ny = 1\n[a]\nx = 2 ; two\nz = 1\n", ".a.x = 3 | .b.y = 2", "[a]\nx = 1 ; one\n[b]\ny = 2\n[a]\nx = 3 ; two\nz = 1\n"),
    ("[a]\nx = 1 ; one\n[b]\ny = 1\n[a]\nx = 2 ; two\nz = 1\n", "del(.a.x)", "[a]\n[b]\ny = 1\n[a]\nz = 1\n"),
    ("[a]\nx = 1 ; one\n[b]\ny = 1\n[a]\nx = 2 ; two\nz = 1\n", "del(.a)", "[b]\ny = 1\n"),
    ("[a]\nx = 1\n[b]\ny = 1\n[a]\nz = 1\n", ".a.q = 1 | .c.d = 1", "[a]\nx = 1\n[b]\ny = 1\n[a]\nz = 1\nq = 1\n[c]\nd = 1\n"),
    ("[a]\nx = 1\n", '. = {"n": {"m": 1}} + .', "[n]\nm = 1\n\n[a]\nx = 1\n"),
    ("[a]\nx = 1\n", '.a |= {"n": 1} + .', "[a]\nn = 1\nx = 1\n"),
    ("[a]\nx = 1 ; one\n\n[b]\ny = 1 ; two\n", '... comments = ""', "[a]\nx = 1\n\n[b]\ny = 1\n"),
    ("[a] ; one\nx = 1 ; one\n\n; two\n\n[b]\ny = 1 ; two\n\n; end\n", '... comments = ""', "[a]\nx = 1\n\n[b]\ny = 1\n"),
    ("[a]\nx = 1\n; y\n", '.a foot_comment = "new"', "[a]\nx = 1\n; y\n; new\n"),
    ("[a]\nx = 1\n; y\n\n[b]\n", '.a foot_comment = "new"', "[a]\nx = 1\n; y\n; new\n\n[b]\n"),
    ("[a]\nx = 1\n[b]\n", '.a foot_comment = "new"', "[a]\nx = 1\n; new\n\n[b]\n"),
    ("x = 1\n; default\n[DEFAULT]\na = 1\n", '.a head_comment = "new"', "x = 1\n; new\n[DEFAULT]\na = 1\n"),
    ("[b]\nd = 1 ; d\nc = 1\n[a]\n[b]\nd = 2\n", "sort_keys(..)", "[a]\n[b]\nc = 1\nd = 1 ; d\n[b]\nd = 2\n"),
    ("[a]\nx = 1\ny = 1\nx = 2\n", '(.a.x | key) = "z" | .a.y line_comment = "y"', "[a]\nz = 1\ny = 1 ; y\nz = 2\n"),
    ("[a]\nx = 1 ; one\n[b]\ny = 1 ; two\n", '.a.x line_comment = "" | .b = {"y": 2}', "[a]\nx = 1\n[b]\ny = 2 ; two\n"),
    ("[a]\nx = 1 ; one\n", '.a = {"x": 1}', "[a]\nx = 1 ; one\n"),
    ("a = 1 ; one\n", '.a = "1"', "a = 1 ; one\n"),
    ("a = 'x' ; one\n", '.a = "y"', "a = 'y' ; one\n"),
    ("a = 'x' ; one\n", '.a = "it\'s"', "a = it's ; one\n"),
    ("a = x y ; one\n", '.a = "\\"z\\""', 'a = "z" ; one\n'),
    ("a = x ; one `\n", '.a = "y;z"', 'a = """y;z""" ; one `\n'),
    (SLASHES, ".a.i = 2", '[a]\nb = "C:\\c\\"\nd = `"e" \\`\nf = g\\ ; h\ni = 2\n'),
    ('a = "b"\nc = 1\n', '.a = "C:\\\\"', 'a = "C:\\"\nc = 1\n'),
    ("a = b\nc = 1\n", '.a = "C:\\\\"', 'a = "C:\\"\nc = 1\n'),
    ("a = %(b)s\nb = 1\n[c]\nd = %(a)s ; d\n", '.b = 2 | .c.e = 3', "a = %(b)s\nb = 2\n[c]\nd = %(a)s ; d\ne = 3\n"),
    ("  [a]\n  x = 1\n\n  [b]\n  y = 1\n", ".a.z = 1 | .c.d = 1", "  [a]\n  x = 1\n  z = 1\n\n  [b]\n  y = 1\n\n  [c]\n  d = 1\n"),
    ("[a]\nx = 1\n\n\n[b]\ny = 1\n\n", "del(.b)", "[a]\nx = 1\n\n"),
]

# `P` is a path that is there, `V` a value
EDITS = """
P = V
P = V
P = V
P.zz_new = V
P.zz_new = V
.zz_new = V
.zz_new.a = V
.zz_new.a = V
P |= . + "z"
del(P)
del(P)
del(P)
P line_comment = "new"
P line_comment = "new\\nlines"
P head_comment = "new\\nlines"
P head_comment = "new" | P = V
(P | key) head_comment = ""
P line_comment = ""
P foot_comment = "new"
(P | key) = "renamed"
P |= sort_keys(.)
sort_keys(.)
sort_keys(..)
. = {"zz_new": {"a": 1}} + .
with_entries(.)
P = P
with_entries(select(.key != "zz"))
to_entries | from_entries
.. |= .
. * {"zz_new": {"a": V}}
(.. | select(tag == "!!map")) |= with_entries(.)
pick(keys)
P style = "double"
P = V | P = "1"
.zz_new = P
P line_comment |= "new"
P |= sub("a", "b")
(.. | select(tag == "!!str")) |= . + "z"
del(.. | select(. == "1"))
... comments = ""
.
""".strip().split("\n")
WORDS = ["1", "2.5", "true", "null", '"x"', '"a  b"', '"# c"', '"d;e"', '""', '"it\'s"', '"x\\ny"', '" s "', '"q\\"q"', '"`"', '"\\"r\\""',
         '"a=b:c"', '"[t]"', '"C:\\\\d\\\\"', '{"k": "v"}', '{"k": "v", "l": "m;n"}', "{}", "[1]"]

# these change nothing
SAME = ("with_entries(.)", 'with_entries(select(.key != "zz"))', "to_entries | from_entries", ".. |= .",
        '(.. | select(tag == "!!map")) |= with_entries(.)', "pick(keys)")
FINE = ("right", "whole", "both fail", "not read")


def run(binary, args, cwd=None):
    r = subprocess.run([binary, *args], capture_output=True, cwd=cwd, env={"PATH": "/usr/bin:/bin"}, timeout=60)
    return r.returncode, r.stdout, r.stderr


def edit(uq, expr, text):
    with tempfile.TemporaryDirectory() as cwd:
        path = os.path.join(cwd, "a.ini")
        with open(path, "wb") as f:
            f.write(text)
        code, _, err = run(uq, ["-i", expr, "a.ini"], cwd)
        with open(path, "rb") as f:
            return code, f.read(), err


def examples(uq):
    failed, all_of_them = 0, [(MAIN, expr, MAIN.replace(old, new, 1) if old else MAIN) for expr, old, new in EXAMPLES] + FILES
    for text, expr, want in all_of_them:
        for cr in (False, True):
            a, b = (x.replace("\n", "\r\n").encode() if cr else x.encode() for x in (text, want))
            if cr and not text:
                continue
            code, out, err = edit(uq, expr, a)
            if code or out != b:
                failed += 1
                print(f"{expr} on {a!r}\n  want {b!r}\n  got  {out!r} {err.decode()}")
    print("all examples are right" if not failed else f"{failed} examples are wrong")
    return failed


def find(names):
    for name in names:
        if os.path.isfile(name):
            yield name
        for folder, _, files in os.walk(name):
            yield from (os.path.join(folder, f) for f in files if os.path.isfile(os.path.join(folder, f)) and
                        re.search(r"\.(ini|cfg|conf|editorconfig|gitconfig|gitmodules|flake8|coveragerc|pylintrc|desktop|service)$", f))


SPACE = " \t\r\n\v\f\x85\xa0"
Read = collections.namedtuple("Read", "data comments")


def read(b):
    """The sections with the keys and values of each, and all comments. Names in values stay. `None` when it can't be read."""
    lines = re.sub(rb"^(\xef\xbb\xbf|\xfe\xff|\xff\xfe)", b"", b).decode("utf-8", "surrogateescape").split("\n")
    data, comments, at, count = {"": {}}, [], 0, 1
    section = data[""]
    while at < len(lines):
        line = lines[at].strip(SPACE)
        at += 1
        if not line:
            continue
        if line[0] in "#;":
            comments.append(line)
            continue
        if line[0] == "[":
            name, close, rest = line[1:].rpartition("]")
            if not close or not name:
                return None
            section, count = data.setdefault("" if name == "DEFAULT" else name, {}), 1
            comments += re.findall("[#;].*", rest)
            continue
        quote = re.match('"""(?=....)|["`]', line)
        found = re.match(f"{quote[0]}(.*?){quote[0]}[^=:]*[=:]", line) if quote else re.match("([^=:]+)[=:]", line)
        if not found or not found[1].strip(SPACE):
            return None
        key, value = found[1].strip(SPACE), line[found.end():].strip(SPACE)
        if key == "-":
            key, count = f"#{count}", count + 1
        quote = re.match('"""|`', value)
        if quote and (value != '"""' or at < len(lines) or lines[at - 1][-1] in SPACE):
            quote, line, start = quote[0], lines[at - 1], 0
            text = line[line.index(quote, line.index(found[0]) + len(found[0])) + len(quote):]
            while quote not in text[start:]:
                if at == len(lines) or at == len(lines) - 1 and not lines[at]:
                    return None
                start = len(text) + 1
                text += "\n" + lines[at]
                at += 1
            text, _, rest = text.rpartition(quote)
            section[key] = text
            comments += [x.strip(SPACE) for x in re.findall("[#;].*", rest)]
            continue
        if value.endswith("\\"):
            more = value
            while more.endswith("\\"):
                value = value[:-1]
                if at == len(lines):
                    break
                more = lines[at].strip(SPACE)
                value += more
                at += 1
            section[key] = value
            continue
        found = re.search("[#;].*", value)
        if found:
            comments.append(found[0])
            value = value[:found.start()].strip(SPACE)
        if len(value) > 1 and value[0] in "\"'" and value.find(value[0], 1) == len(value) - 1:
            value = value[1:-1]
        section[key] = value
    return Read({k: list(v.items()) for k, v in data.items()}, collections.Counter(plain(x) for x in comments))


def plain(comment):
    return comment[1:].strip(SPACE)


class Pairs(list):
    """a map with keys that can be there twice"""


def in_ini(root):
    """What of the data can be in an INI file."""
    def text(v):
        return "" if v is None else str(v).lower() if isinstance(v, bool) else str(v)
    data = {"": {}}
    for k, v in root:
        if isinstance(v, Pairs):
            section = data.setdefault("" if k == "DEFAULT" else k, {})
            for x, y in v:
                if not isinstance(y, list):
                    section[x] = text(y)
        elif not isinstance(v, list):
            data[""][k] = text(v)
    return {k: list(v.items()) for k, v in data.items()}


def numbered(data):
    """`-` keys get other numbers when one is gone."""
    return [(name, [(re.sub(r"^#\d+$", "#", k), v) for k, v in pairs]) for name, pairs in data.items()]


def unquoted(v):
    """Text with quotes around it is written with only those, they are gone when it is read."""
    return v[1:-1] if re.fullmatch(""""[^"]*"|'[^']*'""", v) else v


def loose(data):
    return [(name, [(k, unquoted(v)) for k, v in pairs]) for name, pairs in numbered(data)]


def other_layout(rnd, text):
    kind = rnd.random()
    if kind < .15:
        text = re.sub(r"^(?=[\w\"'`\[].*)", rnd.choice(["  ", "\t"]), text, flags=re.M)
    elif kind < .35:
        text = re.sub("(?m)^([^=:\n]*?) *([=:]) *(?=[^=\n])", rnd.choice([r"\1\2", r"\1  \2  ", r"\1 = "]), text)
    elif kind < .45:
        text = text.replace("\n\n", rnd.choice(["\n", "\n\n\n"]))
    if rnd.random() < .5:
        # else a new value of a name is in others too
        text = text.replace("%(", "%{")
    if rnd.random() < .1:
        text = text.rstrip("\n")
    return text.replace("\r", "").replace("\n", "\r\n") if rnd.random() < .1 else text


def changed(a, b):
    """How many lines are only in one of both."""
    a, b = (collections.Counter(b" ".join(x.split()) for x in t.splitlines()) for t in (a, b))
    return sum(((a - b) + (b - a)).values())


# keys with odd spaces that are gone when all of the file was printed again, their comments have to stay
MARK = ["; zz_above", "zz_mark   =   'm'   # zz_note", "; zz_below", ""]
MARKS = {"zz_above", "zz_note", "zz_below", "zz_head", "zz_table"}


def marked(rnd, text):
    nl = b"\r\n" if b"\r\n" in text else b"\n"
    lines = nl.join(x.encode() for x in MARK) + nl
    if rnd.random() < .5 and not re.match(rb"\xef\xbb\xbf|\xfe\xff|\xff\xfe", text):
        return lines + text
    return text + (b"" if text.endswith(b"\n") else nl) + nl + b"# zz_head" + nl + b"[zz_table] ; zz_table" + nl + lines


def fits(data):
    """No quotes are left for names and values that have all kinds in them, only the last line of a value can."""
    return not any("`" in k and re.search('"""|"$', k) or all(q in v.rpartition("\n")[0] for q in ("`", '"""'))
                   for pairs in data.values() for k, v in pairs)


def print_again(uq, text, cwd, file):
    """What is wrong when all of the file is printed and read again, also with YAML in between."""
    before = read(text)
    # `\r` alone ends a comment in YAML
    if not before or re.search(rb"\r(?!\n)", text) or any(v != unquoted(v) for pairs in before.data.values() for _, v in pairs):
        return None
    file("c.ini", text)
    file("c.yaml", run(uq, ["-o", "yaml", ".", "c.ini"], cwd)[1])
    first = run(uq, ["-o", "ini", ".", "c.ini"], cwd)[1]
    file("d.ini", first)
    for name in ("c.yaml", "d.ini"):
        code, out, _ = run(uq, ["-o", "ini", ".", name], cwd)
        again = read(out)
        if code or not again or b"%(" not in text and again.data != before.data or again.comments != before.comments:
            return f"not the same after {name}"
        if name == "d.ini" and out != first and b"%(" not in first:
            return "printed in another way the second time"
    return None


def check(uq, seed, text):
    rnd = random.Random(seed)
    before = read(text)
    if rnd.random() < .7 and before:
        text = marked(rnd, text)
        before = read(text)
    with tempfile.TemporaryDirectory() as cwd:
        def file(name, data):
            with open(os.path.join(cwd, name), "wb") as f:
                f.write(data)

        def data(expr, name):
            code, out, _ = run(uq, ["-o", "json", expr, name], cwd)
            return None if code else json.loads(out, object_pairs_hook=Pairs, parse_float=str)
        file("a.ini", text)
        code, printed, _ = run(uq, [".", "a.ini"], cwd)
        names = b"%(" in text
        if code or not before:
            # names that need themselves never end
            fine = bool(code) != bool(before) or names and code == UNSUPPORTED
            return "not read" if fine else "only one can read it", ".", 0, 0
        first = data(".", "a.ini")
        if not names and in_ini(first) != before.data:
            return "read in another way", ".", 0, 0
        if rnd.random() < .3 and fits(in_ini(first)):
            kind = print_again(uq, text, cwd, file)
            if kind:
                return kind, ".", 0, 0
        paths = [[k] for k, _ in first] + [[k, x] for k, v in first if isinstance(v, Pairs) for x, _ in v]
        # `*` in an expression is all keys
        path = rnd.choice([x for x in paths if not x[-1].startswith("zz_") and not re.search("[*?]", str(x))] or [["zz"]])
        ref = "." + "".join("[" + json.dumps(x, ensure_ascii=False) + "]" for x in path)
        expr = re.sub(r"\bP\b", lambda _: ref, re.sub(r"\bV\b", lambda _: rnd.choice(WORDS), rnd.choice(EDITS)))
        code, want, _ = run(uq, [expr, "a.ini"], cwd)
        got = edit(uq, expr, text)
        if code or got[0]:
            return ("both fail" if code == got[0] and code in (1, UNSUPPORTED) and got[1] == text else "only one fails"), expr, 0, 0
        if expr in (".", f"{ref} = {ref}" if path != ["zz"] else ".", *SAME) and got[1] != text:
            return "changed by nothing", expr, 0, 0
        ours, theirs = changed(text, got[1]), changed(printed, want)
        real = in_ini(data(expr, "a.ini"))
        all_printed = read(want) if fits(real) else None
        whole = got[1] == want and (b"zz_mark   =" not in got[1] if b"zz_mark   =" in text else ours > theirs + 3)
        after = read(got[1])
        if whole:
            # what yq prints can't always be read
            return "whole", expr, ours, theirs
        if not after:
            return "not to be read", expr, 0, 0
        if not names and loose(after.data) != loose(real):
            return "other data", expr, 0, 0
        if names and [(k, [x for x, _ in v]) for k, v in numbered(after.data)] != [(k, [x for x, _ in v]) for k, v in numbered(real)]:
            return "other keys", expr, 0, 0
        file("got.ini", got[1])
        if not names and in_ini(data(".", "got.ini")) != after.data:
            return "read in another way after it", expr, 0, 0
        mine = MARKS & set(before.comments)
        if not expr.startswith("... comments") and any(after.comments[x] < before.comments[x] for x in mine):
            return "comments of other keys are gone", expr, 0, 0
        if expr.startswith("... comments") and after.comments:
            return "comments are left", expr, 0, 0
        if all_printed:
            now, kept, had = (collections.Counter({k: 1 for k in x.comments}) for x in (after, all_printed, before))
            if (kept & had) - now or [x for x in kept - had if x not in now]:
                return "comments are gone", expr, 0, 0
            if [x for x in now - had if x not in kept and x not in ("new", "lines")]:
                return "comments that nobody made", expr, 0, 0
        return "right", expr, ours, theirs


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    uq = os.path.abspath(sys.argv[1])
    seconds, seed = float(sys.argv[2]) if len(sys.argv) > 2 else 20, int(sys.argv[3]) if len(sys.argv) > 3 else 1
    failed = examples(uq)
    rnd, end = random.Random(seed), time.time() + seconds
    texts, tokens, notes, _ = FORMATS["ini"]
    files = sorted(find(sys.argv[4:]))
    count, lines, shown = collections.Counter(), [0, 0], 0

    def one(job):
        if time.time() > end:
            return job, None
        return job, check(uq, *job)

    def jobs():
        while True:
            if files:
                with open(rnd.choice(files), "rb") as f:
                    yield rnd.random(), f.read()
                continue
            text = rnd.choice(texts + [MAIN] * 3 + [SLASHES])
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
