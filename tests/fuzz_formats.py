#!/usr/bin/env python3
"""Compare byq with the real yq on mutated files of all formats: fuzz_formats.py BINARY [SECONDS] [SEED] [FORMAT]"""
import random, sys
from fuzz import TOKENS, compare, mutate, seeds

# format: files, what gets put into them, comments, flags for reading and writing it
FORMATS = {
    "json": (
        ['{"a": 1, "b": [true, null, "x y"], "c": {"d": 1.5e3}}\n{"e": "\\u00e9\\n"}\n', '[{"a": 1, "b": 2}, {"a": "3"}]', '"text"\n'],
        ['"', "{", "}", "[", "]", ",", ":", "1", "-", "1e9", "null", "\\", "\\u12", "\\ud83d", "\t", "é", "0", ".5", "{}", '"<<": '],
        ["\n", " \r\n", "// x\n"], [["-I0"], ["-I4"], ["-r"], ["-C"]]),
    "xml": (
        ['<?xml version="1.0" encoding="UTF-8"?>\n<!-- top -->\n<a id="1">\n  <b>x &amp; y</b>\n  <b n="2"/>\n  text\n  <!-- in -->\n</a>\n',
         '<!DOCTYPE r [<!ENTITY w "x">]>\n<r xmlns:q="http://e.x"><q:i>1</q:i><q:i q:k="v">2</q:i><![CDATA[ <z> ]]></r>\n<!-- end -->\n',
         "<list><item>1</item><item><deep/></item></list>"],
        ["<", ">", "</", "/>", "<c>", "</c>", "<d/>", "&lt;", "&#65;", "&x;", "&", '"', "'", ' k="v"', "<!--", "-->", "<?p i?>", "]]>",
         "<![CDATA[", "=", "é", "\r\n", " ", "x:", "1", "~", "# "],
        ["<!-- c -->\n", "<!-- c\n d -->", "\n\n", "  "],
        [["--xml-strict-mode"], ["--xml-raw-token=false"], ["--xml-keep-namespace=false", "--xml-raw-token=false"], ["--xml-skip-directives"],
         ["--xml-skip-proc-inst"], ["--xml-attribute-prefix=@"], ["--xml-content-name=text"], ["-I0"]]),
    "toml": (
        ['# top\ntitle = "x" # one\nn = 0x1F\nf = 1_000.5\n\n# table\n[a.b]\nd = 1979-05-27T07:32:00Z\nl = [1, "2", [3]]\n\n[[t]]\nk = {x = 1, "y z" = true}\n[[t]]\nk = \'raw\\\'\n',
         'a.b.c = 1\na.b.d = """\nmany\\\n  lines"""\ns = \'\'\'\nraw\n\'\'\'\n[x]\ny = inf\nz = []\n', '[package]\nname = "p"\n\n[package.dep]\nv = { git = "g" }\n'],
        ["[", "]", "[[", "]]", "{", "}", "=", " = 1\n", ".", ",", '"', "'", '"""', "'''", "\\n", "\\u00e9", "true", "nan", "+", "_", "0b1",
         "2020-01-01", "\n", "é", "\r\n", "a = 1\n", "[a]\n", "#"],
        ["# one\n", "  # two\n", "\n\n", "# three\n\n"], [["-C"]]),
    "ini": (
        ["; top\nkey = value\n[one]\na = 1 ; note\nb : \"x y\"\n\n[two]\nc = %(d)s\nd = 5\n", "[s]\nlong = a \\\n  b\nquoted = `x = y`\nempty =\n-  = z\n"],
        ["[", "]", "=", ":", ";", "#", '"', '"""', "`", "'", "\\", "%(a)s", "%", "\n", "\r\n", " ", "a", "[one]\n", "é", "-"],
        ["; c\n", "# c\n", "\n"], [["--ini-preserve-quotes"], ["--ini-key-value-delimiters=:"]]),
    "props": (
        ["# top\na.b = 1\na.c = x y\n\n! note\nl.0 = q\nl.1 = \\u00e9\\\n  more\n", "k: v\nk2 v2\nr = ${k}\nempty =\n"],
        ["=", ":", ".", " ", "\\", "\\n", "\\u0041", "${k}", "${", "#", "!", "\n", "\r\n", "é", "0", "a.b", "\t", "[0]"],
        ["# c\n", "! c\n", "\n", "#\n"], [["--properties-separator= : "], ["--properties-array-brackets"], ["-r=false"]]),
    "csv": (
        ['name,n,note\none,1,"x, y"\ntwo,2.5,"say ""hi"""\n', "a,b\n1,true\n~,{x: 1}\n"],
        [",", '"', '""', "\n", "\r\n", " ", "~", "1", "a: 1", "[1]", "é", ";", "\t", "# c", "\ufeff"],
        ["\n", "# c\n", ",\n"], [["--csv-separator=;"], ["--csv-auto-parse=false"]]),
    "tsv": (
        ['name\tn\none\t1\n"two\tx"\t2\n', "a\tb\n1\t\n"], ["\t", '"', "\n", ",", " ", "~", "a: 1", "é", "\r\n"],
        ["\n", "\t\n"], [["--tsv-auto-parse=false"]]),
    "lua": (
        ['return {\n  ["a"] = 1; -- one\n  b = { "x", 2.5, true, nil },\n  ["c d"] = [[long]],\n}\n', "a = 1\nb = { c = 'x\\n', [3] = 0x1F }\n"],
        ["{", "}", "[", "]", "=", ",", ";", '"', "'", "[[", "]]", "--", "\\n", "\\65", "nil", "-1", "1e3", "\n", "é", "return ", "."],
        ["-- c\n", "--[[ c ]]", "\n"], [["--lua-unquoted"], ["--lua-globals"], ["--lua-prefix=x = "]]),
    "kyaml": (
        ['---\n{\n  a: 1,\n  "b c": [\n    "x",\n    true,\n  ], # c\n}\n', "# top\n{a: {b: null}}\n"], TOKENS, ["# c\n", "\n"], [["-C"], ["-I4"]]),
    "base64": (["aGVsbG8gd29ybGQ=\n", "YTogMQo"], ["=", "\n", "A", "-", "_", "+", " ", "é"], ["\n"], [[]]),
    "uri": (["a%20b+c%C3%A9", "x"], ["%", "%2", "%zz", "+", " ", "&", "é", "\n"], ["\n"], [[]]),
}
# only for output
OUTPUT = {"shell": [["--shell-key-separator=__"], ["-r"]], "hcl": [[]]}


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    seconds, seed = float((sys.argv[2:] or ["30"])[0]), int((sys.argv[3:] or ["1"])[0])
    wanted = sys.argv[4:] or [*FORMATS, "yaml"]
    yaml = seeds([], random.Random(seed))

    def job(rnd):
        source = rnd.choice(wanted)
        target = rnd.choice([source, "yaml", *FORMATS, *OUTPUT])
        files, tokens, comments, flags = FORMATS.get(source) or (yaml, TOKENS, ["# c\n", "\n"], [["-c"], ["-N"]])
        more = OUTPUT.get(target) or ([["-P"], ["-C"]] if target == "yaml" else FORMATS[target][3])
        args = [*rnd.choice([[], flags[0], rnd.choice(flags)]), *rnd.choice([[], rnd.choice(more)])]
        expr = rnd.choice([".", ".", ".", ".", ".[]", '.. style=""', ".. |= .", ".new.key = [1, {}]", "sort_keys(.)", ".a", "to_entries"])
        return ["-p", source, "-o", target, *args, expr], mutate(rnd.choice(files), rnd, tokens, comments)

    compare(sys.argv[1], job, seconds, seed)


if __name__ == "__main__":
    main()
