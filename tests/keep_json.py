#!/usr/bin/env python3
"""Check that -i in JSON files changes only what has to change: keep_json.py BINARY [SECONDS] [SEED] [FILE or FOLDER...]

First the examples below, then random edits, with and without comments. What `-i` wrote and what is printed without it
need to have the same data. No comment gets lost, those that an empty line keeps apart from a deleted entry can stay."""
import collections, json, os, random, re, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from jsonc import comments, data
from keep_hcl import changed, run

MAIN = """// top

{ // open
  /* the
   * name */
  "name": "x",   // why
  "nums":   [1, 2,  3],
  "list": [
      "a",
      "b" // two
  ],

  // -- section --

  // own
  "o": { "k": 1.0, "l": {} },
  "e": {},
  "last": true
  // "off": 1
}
"""

# expression, lines that are replaced, lines that come for them
EXAMPLES = [
    (".", "", ""),
    ('.name = "y"', '  "name": "x",   // why\n', '  "name": "y",   // why\n'),
    (".nums[1] = 5", "[1, 2,  3]", "[1, 5,  3]"),
    (".nums += 4", "[1, 2,  3]", "[1, 2,  3, 4]"),
    ("del(.nums[0])", "[1, 2,  3]", "[2,  3]"),
    ("del(.nums[2])", "[1, 2,  3]", "[1, 2]"),
    ("del(.nums[])", "[1, 2,  3]", "[]"),
    ('.list += "c"', '      "b" // two\n', '      "b", // two\n      "c"\n'),
    ("del(.list[1])", '      "a",\n      "b" // two\n', '      "a"\n'),
    ("del(.list[0])", '      "a",\n', ""),
    ('.list |= ["z"] + .', '      "a",\n', '      "z",\n      "a",\n'),
    (".list |= reverse", '      "a",\n      "b" // two\n', '      "b", // two\n      "a"\n'),
    ("del(.o)", '  // own\n  "o": { "k": 1.0, "l": {} },\n', ""),
    (".o.k = 1", "", ""),
    (".o.k = 2", "1.0", "2"),
    (".o.m = [1, 2]", '"l": {} }', '"l": {}, "m": [1, 2] }'),
    ("del(.o.l)", ', "l": {} }', " }"),
    (".e.x = 1", '"e": {},', '"e": {\n    "x": 1\n  },'),
    (".new = 1", '  "last": true\n', '  "last": true,\n  "new": 1\n'),
    ("del(.last)", '  "e": {},\n  "last": true\n', '  "e": {}\n'),
    ("(.o | key) = \"p\"", '  "o"', '  "p"'),
    (".last line_comment = \"end\"", '  "last": true\n', '  "last": true // end\n'),
    (".name line_comment = \"end\"", "// why", "// end"),
    (".e head_comment = \"above\"", '  "e"', '  // above\n  "e"'),
    ("(.o | key) head_comment = \"one\\ntwo\"", "  // -- section --\n\n  // own\n", "  // one\n  // two\n"),
]

# file, expression, result
FILES = [
    ('{"a":1,"b":[1,2]}', ".b += 3", '{"a":1,"b":[1,2,3]}'),
    ('{"a":1,"b":[1,2]}', '.c = {"d": [1, {"e": null}]}', '{"a":1,"b":[1,2],"c":{"d":[1,{"e":null}]}}'),
    ('{"a": 1, "b": 2}\n', "del(.a)", '{"b": 2}\n'),
    ('{"a": 1, "b": 2}\n', "del(.b)", '{"a": 1}\n'),
    ('{"a": 1, "b": 2}\n', "del(.a, .b)", "{}\n"),
    ('{ "a": 1 }\n', ".b = 2", '{ "a": 1, "b": 2 }\n'),
    ("{}\n", ".a = 1", '{\n  "a": 1\n}\n'),
    ("[]", '.[0].b = "x"', '[\n  {\n    "b": "x"\n  }\n]'),
    ('{\n\t"a": {\n\t\t"b": 1\n\t}\n}\n', ".a.c.d = 1", '{\n\t"a": {\n\t\t"b": 1,\n\t\t"c": {\n\t\t\t"d": 1\n\t\t}\n\t}\n}\n'),
    ('{\n    "a": ["x", "y"],\n    "b": 1\n}', '.c = ["z"]', '{\n    "a": ["x", "y"],\n    "b": 1,\n    "c": ["z"]\n}'),
    ('{\n  "a": 1,\n  "b": 2,\n}\n', ".c = 3", '{\n  "a": 1,\n  "b": 2,\n  "c": 3,\n}\n'),
    ('{\n  "a": 1,\n  "b": 2,\n}\n', "del(.b)", '{\n  "a": 1,\n}\n'),
    ('{\n  "a": 1,\n\n  "b": 2,\n\n  "c": 3\n}\n', "del(.b)", '{\n  "a": 1,\n\n  "c": 3\n}\n'),
    ('{\n  "a": 1,\n\n  "b": 2,\n\n  "c": 3\n}\n', "del(.c)", '{\n  "a": 1,\n\n  "b": 2\n}\n'),
    ('{"a": 1}\n{"a": 2}\n\n{"a":3}\n', ".a += 1", '{"a": 2}\n{"a": 3}\n\n{"a":4}\n'),
    ('{"a": 1}\n{"a": 2}\n{"a":3}\n', "select(.a != 2)", '{"a": 1}\n{"a":3}\n'),
    ('{"a": "\\u00e9\\/", "b": 1e3, "c": 0.10}\n', ".d = 1", '{"a": "\\u00e9\\/", "b": 1e3, "c": 0.10, "d": 1}\n'),
    ('{"a": 1, "a": 2, "b": 3}\n', ".b = 4", '{"a": 1, "a": 2, "b": 4}\n'),
    ('\ufeff{"a": 1}\n', ".a = 2", '\ufeff{"a": 2}\n'),
    ('{\n  "b": 1, // one\n  "a": 2 // two\n}\n', "sort_keys(.)", '{\n  "a": 2, // two\n  "b": 1 // one\n}\n'),
    ('{"b": 1, "a": 2}\n', "sort_keys(.)", '{"a": 2, "b": 1}\n'),
    ('{\n  // "a": 1\n}\n', ".b = 2", '{\n  // "a": 1\n  "b": 2\n}\n'),
    ('{\n  "a": 1 // x\n  // y\n}\n', "del(.a)", "{\n  // y\n}\n"),
    ('[1, /* two */ 2, 3]\n', "del(.[1])", "[1, 3]\n"),
    ('{\n  "a": 1, // x\n  /* y */ "b": 2 // z\n}\n// end\n', '... comments = ""', '{\n  "a": 1,\n  "b": 2\n}\n'),
    ('{"a": [\n  1, 2,\n  3, 4\n]}\n', "del(.a[2])", '{"a": [\n  1, 2,\n  4\n]}\n'),
    ('{"a": [\n  1, 2,\n  3, 4\n]}\n', "del(.a[1])", '{"a": [\n  1,\n  3, 4\n]}\n'),
    ('// nothing yet\n', ".a = 1", '// nothing yet\n{\n  "a": 1\n}\n'),
]

# what is printed without `-i`: a single value has no comments, all else keeps them
READ = [
    (".a", "1\n"),
    (".l[]", '"x // y"\n3\n'),
    (".a + 1", "2\n"),
    (".l[1] | . // 5", "3\n"),
    (".o", '{\n  "k": 2 // four\n}\n'),
]
READ_FROM = '{\n  // zero\n  "a": 1, // one\n  "l": [\n    "x // y", // two\n    3 /* three */\n  ],\n  "o": {\n    "k": 2 // four\n  }\n}\n'

# `P` is a path that is there, `V` a value
EDITS = """
P = V
P = V
P = V
P.zz_new = V
P.zz_new = V
P[0] = V
P += [V]
P += [V, V]
P |= [V] + .
del(P)
del(P)
del(P)
del(P, .zz)
.zz_new = V
.zz_new.a.b = V
.zz_new = P
P line_comment = "new"
(P | key) head_comment = "new\\nlines"
(P | key) = "renamed"
P |= sort_keys(.)
sort_keys(.)
sort_keys(..)
P |= reverse
P |= unique
(.. | select(tag == "!!int")) += 1
(.. | select(tag == "!!str")) |= . + "z"
del(.. | select(tag == "!!bool"))
del(.. | select(tag == "!!int"))
... comments = ""
.
""".strip().split("\n")
WORDS = ["1", "2.50", "-0.0", "1e3", "true", "null", '"x"', '"a  b"', '"// c"', '"/* c"', '""', '"x\\ny"', '"é"', "[]", "{}", "[1, 2]", '{"k": "v"}',
         '{"k": {"l": [1, {"m": "n"}]}}']


def edit(uq, expr, text, name="a.json"):
    with tempfile.TemporaryDirectory() as cwd:
        path = os.path.join(cwd, name)
        with open(path, "wb") as f:
            f.write(text)
        code, _, err = run(uq, ["-i", expr, name], cwd)
        with open(path, "rb") as f:
            return code, f.read(), err


def examples(uq):
    failed, count = 0, 0
    for text, expr, want in [(MAIN, expr, MAIN.replace(old, new) if old else MAIN) for expr, old, new in EXAMPLES] + FILES:
        wrong = 0
        for cr in (False, True) if "\n" in text else (False,):
            a, b = (x.replace("\n", "\r\n").encode() if cr else x.encode() for x in (text, want))
            for name in ("a.json", "a.jsonc"):
                code, out, err = edit(uq, expr, a, name)
                count += 1
                if code or out != b:
                    wrong += 1
                    if wrong == 1:
                        print(f"{expr} in {name} on {a!r}\n  want {b!r}\n  got  {out!r} {err.decode()}")
        failed += wrong
    with tempfile.TemporaryDirectory() as cwd:
        for name in ("a.json", "a.jsonc"):
            with open(os.path.join(cwd, name), "w") as f:
                f.write(READ_FROM)
            for expr, want in READ + [(".", READ_FROM)]:
                out = run(uq, [expr, name], cwd)[1].decode()
                count += 1
                if out != want:
                    failed += 1
                    print(f"{expr} in {name}\n  want {want!r}\n  got  {out!r}")
    print(f"{count - failed} of {count} examples are right")
    return failed


def value(rnd, depth=0):
    kind = rnd.random()
    if depth < 4 and kind < .5 or depth == 0:
        items = [value(rnd, depth + 1) for _ in range(rnd.choice([0, 1, 2, 3, 5]))]
        return items if rnd.random() < .4 else {rnd.choice(["a", "b c", "d", "e", "f/g", "é", "//h"]) + str(i): v for i, v in enumerate(items)}
    return rnd.choice([1, 2.5, 100, True, None, "x", "a//b", "/* no */", 'q"', "", -3, "\n"])


def layout(rnd, v, step, depth=0):
    """The value with random line breaks, comments and commas."""
    notes = layout.notes
    if not isinstance(v, (list, dict)):
        return json.dumps(v, ensure_ascii=rnd.random() < .5)
    a, b = "[]" if isinstance(v, list) else "{}"
    one = rnd.random() < (.25 if depth < 2 else .6)
    nl = "" if one else "\n" + step * (depth + 1)
    def note(p):
        return rnd.random() < p * notes
    items = []
    entries = [("", x) for x in v] if isinstance(v, list) else [(json.dumps(k) + layout.colon, x) for k, x in v.items()]
    out = a + (" // open" if note(.1) and not one else "")
    for i, (key, x) in enumerate(entries):
        last = i + 1 == len(entries)
        out += nl if not one else (layout.comma[1:] if i else "")
        if not one and i and rnd.random() < .1:
            out = out.rstrip(" \t") + nl
        if note(.15):
            out += rnd.choice(["/* in */ ", "/* in\n * two */ "]) if one else rnd.choice(["// head", "/* head */", "// head\n\n// own", "/* a\n * b */"]).replace("\n", nl) + nl
        out += key + (("/* mid */ ") if note(.03) else "") + layout(rnd, x, step, depth + 1)
        out += " /* before */" if note(.05) else ""
        out += "" if last and not (notes and rnd.random() < .3) else ","
        out += " // line" if note(.2) and not one else " /* line */" if note(.05) else ""
    if note(.1):
        out += " /* foot */ " if one else nl + "// foot"
    return out + ("" if one or not entries and out[-1] == a else "\n" + step * depth) + b




def text(rnd):
    layout.notes = rnd.choice([0, 1, 1])
    layout.colon, layout.comma = rnd.choice([(": ", ", "), (": ", ", "), (":", ","), (" : ", ", ")])
    v = value(rnd)
    if rnd.random() < .3:
        out = rnd.choice([json.dumps(v, indent=2), json.dumps(v, indent="\t"), json.dumps(v), json.dumps(v, separators=(",", ":"))])
    else:
        out = ("// top\n\n" if layout.notes and rnd.random() < .2 else "") + layout(rnd, v, rnd.choice(["  ", "  ", "    ", "\t"]))
    if rnd.random() < .1:
        out += "\n" + json.dumps(value(rnd))
    out += "\n" if rnd.random() < .8 else ""
    if layout.notes and rnd.random() < .1:
        out += "// bottom\n"
    return out.replace("\n", "\r\n") if rnd.random() < .1 else out


def check(uq, seed, text, name):
    rnd = random.Random(seed)
    with tempfile.TemporaryDirectory() as cwd:
        with open(os.path.join(cwd, name), "wb") as f:
            f.write(text)
        code, whole, _ = run(uq, [".", name], cwd)
        if code:
            return "not read", "", 0, 0
        paths = json.loads(run(uq, ["-o", "json", "-I0", "[.. | path | select(length > 0)]", name], cwd)[1].splitlines()[0] or b"[]")
        path = rnd.choice(paths) if paths else ["a"]
        ref = "." + "".join(f"[{x}]" if isinstance(x, int) else "[" + json.dumps(x, ensure_ascii=False) + "]" for x in path)
        expr = re.sub(r"\bP\b", lambda _: ref, re.sub(r"\bV\b", lambda _: rnd.choice(WORDS), rnd.choice(EDITS)))
        code, want, _ = run(uq, [expr, name], cwd)
    got = edit(uq, expr, text, name)
    if code or got[0]:
        return ("both fail" if code == got[0] and got[1] == text else "only one fails"), expr, 0, 0
    old, want, new = (x.decode() for x in (text, want, got[1]))
    try:
        if data(want) != data(new):
            return "other data", expr, 0, 0
    except ValueError:
        return "no JSON", expr, 0, 0
    before, need, have = comments(old), comments(want), comments(new)
    if need - have or have - need - before or expr.startswith("...") and have:
        return "other comments", expr, 0, 0
    if expr == "." and new != old:
        return "changed by `.`", expr, 0, 0
    return ("whole" if got[1] == want.encode() and whole != text and expr != "." else "right"), expr, changed(text, got[1]), changed(whole, want.encode())


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    uq = os.path.abspath(sys.argv[1])
    seconds, seed = float(sys.argv[2]) if len(sys.argv) > 2 else 20, int(sys.argv[3]) if len(sys.argv) > 3 else 1
    failed = examples(uq)
    rnd, end = random.Random(seed), time.time() + seconds
    files = [f for arg in sys.argv[4:] for f in ([arg] if os.path.isfile(arg) else
             sorted(os.path.join(d, n) for d, _, names in os.walk(arg) for n in names if n.endswith((".json", ".jsonc"))))]
    files = [f for f in files if os.path.isfile(f) and os.path.getsize(f) < 200_000]
    count, lines, shown, fallbacks = collections.Counter(), [0, 0], 0, collections.Counter()

    def one(job):
        return (job, None) if time.time() > end else (job, check(uq, *job))

    def jobs():
        for _ in range(400):
            if files:
                path = rnd.choice(files)
                with open(path, "rb") as f:
                    yield rnd.random(), f.read(), "a" + os.path.splitext(path)[1]
            else:
                yield rnd.random(), text(rnd).encode(), rnd.choice(["a.json", "a.jsonc"])
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        while time.time() < end:
            for (_, old, name), found in pool.map(one, list(jobs())):
                if found is None:
                    continue
                kind, expr, ours, theirs = found
                count[kind] += 1
                lines[0] += ours
                lines[1] += theirs
                if kind == "whole":
                    fallbacks[re.sub(r'\["?[^\]]*\]|\.zz.*', "P", expr)[:40]] += 1
                    if os.environ.get("SHOW") and shown < 10:
                        shown += 1
                        print(f"whole: {expr} on {old[:600]!r}")
                if kind not in ("right", "whole", "both fail", "not read"):
                    failed += 1
                    if shown < 10:
                        shown += 1
                        print(f"{kind}: {expr} in {name} on {old[:900]!r}")
    print(", ".join(f"{n} {kind}" for kind, n in count.most_common()), f"| {lines[0]} lines changed, {lines[1]} have to")
    if os.environ.get("SHOW"):
        print("printed as a whole:", dict(fallbacks.most_common(12)))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
