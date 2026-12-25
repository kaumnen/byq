#!/usr/bin/env python3
"""Compare uq with the real yq on mutated files of all formats: fuzz_formats.py BINARY [SECONDS] [SEED] [FORMAT]"""
import collections, json, random, re, sys
from fuzz import TOKENS, compare, mutate, seeds
from jsonc import plain
from run import alike

# format: files, what gets put into them, comments, flags for reading and writing it
FORMATS = {
    "json": (
        ['{"a": 1, "b": [true, null, "x y"], "c": {"d": 1.5e3}}\n{"e": "\\u00e9\\n"}\n', '[{"a": 1, "b": 2}, {"a": "3"}]', '"text"\n'],
        ['"', "{", "}", "[", "]", ",", ":", "1", "-", "1e9", "null", "\\", "\\u12", "\\ud83d", "\t", "é", "0", ".5", "{}", '"<<": '],
        ["\n", " \r\n", "// x\n", "/* y\n z */", "/* \"w */"], [["-I0"], ["-I4"], ["-r"], ["-C"]]),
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
    "hcl": (
        ['# top\nresource "a" "b" {\n  c = var.d[0] # one\n  e = "x ${f.g} $${h}"\n\n  i {\n    j = [1, 2.50, null]\n  }\n  i {\n    j = []\n  }\n}\n',
         'a = {\n  b = 1, "c d" : true\n  (e) = f(1, "x"...)\n}\ng = <<-EOT\n    h ${i}\n      j\n  EOT\nk = [for l in m : l.n if l != ""]\n',
         'a = b ? "c" : !d\ne = <<F\nx\nF\ng = {for h, i in j : h => i...}\nk = l[*].m\nn = (\n  1 + 2 * o\n)\n'],
        ["{", "}", "[", "]", "(", ")", "=", ":", ",", '"', "${", "$${", "}", "<<EOT\n", "<<-A\n", "EOT\n", "\\n", "\\u00e9", "\\", "?", "...",
         "=>", "==", "-", "!", "&&", "*", ".", "[*]", ".*", "1", "1e3", "0x1", "a", "a-b", "é", "null", "for ", " in ", " if ", "\n", "\r\n", "\t",
         "a = 1\n", "b {}\n", 'b "c" {\n}\n', "{ a = 1 }", "%{ if a }", "%{ endif }", "$", "%", "'", "\ufeff"],
        ["# c\n", "// c\n", "/* c */", "\n", " # c", "/* c\n d */"], [["-C"]]),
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
OUTPUT = {"shell": [["--shell-key-separator=__"], ["-r"]]}


def values(text, path=""):
    """What is in json, without the order of keys and where in a list something is"""
    def visit(v, path):
        if isinstance(v, (Pairs, list)):
            return [x for k, item in (v if isinstance(v, Pairs) else [("", i) for i in v]) for x in visit(item, f"{path}/{k}" if k else path)]
        if isinstance(v, str):
            v = re.sub(r"\s+", "", v).replace("$${", "${").replace("%%{", "%{")
        return [(path, "" if v is None else v)]
    return visit(json.loads(text, object_pairs_hook=Pairs, parse_int=float), path)


class Pairs(list):
    pass


def hcl_alike(want, got, about, doc):
    """Where uq reads hcl in another way than yq on purpose: keys keep their order, blocks with the same name are a list and not the
    same key twice, expressions stay text also when they have a result without variables, `$${` stays when the text has `${` too,
    null is null and not empty, numbers keep their digits, `%{ }` and `~}` are not lost"""
    if "%{" in doc or "~" in doc:
        return True
    ours, theirs = values(got), values(want)
    left = [x for x in ours if x not in theirs]
    # what yq has calculated, keys too
    code = re.compile(r"[-+*/%!?<>=&|([{]")
    return all(isinstance(v, str) and code.search(v) or re.search("[([\"]", path) for path, v in left) and len(ours) <= len(theirs) + len(left)


def toml_alike(want, got, about, doc):
    """Where uq reads and prints toml in another way than yq on purpose: `*` and `?` in keys are no patterns, `{a.b = 1, a.c = 2}` has
    both, `x = [{a = 1}]` stays on one line, so that the next key doesn't end up in it, pairs come before all tables, and `.5`, `010`,
    `.inf` or `True` get the form that TOML has. keep_toml.py compares these with Python. All comments are printed, also those behind
    headers and in arrays, and a table that only has tables keeps its header when it has one"""
    def bare(s):
        # without comments, and arrays on one line
        s = re.sub(r'("(?:\\.|[^"\\\n])*"|\'[^\'\n]*\')|[ \t]*#[^\n]*', lambda m: m[1] or "", s)
        out, depth = [], 0
        for m in re.finditer(r'"(?:\\.|[^"\\\n])*"|\'[^\'\n]*\'|.|\n', s):
            depth += {"[": 1, "]": -1}.get(m[0], 0)
            out.append("" if m[0] == "\n" and depth > 0 else m[0])
        s = re.sub(r",\s*\]", "]", re.sub(r"(?<=[\[,])\s+", " ", "".join(out)))
        return re.sub(r"\[ +", "[", s)

    def number(m):
        s = m[0].replace("_", "").lower()
        try:
            return repr(float(int(s, 0) if re.match("[-+]?0[xob]", s) else float(re.sub(r"\.(?=inf|nan)", "", s))))
        except ValueError:
            return s

    def lines(s):
        s = bare(re.sub(r"\x1b\[[\d;]*m", "", s)) if to_toml else s
        s = re.sub(r"\b(true|false)\b", lambda m: m[0].lower(), re.sub(r'"(\d{4}-\d[^"]*)"', r"\1", s), flags=re.I)
        s = re.sub(r"(?<![\w.+-])[-+]?(\.?(inf|nan)\b|0[xob][\da-f_]+|[\d.][\d_.]*(e[-+]?\d+)?)", number, s, flags=re.I)
        return sorted(x.strip() for x in s.splitlines() if x.strip())
    def notes(s):
        return {x.strip() for x in re.findall(r"#[^\n\x1b]*", s)}

    to_toml = about.split()[3] == "toml"
    ours, theirs = lines(got), lines(want)
    if to_toml and ours != theirs:
        # headers of tables that only have tables
        more = collections.Counter(ours) - collections.Counter(theirs)
        ours = theirs if all(x.startswith("[") for x in more) and len(theirs) + sum(more.values()) == len(ours) else ours
    if to_toml and notes(want) - notes(got):
        return False
    return alike(want, got, about, doc) or ours == theirs or bool(re.search(r"""["'][^"'\n]*[*?][^"'\n]*["']\s*[].=]|[{,][^=,{}\n]*\.[^=,{}\n]*=|=\s*\[\s*\{""", doc))


def ini_alike(want, got):
    """Where uq prints ini in another way than yq on purpose: names and values that would be read as something else get quotes"""
    return re.sub(r'[\s"`]', "", want) == re.sub(r'[\s"`]', "", got)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    seconds, seed = float((sys.argv[2:] or ["30"])[0]), int((sys.argv[3:] or ["1"])[0])
    wanted = sys.argv[4:] or [*FORMATS, "yaml"]
    yaml = seeds([], random.Random(seed))

    def job(rnd):
        source = rnd.choice(wanted)
        # valid.py and hcl.py are for hcl as output
        target = rnd.choice([source, "yaml", *(f for f in FORMATS if f != "hcl"), *OUTPUT])
        files, tokens, comments, flags = FORMATS.get(source) or (yaml, TOKENS, ["# c\n", "\n"], [["-c"], ["-N"]])
        more = OUTPUT.get(target) or ([["-P"], ["-C"]] if target == "yaml" else FORMATS[target][3])
        args = [*rnd.choice([[], flags[0], rnd.choice(flags)]), *rnd.choice([[], rnd.choice(more)])]
        expr = rnd.choice([".", ".", ".", ".", ".[]", '.. style=""', ".. |= .", ".new.key = [1, {}]", "sort_keys(.)", ".a", "to_entries"])
        text = mutate(rnd.choice(files), rnd, tokens, comments)
        if source == "hcl":
            # yq can't have integers with more than 64 bits
            target, args, expr, text = "json", ["-I0"], ".", re.sub(r"(\de\d)\d+", r"\1", text)
        if source == "json" and plain(text) != text:
            # yq gets it without comments and commas at the end
            expr, text = f'... comments="" | {expr}', text if plain(text).strip() else ""
        if "ini" in (source, target):
            # yq has no comments for ini, all else is the same. keep_ini.py checks the comments
            expr = f'... comments="" | {expr}'
        return ["-p", source, "-o", target, *args, expr], text

    def on_purpose(want, got, about, doc):
        _, source, _, target = about.split()[:4]
        check = hcl_alike if source == "hcl" else toml_alike if "toml" in (source, target) else alike
        return check(want, got, about, doc) or target == "ini" and ini_alike(want, got)

    compare(sys.argv[1], job, seconds, seed, on_purpose,
            lambda args, text: plain(text) if args[1] == "json" else text)


if __name__ == "__main__":
    main()
