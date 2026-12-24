#!/usr/bin/env python3
"""Let other tools read what uq writes: valid.py BINARY [--all] [SEED] [FORMAT...]

Random data goes through uq, what terraform, jq, xmllint, lua, java, a shell or Python reads has to be the same.
Tools that are missing are skipped, with --all that is an error."""
import base64, collections, configparser, csv, hashlib, io, json, os, platform, random, re, shutil, subprocess, sys
import tempfile, tomllib, urllib.parse, urllib.request, zipfile
import xml.etree.ElementTree as ElementTree

import fetch

TERRAFORM = "1.17.3"
SHA256 = {
    "darwin_arm64": "1ec818694f4905a016f34daf131ea6e8a058d1c8fb031eca3b63a19d1f22d184",
    "linux_amd64": "c020da3e2b9e6ab1484119034bfe4233aa2b1669fc10e2455edded020ccd0510",
    "linux_arm64": "f776c79bfd8ab9c2ddef36a2a2c27b8b44f9cd0ab56f7e6ce1e39e5884a985db",
}
PYYAML = "6.0.5"
STRINGS = ["", " ", "x", "two words", " lead", "trail ", "true", "no", "22:22", "08:30", "=", "null", "~", "1", "1.0", "0x1F", "1e3", "-", "- a", "a: b",
           "# c", "a #b", "it's", '"quoted"', "back\\slash", "\\n", "line\nbreak", "\n", "end\n", "tab\there", "${var.x}", "$${x}", "%{if}", "$", "%", "$x",
           "`x`", "$(x)", "*", "&a", "!t", "[1]", "{a}", "a,b", "a;b", "a=b", "é", "日本", "😀", "<b>", "&amp;", "]]>", "--", "2026-01-15",
           "2026-01-15T10:00:00Z", "/usr/bin", "a|b", "<<", "a\\", "'", '"', "'''", '"""', "]]", "%s", "a\r\nb"]
KEYS = ["a", "b_c", "key", "x1", "d-e", "two words", "a.b", "1", "true", "é", "a:b", "#k", '"', "a=b", "$k", "", "end", "nil", "-"]
NAMES = ["a", "b_c", "key", "x1", "name", "port", "value"]
CONFIG = """
variable:
  name:
    default: shop
locals:
  ports: [80, 443]
  words: 'costs ${5}'
resource:
  terraform_data:
    web:
      input: {name: "${var.name}-web", ports: "${local.ports}", text: "say \\"hi\\""}
      lifecycle:
        ignore_changes: []
output:
  web:
    value: ${terraform_data.web.output}
"""
LUA = """
local function show(v)
  if type(v) == "table" then
    local out = {}
    for k, x in pairs(v) do out[#out + 1] = "[" .. show(k) .. "," .. show(x) .. "]" end
    return '{"t":[' .. table.concat(out, ",") .. "]}"
  end
  if type(v) == "string" then return '"' .. v:gsub(".", function(c) return ("%02x"):format(c:byte()) end):gsub("^", "s") .. '"' end
  return math.type(v) == "float" and ("%.17g"):format(v) or tostring(v)
end
print(show(dofile(arg[1])))
"""
JAVA = """
import java.nio.charset.StandardCharsets; import java.nio.file.*; import java.util.*;
class P { public static void main(String[] a) throws Exception {
  Properties p = new Properties(); p.load(Files.newBufferedReader(Path.of(a[0])));
  StringBuilder b = new StringBuilder(); p.forEach((k, v) -> b.append(k).append('\\0').append(v).append('\\0'));
  System.out.write(b.toString().getBytes(StandardCharsets.UTF_8)); System.out.flush(); } }
"""


class Invalid(Exception):
    pass


def call(argv, stdin=b"", cwd=None):
    p = subprocess.run(argv, input=stdin, capture_output=True, cwd=cwd, timeout=60,
                       env={**os.environ, "CHECKPOINT_DISABLE": "1", "TF_IN_AUTOMATION": "1", "LC_ALL": "C.UTF-8"})
    if p.returncode:
        raise Invalid((p.stderr or p.stdout).decode(errors="replace").strip()[:600])
    return p.stdout


def terraform():
    machine = {"arm64": "arm64", "aarch64": "arm64", "x86_64": "amd64"}[platform.machine()]
    system = f"{platform.system().lower()}_{machine}"
    path = os.path.join(fetch.CACHE, f"terraform-{TERRAFORM}")
    if not os.path.exists(path):
        url = f"https://releases.hashicorp.com/terraform/{TERRAFORM}/terraform_{TERRAFORM}_{system}.zip"
        data = urllib.request.urlopen(url, timeout=120).read()
        if hashlib.sha256(data).hexdigest() != SHA256[system]:
            sys.exit(f"{url}: wrong checksum")
        os.makedirs(fetch.CACHE, exist_ok=True)
        with open(path + ".tmp", "wb") as f:
            f.write(zipfile.ZipFile(io.BytesIO(data)).read("terraform"))
        os.chmod(path + ".tmp", 0o755)
        os.replace(path + ".tmp", path)
    return path


def python_yaml():
    venv = os.path.join(fetch.CACHE, f"pyyaml-{PYYAML}")
    path = os.path.join(venv, "bin", "python")
    if not os.path.exists(os.path.join(venv, "done")):
        subprocess.run([sys.executable, "-m", "venv", "--clear", venv], check=True)
        subprocess.run([path, "-m", "pip", "install", "-q", "--disable-pip-version-check", f"PyYAML=={PYYAML}"], check=True)
        open(os.path.join(venv, "done"), "w").close()
    return path


# What each tool reads. `want` is what it should be, for the formats that don't keep everything.

def leaves(v, path=()):
    """(path, value) of everything that is not a map or a list with something in it"""
    items = v.items() if isinstance(v, dict) else enumerate(v) if isinstance(v, list) else ()
    found = [x for k, child in items for x in leaves(child, (*path, str(k)))]
    return found or [(path, v)]


def text(v):
    """how formats that only have text show it"""
    return "" if v in ({}, [], None) else v if isinstance(v, (str, float)) else json.dumps(v)


def numbers(got, want):
    """8.5e+01 is fine for 85.0"""
    def one(g, w):
        try:
            return float(g) if isinstance(w, float) else g
        except ValueError:
            return g
    return [one(g, w) for g, w in zip(got, want)] if len(got) == len(want) else got


def read_json(out, tmp, data):
    return json.loads(call(["jq", "-c", "."], out)), data


def read_yaml(out, tmp, data):
    # PyYAML has yes, no, on and off from yaml 1.1, so text like that needs quotes
    load = """import json, sys, yaml
L = yaml.SafeLoader
for c, all in L.yaml_implicit_resolvers.items():
    L.yaml_implicit_resolvers[c] = [r for r in all if not r[0].endswith(":timestamp")]
json.dump(yaml.load(sys.stdin.buffer, L), sys.stdout)"""
    return json.loads(call([python_yaml(), "-c", load], out)), data


def read_toml(out, tmp, data):
    try:
        return json.loads(json.dumps(tomllib.loads(out.decode()), default=str)), data
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
        raise Invalid(str(e))


def read_hcl(out, tmp, data):
    with open(f"{tmp}/x.tfvars", "wb") as f:
        f.write(out)
    with open(f"{tmp}/main.tf", "w") as f:
        f.write("".join(f'variable "{k}" {{}}\n' for k in data))
    ask = "base64encode(jsonencode({" + ", ".join(f"{k} = var.{k}" for k in data) + "}))"
    got = call([terraform(), "console", "-no-color", "-var-file=x.tfvars"], ask.encode() + b"\n", tmp)
    return json.loads(base64.b64decode(got.decode().strip().strip('"'))), data


def read_xml(out, tmp, data):
    call(["xmllint", "--noout", "-"], out)
    want = [text(v) for _, v in leaves(data)]
    return numbers([e.text or "" for e in ElementTree.fromstring(out).iter() if not len(e)], want), want


def read_csv(out, tmp, data, tab=","):
    rows = list(csv.reader(io.StringIO(out.decode(), newline=""), delimiter=tab, strict=True))
    want = [list(data[0])] + [[text(v) for v in row.values()] for row in data]
    return [numbers(r, w) for r, w in zip(rows, want)] + rows[len(want):], want


def read_tsv(out, tmp, data):
    return read_csv(out, tmp, data, "\t")


def read_ini(out, tmp, data):
    c = configparser.ConfigParser(interpolation=None)
    c.optionxform = str
    try:
        c.read_string(out.decode())
    except configparser.Error as e:
        raise Invalid(str(e))
    return {s: dict(c[s]) for s in c.sections()}, {s: {k: text(v) for k, v in m.items()} for s, m in data.items()}


def read_props(out, tmp, data):
    with open(f"{tmp}/x.properties", "wb") as f:
        f.write(out)
    with open(f"{tmp}/P.java", "w") as f:
        f.write(JAVA)
    parts = call(["java", f"{tmp}/P.java", f"{tmp}/x.properties"]).decode().split("\0")[:-1]
    got, want = dict(zip(parts[::2], parts[1::2])), {".".join(p): text(v) for p, v in leaves(data) if v not in ({}, [])}
    return dict(zip(want, numbers([got.pop(k, None) for k in want], list(want.values())))) | got, want


def read_lua(out, tmp, data):
    with open(f"{tmp}/x.lua", "wb") as f:
        f.write(out)
    with open(f"{tmp}/show.lua", "w") as f:
        f.write(LUA)

    def plain(v):
        if isinstance(v, dict):
            return sorted(([plain(k), plain(x)] for k, x in v["t"]), key=str)
        return bytes.fromhex(v[1:]).decode() if isinstance(v, str) else v

    def pairs(v):
        if isinstance(v, dict):
            return sorted(([k, pairs(x)] for k, x in v.items()), key=str)
        return sorted(([i + 1, pairs(x)] for i, x in enumerate(v)), key=str) if isinstance(v, list) else v

    return plain(json.loads(call([shutil.which("lua5.4") or "lua", f"{tmp}/show.lua", f"{tmp}/x.lua"]))), pairs(data)


def read_shell(out, tmp, data):
    want = {"_".join(p): text(v) for p, v in leaves(data) if v not in ({}, [])}
    with open(f"{tmp}/x.sh", "wb") as f:
        f.write(out)
    show = "".join(f"printf '%s\\0' \"${n}\"\n" for n in want)
    got = call(["sh", "-euc", f". {tmp}/x.sh\n{show}"]).decode().split("\0")[:-1]
    return dict(zip(want, numbers(got, list(want.values())))), want


# Data that a format can hold.

def without(v):
    """`${a}` is code in hcl, xml has no empty lists"""
    if isinstance(v, dict):
        return {k: without(x) for k, x in v.items()}
    return [without(x) for x in v] or "x" if isinstance(v, list) else re.sub(r"\$+\{", "{", v) if isinstance(v, str) else v


def value(rnd, depth, keys, null=True):
    kind = rnd.random()
    if depth and kind < 0.2:
        return {rnd.choice(keys): value(rnd, depth - 1, keys, null) for _ in range(rnd.randint(0, 3))}
    if depth and kind < 0.35:
        return [value(rnd, depth - 1, keys, null) for _ in range(rnd.randint(0, 3))]
    if kind < 0.75:
        return rnd.choice(STRINGS) + (rnd.choice(STRINGS) if rnd.random() < 0.3 else "")
    return rnd.choice([True, False, rnd.randint(-9, 99), rnd.randint(-2**63, 2**63 - 1), round(rnd.uniform(-9, 9), rnd.randint(1, 9)),
                       rnd.uniform(-1, 1) * 10 ** rnd.randint(-9, 12), None if null else 0])


def tree(keys, null=True, depth=2):
    return lambda rnd: {f"k{i}": value(rnd, depth, keys, null) for i in range(150)}


def table(rnd):
    head = rnd.sample([k for k in KEYS if k], 4)
    return [{k: value(rnd, 0, KEYS) for k in head} for _ in range(100)]


def sections(rnd):
    plain = [s for s in STRINGS if re.fullmatch(r"[\w./-]+( \w+)*", s, re.A)]
    return {f"s{i}": {k: rnd.choice([rnd.choice(plain), rnd.randint(0, 99), True, None]) for k in rnd.sample(NAMES, 3)} for i in range(50)}


# name: format for uq, what reads it, what it needs, data, expression
FORMATS = {
    "json": ("json", read_json, "jq", tree(KEYS), "."),
    "yaml": ("yaml", read_yaml, None, tree(KEYS), "."),
    "yaml -P": ("yaml", read_yaml, None, tree(KEYS), '... style = ""'),
    "kyaml": ("kyaml", read_yaml, None, tree(KEYS), "."),
    "toml": ("toml", read_toml, None, tree(KEYS, null=False), "."),
    "hcl": ("hcl", read_hcl, None, lambda rnd: without(tree(KEYS)(rnd)), '(.. | select(kind == "map")) style = "flow"'),
    "xml": ("xml", read_xml, "xmllint", lambda rnd: without(tree(NAMES)(rnd)), '{"r": .}'),
    "csv": ("csv", read_csv, None, table, "."),
    "tsv": ("tsv", read_tsv, None, table, "."),
    "ini": ("ini", read_ini, None, sections, "."),
    "props": ("props", read_props, "java", tree(NAMES), "."),
    "lua": ("lua", read_lua, "lua", tree(KEYS, null=False), "."),
    "shell": ("shell", read_shell, "sh", tree(NAMES), "."),
}


def same(a, b):
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(map(same, a, b))
    if type(a) in (int, float) and type(b) in (int, float):
        return a == b or abs(a - b) <= 1e-15 * max(abs(a), abs(b))
    return type(a) is type(b) and a == b


def check(binary, name, data, tmp, count, found):
    """Halves the data until only what goes wrong is left."""
    output, read, _, _, expr = FORMATS[name]
    p = subprocess.run([binary, "-p", "json", "-o", output, expr], input=json.dumps(data).encode(), capture_output=True, timeout=60)
    if p.returncode:
        kind, why = "refused", p.stderr.decode(errors="replace").strip()
    else:
        try:
            got, want = read(p.stdout, tmp, data)
            kind, why = ("same", "") if same(got, want) else ("different", f"{got!r}\n  not  {want!r}")
        except Invalid as e:
            kind, why = "invalid", str(e)
        if name == "hcl" and kind == "same":
            back = subprocess.run([binary, "-p", "hcl", "-o", "json", "."], input=p.stdout, capture_output=True, timeout=60)
            if back.returncode or not same(json.loads(back.stdout), data):
                kind, why = "read in another way", (back.stdout + back.stderr).decode(errors="replace")
    if kind == "same" or len(data) == 1:
        count[kind] += len(data)
        if kind != "same":
            found.append((kind, data, p.stdout, why))
        return
    items = list(data.items()) if isinstance(data, dict) else data
    for half in (items[: len(items) // 2], items[len(items) // 2:]):
        check(binary, name, dict(half) if isinstance(data, dict) else half, tmp, count, found)


def blocks(binary, tmp):
    """a whole configuration for terraform"""
    p = subprocess.run([binary, "-o", "hcl", "."], input=CONFIG.encode(), capture_output=True, check=True)
    again = subprocess.run([binary, "-p", "hcl", "-o", "hcl", "."], input=p.stdout, capture_output=True, check=True)
    if again.stdout != p.stdout:
        raise Invalid(f"reading and writing it again makes {again.stdout.decode()}")
    with open(f"{tmp}/main.tf", "wb") as f:
        f.write(p.stdout)
    call([terraform(), "init", "-no-color"], cwd=tmp)
    call([terraform(), "validate", "-no-color"], cwd=tmp)


def main():
    args = [a for a in sys.argv[1:] if a != "--all"]
    if not args:
        sys.exit(__doc__)
    binary, seed, wanted = os.path.abspath(args[0]), int((args[1:] or ["1"])[0]), args[2:] or list(FORMATS)
    failed = False
    for name in wanted:
        _, _, tool, make, _ = FORMATS[name]
        if tool and not (shutil.which(tool) or tool == "lua" and shutil.which("lua5.4")):
            print(f"{name}: skipped, no {tool}")
            failed |= "--all" in sys.argv
            continue
        count, found = collections.Counter(), []
        with tempfile.TemporaryDirectory() as tmp:
            check(binary, name, make(random.Random(seed)), tmp, count, found)
        bad = [f for f in found if f[0] != "refused"]
        print(f"{name}: " + ", ".join(f"{n} {kind}" for kind, n in count.items()))
        for kind, data, out, why in bad[:6]:
            print(f"  {json.dumps(data, ensure_ascii=False)[:300]}\n  {kind}: {out[:300]!r}\n  {why[:600]}")
        for why in sorted({f[3] for f in found if f[0] == "refused"})[:6]:
            print(f"  refused: {why[:200]}")
        failed |= bool(bad) or not count["same"]
    if "hcl" in wanted:
        with tempfile.TemporaryDirectory() as tmp:
            try:
                blocks(binary, tmp)
                print("terraform validate: ok")
            except Invalid as e:
                failed = True
                print(f"terraform validate: {e}")
    sys.exit(failed)


if __name__ == "__main__":
    main()
