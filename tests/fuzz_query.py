#!/usr/bin/env python3
"""Run uq and the real yq on random expressions until they differ: fuzz_query.py BINARY [SECONDS] [SEED] [OP_FILTER]

OP_FILTER is a comma list like map,|=,style=,index. Every expression then has at least one of them."""
import collections, json, os, random, re, shlex, sys, time
from concurrent.futures import ThreadPoolExecutor
import fetch
from run import HERE, UNSUPPORTED, argv, execute, verdict

TIMEOUT = 4
ENV = {"NAME": "cat", "NUM": "3", "MAP": "{a: 1, b: [x]}"}
FLAGS = ["ea", "-o json", "-o json -I 0", "-N", "-r=false", "-P", "--yaml-fix-merge-anchor-to-spec", "-I4", "-0", "-e", "-C"]
DOCS = [
    """# about
name: web  # the name
replicas: 3
labels: {app: web, tier: "front end"}
spec:
  # all of them
  containers:
    - name: nginx
      image: nginx:1.25
      ports: [80, 443]
      env:
        - name: LOG_LEVEL
          value: debug
        - {name: EMPTY, value: ''}
    - name: sidecar
      image: 'busybox'
      args: ["-c", "sleep 1"]
  # after the list
# the end
""",
    """base: &base
  restart: always
  ports: [1, 2]
extra: &extra {cpu: 2, restart: no}
web:
  <<: *base
  image: web
db:
  <<: [*base, *extra]
  ports: *base
  cpu: 0.5
copy: *extra
list: [&x one, *x, two]
""",
    """- name: Ann
  age: 31
  born: 1994-02-03
  tags: [a, b]
- name: bob  # not Bob
  age: 7
  born: 2019-11-30T08:15:00Z
  tags: []
- name: Cid
  age: 31
  born: null
  tags: [b, c, a]
""",
    """int: 42
neg: -7
zero: 0
float: 3.14
exp: 1e3
hex: 0xFF
oct: 0o17
under: 1_000
big: 12345678901234567890
yes: true
no: False
none: ~
empty:
text: "12"
version: 1.10
""",
    """single: 'it''s'
double: "tab\\there \\u00e9"
plain: some words here
literal: |
  line one
    line two

  line three
folded: >-
  folded text
  goes on

  here
"quoted key": ' padded '
key with spaces: a-b_c.d
dots.in.key: x/y
été: 😀 smile
""",
    """a: {}
b: []
c: {d: {}, e: [[], [{}]]}
f: ""
g: null
""",
    """!thing
a: !!str 12
b: !custom {x: 1, y: !other z}
c: !!int "3"
d: !!float 2
e: !list [1, !x 2]
""",
    """# first
a: 1
b: [x, y]
---
# second
a: 2
c: cat
---
- 3
- a: 3
...
""",
    """[{key: a, value: 1}, {key: b, value: {c: d}}, {key: c, value: [2]}]
""",
    """rows:
- [id, name]
- [1, one]
- [2, two words]
objects:
- {id: 1, name: one}
- {id: 2, extra: true}
numbers: [5, 3, 10, 3, -1, 2.5]
words: [pear, apple, Fig, apple, "10", banana]
mixed: [b, 2, null, true, a, 1.5, [z], {k: v}]
""",
    """json: '{"a": [1, null], "b": "c"}'
yaml: |
  a: 1  # one
  b: [x, y]
props: "a.b = 1\\na.c = two"
csv: "id,name\\n1,cat\\n2,dog"
xml: <cat legs="4"><name>Tom</name></cat>
base64: aGVsbG8gd29ybGQ=
uri: a%20b%26c
path: .b
list: a; b; c
template: Hi ${NAME}
""",
    """start: 2021-01-01T03:10:00Z
end: 2022-12-31T23:59:59+02:00
day: 2020-02-29
custom: 05-Mar-2019
unix: 1675301929
events: [2020-01-02, 2019-05-06T07:08:09Z, 2021-12-01]
""",
    """- cat
- dog
- goat
- horse
- 5
""",
    """a:
  # above b
  b:
    c: &anchor deep  # beside c
    d: *anchor
  # below b

e:
- 1  # one
# between
- 2
- f: 3
""",
]

# one table per kind of expression, a row is: weight, letters from kinds() it fits (* is any), text => value after it.
# holes are filled in later: <x> any expression, <a> the same in brackets if needed, <p> a path in the document, <num> <str>
# <seq> <map> <box> <date> something of that type, <pnum> <pstr> .. a path to one, else a table, WORDS or Maker.hole_NAME.
# <item.x> is an <x> for one item of the value, <0.x> for the value of the first hole. in python v is the value, h the holes.
GRAMMAR = r"""
step => v
  26  *  <edit>
  9   *  <cond> => True
  12  *  <math> => h[0]
  12  *  <about> => h[0]
  6   *  <encode> => "a"
  5   *  <decode> => h[0]
  1   *  <clock> => h[0]
  60  dy <clock> => h[0]
  8   r  <encode> => "a"
  5   r  <decode> => h[0]
  2   *  <lit> => h[0]
  3   *  (<a>, <a>) => h[0]
  5   *  [<x>] => [h[0]]
  2   *  [<a>, <a>] => h
  4   *  {<name>: <a>} => {h[0]: h[1]}
  2   *  {<name>: <a>, <name>: <a>} => {h[0]: h[1], h[2]: h[3]}
  1   m  {<pstr>: <a>} => {h[0]: h[1]}
  .3  *  <name>: <a>
  2   *  ..
  1   *  ...
  1   *  [..] => [v]
  1   *  .. | select(<deep.safe>)
  .5  *  [... | select(<deep.safe>)] => [v]
  4   c  .[] | select(<item.cond>) => some(v)
  5   c  keys => keys(v)
  4   c  to_entries => [{"key": k, "value": v[k]} for k in keys(v)]
  20  e  from_entries => {str(e["key"]): e["value"] for e in v}
  5   c  with_entries(<entry.edit>)
  9   s  map(<item.x>) => [h[0]] * len(v)
  4   s  [.[] | <item.a>] => [h[0]] * len(v)
  5   c  map_values(<item.x>) => dict.fromkeys(v, h[0]) if isinstance(v, dict) else [h[0]] * len(v)
  6   s  filter(<item.cond>)
  7   f  sort
  5   s  sort_by(<item.p>)
  1   s  sort_by(<item.p>, <item.p>)
  1   s  sort_by(<item.p>) | reverse
  4   s  unique
  3   s  unique_by(<item.a>)
  4   s  group_by(<item.p>) => [v]
  3   s  reverse
  3   s  flatten => flat(v)
  1   s  flatten(1) => flat(v)
  5   f  min => v[0]
  5   f  max => v[0]
  .5  c  first => some(v)
  2   c  first(<item.cond>) => some(v)
  6   f  join(<separator>) => "a b"
  4   c  pick(<keys>)
  3   c  omit(<keys>)
  5   g  pivot => [v]
  4   s  array_to_map => dict(enumerate(v))
  1   c  .[] | split_doc => some(v)
  4   st .[<int>:<int>]
  2   st .[<int>:]
  2   st .[:<int>]
  3   t  upcase
  3   t  downcase
  3   t  trim
  5   t  split(<separator>) => v.split()
  7   t  sub(<regex>, <replacement>)
  4   t  match(<regex>) => {"string": "a", "offset": 0, "length": 1, "captures": []}
  2   t  [match(<regex>; "g")] => [{"string": "a", "offset": 0, "length": 1, "captures": []}]
  3   t  capture(<regex>) => {"a": "b"}
  8   ni to_number => 1
  3   *  to_string => "a"
  4   *  "it is \(<plain>)" => "a"
  1   *  "\(<plain>)-\(<plain>)" => "a"
  1   *  <pbox>[] as $i ireduce ([]; . + $i) => h[0]
  1   *  <pbox>[] as $i ireduce ({}; .[$i | <reach>] = $i) => h[0]
  .3  *  <pbox>[] as $i ireduce (<zero>; <sum>) => h[0]
  3   f  .[] as $i ireduce (0; . + $i) => 1
  1   c  .[] as $i ireduce ({}; .[$i | key] = $i)
  1   *  <p> as $v | $v => h[0]
  1   *  <p> as $v | [$v, <a>] => h
  1   *  (<p>, <p>) as $v | {<name>: $v} => {h[2]: h[0]}
  3   *  if <cond> then <a> else <a> end => h[1]
  1   *  if <cond> then <a> elif <cond> then <a> else <a> end => h[1]
  1   *  if <cond> then <a> end => h[1]
  2   *  eval(<quoted>) => h[0]
  .4  *  (<cond> or error(<str>)) => True
  1   *  strenv(NAME) => "cat"
  1   *  env(NUM) => 3
  1   *  env(MAP) => {"a": 1, "b": ["x"]}
  1   t  envsubst
  .5  *  "I am ${NAME} ${NONE-none}" | envsubst => "a"
  .5  *  "I am ${NAME} ${NONE}" | envsubst(<unset>) => "a"
edit => v
  12  *  <lhs> = <a>
  9   *  <lhs> |= <0.change>
  1   *  <lhs> =c <a>
  1   *  <lhs> |=c <0.change>
  3   *  <pnum> += <num>
  3   *  <pstr> += <str>
  3   *  <pseq> += <a>
  2   *  <pseq> += <seq>
  2   *  <pmap> += <map>
  2   *  <pnum> -= <num>
  2   *  <pseq> -= <0.part>
  2   *  <pnum> *= <num>
  3   *  <pmap> *= <map>
  2   *  <pbox> *=<mode> <0.like>
  8   *  del(<lhs>)
  1   *  del(<p>, <p>)
  7   *  select(<cond>)
  4   *  with(<p>; <0.edit>)
  2   *  with(<pbox>[]; <0.item.edit>)
  3   m  sort_keys(.)
  1   *  sort_keys(<p>)
  1   *  sort_keys(..)
  4   *  explode(.)
  1   *  explode(<p>)
  4   *  <lhs> style=<style>
  1   *  <lhs> style |= <style>
  1   *  ... style=""
  1   *  .. style=<style>
  3   *  <lhs> tag=<tag>
  2   *  <lhs> anchor=<name>
  2   *  <lhs> alias=<name>
  3   *  <lhs> line_comment=<a>
  3   *  <lhs> head_comment=<str>
  2   *  <lhs> foot_comment=<str>
  1   *  <lhs> line_comment |= <0.about>
  1   *  <lhs> comments=<str>
  1   *  <lhs> comments |= <str>
  2   *  ... comments=""
  3   *  setpath(<route>; <a>)
  2   *  delpaths([<route>])
  1   *  delpaths([<route>, <route>])
  2   *  (<p> as $v | <lhs> = $v)
  2   *  (<p> ref $r | $r = <a>)
  1   *  (<p> ref $r | $r style=<style>)
  1   *  <lhs> = (if <cond> then <a> else <a> end)
lhs => h[0]
  40  *  <p>
  7   *  <pmap><fresh> => None
  3   *  (<p>, <p>)
  2   *  (.. | select(<deep.safe>)) => some(v)
  2   *  (<pbox>[] | select(<0.item.cond>)) => some(h[0])
  2   *  (<p> | key) => "a"
  1   *  (<p> // <p>)
cond => True
  9   *  <p> == <0.equal>
  3   *  <p> != <0.equal>
  1   *  <a> == <a>
  3   *  <num> > <num>
  2   *  <num> < <num>
  1   *  <num> >= <num>
  1   *  <num> <= <num>
  1   *  <str> > <str>
  2   d  . >= <date>
  3   *  <p>
  5   c  has(<key>)
  3   *  (<cond> and <cond>)
  3   *  (<cond> or <cond>)
  3   *  (<cond> | not)
  5   t  test(<regex>)
  3   *  (<pstr> | test(<0.regex>))
  2   t  startswith(<bit>)
  2   t  endswith(<bit>)
  2   t  contains(<bit>)
  3   c  contains(<like>)
  1   *  (<p> | contains(<0.like>))
  4   s  any
  4   s  all
  4   s  any_c(<item.cond>)
  4   s  all_c(<item.cond>)
  5   *  <safe>
safe => True
  4   *  . == <equal>
  3   *  tag == <tag>
  2   *  kind == <kind>
  1   *  is_key
  1   *  . != null
  1   *  style == <style>
  1   *  anchor != ""
  1   *  has(<key>)
  1   *  (path | length) > 1
  1   *  line_comment == <str>
math => h[0]
  4   *  <num> + <num>
  4   *  <str> + <str>
  1   *  <str> + <num>
  2   *  <seq> + <seq>
  2   *  <seq> + <a>
  2   *  <map> + <map>
  3   *  <num> - <num>
  2   *  <seq> - <0.part>
  3   *  <num> * <num>
  1   *  <str> * 3
  3   *  <map> * <map>
  4   *  <pbox> *<mode> <0.like>
  1   *  <pbox> *<mode> <box>
  2   *  <num> / <num>
  1   *  <str> / <str> => ["a", "b"]
  2   *  <num> % <num>
  5   *  <p> // <a>
  2   *  <p><fresh> // <a> => h[2]
about => "a"
  5   *  length => 1
  4   *  tag
  1   *  type
  2   *  kind
  2   *  style
  1   *  anchor
  1   *  alias
  2   *  line_comment
  2   *  head_comment
  1   *  foot_comment
  4   *  path => ["a"]
  1   *  path | join(".")
  4   *  key
  1   *  is_key => True
  3   *  parent => v
  1   *  parent(2) => v
  1   *  parent(-1) => v
  1   *  parents => [v]
  1   *  root => v
  2   *  line => 1
  1   *  column => 1
  1   *  di => 0
  1   *  document_index => 0
  1   *  fi => 0
  1   *  file_index => 0
  1   *  filename
encode => "a"
  3   *  to_json
  3   *  @json
  1   *  to_json(1)
  3   *  to_yaml
  1   *  @yaml
  1   *  to_yaml(4)
  2   *  to_props
  1   *  @props
  4   fr @csv
  3   fr @tsv
  1   fr to_csv
  1   fr to_tsv
  2   m  to_xml
  1   m  to_xml(1)
  1   m  @xml
  5   t  @base64
  1   t  @base64url
  3   t  @uri
  3   t  @sh
decode => v
  1   *  to_json | from_json
  1   *  to_yaml | from_yaml
  1   m  to_props | from_props
  1   m  to_xml | from_xml
  2   r  @csv | @csvd
  1   r  @tsv | @tsvd
  2   t  @base64 | @base64d
  1   t  @base64url | @base64urld
  1   t  @uri | @urid
  2   t  from_yaml
  .5  *  "{\"a\": [1, 2.0, null]}" | from_json => {"a": [1, 2.0, None]}
  .5  *  "a: 1 # x\nb: [c]" | from_yaml => {"a": 1, "b": ["c"]}
  .5  *  "a,b\n1,x y\n2," | from_csv => [{"a": 1, "b": "x y"}]
  .5  *  "a.b = 1\n# x\na.c = y" | from_props => {"a": {"b": "1", "c": "y"}}
  .5  *  "<a x=\"1\"><b>2</b><b/></a>" | from_xml => {"a": {"b": ["2", None]}}
clock => v
  9   d  tz(<zone>)
  9   d  format_datetime(<layout>) => "a"
  9   d  . + <span>
  9   d  . - <span>
  7   d  to_unix => 1
  9   n  from_unix => "2020-01-01T00:00:00Z"
  4   n  from_unix | tz(<zone>) => "2020-01-01T00:00:00Z"
  2   *  <pdate> += <span>
  2   *  <pdate> -= <span>
  2   *  <pdate> |= format_datetime(<layout>)
  1   *  <date> | tz(<zone>) | format_datetime(<layout>) => "a"
  30  y  with_dtf("02-Jan-2006"; . + <span>)
  30  y  with_dtf("02-Jan-2006"; format_datetime(<layout>)) => "a"
  9   y  with_dtf("02-Jan-2006"; to_unix) => 1
  1   *  with_dtf("Monday, 02-Jan-06 at 3:04PM MST"; "Saturday, 15-Dec-01 at 2:59AM GMT" | tz(<zone>)) => "a"
files => v
  5   *  select(fi == 0) * select(fi == 1)
  3   *  select(fi == 0) *<mode> select(fi == 1)
  3   *  . as $i ireduce ({}; . * $i)
  1   *  . as $i ireduce ({}; . *<mode> $i)
  1   *  [.] => [v]
  1   *  select(di == 0)
  1   *  select(filename == "sample.yml")
  2   *  (select(fi == 0) | <p>) = (select(fi == 1) | <a>)
  1   *  select(fi == 0) + select(fi == 1)
  1   *  select(fi == 0) | <x> => h[0]
"""
WORDS = {
    "name": ['"cat"', '"x1"', '"foo"', '"big_dog"'],
    "style": ['"double"', '"single"', '"flow"', '"literal"', '"folded"', '"tagged"', '""'],
    "tag": ['"!!str"', '"!!int"', '"!!map"', '"!!seq"', '"!!null"', '"!!bool"', '"!!float"', '"!mine"'],
    "kind": ['"scalar"', '"map"', '"seq"', '"alias"'],
    "mode": ["+", "?", "n", "d", "c", "+d", "?+", "nd", "+n"],
    "int": ["0", "1", "2", "-1", "-2", "3"],
    "zone": ['"UTC"', '"Australia/Sydney"', '"America/New_York"', '"Asia/Kolkata"'],
    "layout": ['"2006-01-02"', '"Monday, 02-Jan-06 at 3:04PM"', '"15:04:05.000 MST"', '"Jan _2 2006 -0700"'],
    "span": ['"3h"', '"1h30m"', '"24h"', '"90s"', '"-15m"'],
    "separator": ['", "', '" "', '"; "', '"-"', '""', '"."', '","'],
    "replacement": ['"X"', '""', '"${1}r"', '"$1"', '"[$0]"', '"a b"'],
    "zero": ["0", '""', "{}", "[]", "null"],
    "sum": [". + $i", ". * $i", ". + [$i]", "$i"],
    "reach": ["key", "path | .[-1]", "tag", ". | to_string"],
    "fresh": [".new", ".new.deep", '["a new one"]', "[1]", ".new[0]"],
    "unset": ["ne", "nu", "nu,ff", "ne, nu"],
    "raw": ["0x1F", "1e3", "~", "TRUE", r'"\t"', r'"a\\b"', "-0", "007", "1.50"],
}
VALUES = [0, 1, 2, -3, 10, 2.5, True, False, None, "", "cat", "a b", "12", "é", "x\ny", "2021-03-04T05:06:07Z", "2020-02-29",
          [], {}, [1, "a"], ["b"], {"a": 1}, {"b": {"c": [2]}}]
TYPES = {"num": "n", "str": "t", "seq": "s", "map": "m", "date": "d", "box": "c"}
HOLE = re.compile(r"<[a-z0-9.]+>")
PLAIN = re.compile(r"[^ ;}{:\[\],|.()=\n!\"'?*\\]+")
STRING = r'"(?:\\.|[^"\\])*"'
OPERATOR = re.compile(rf"""(?P<string>{STRING}) | \$[\w-]+ | -?\d[\w.]* | (?:str)?env\(\w+\) | (?P<dots>\.\.\.?)
    | (?P<path>\.(?:"[^"\ ]+"|[^\ ;}}{{:\[\],|.()=\n!]+))
    | (?P<attribute>\b(?:style|tag|type|anchor|alias|comments|(?:line|head|foot)_?[cC]omment)\s*(?:\|=|=(?!=)))
    | (?P<word>@?[a-zA-Z_]\w*)
    | (?<=[\w"\]).?])(?: (?P<splat>\[\]) | (?P<slice>\[[^\[\]"]*:[^\[\]"]*\]) | (?P<index>\[) )
    | (?P<symbol>\|=c?|==|!=|>=|<=|//|\+=|-=|\*=?[+?cdn]*|=c?|[-+/%|,<>{{\[])""", re.X | re.S)
SYMBOLS = {"|": "pipe", ",": "union", "{": "object", "[": "collect"}


class Skip(LookupError):
    """nothing in the document fits"""


def keys(v):
    return list(v) if isinstance(v, dict) else list(range(len(v)))


def some(v):
    return v[keys(v)[0]]


def flat(v):
    return [x for item in v for x in (item if isinstance(item, list) else [item])]


def kinds(v):
    """letters: map, seq, c with something in it, f only scalars, g only maps or only seqs, r rows of scalars, e entries,
    text, i text with a number, date, y a date in another format, n number, bool, z null"""
    if isinstance(v, bool) or v is None:
        return "z" if v is None else "b"
    if isinstance(v, (int, float)):
        return "n"
    if isinstance(v, str):
        forms = {"d": r"\d{4}-\d\d-\d\d(T.*)?", "ty": r"\d\d-[A-Z][a-z]{2}-\d{4}", "ti": r"-?\d+(\.\d+)?", "t": ".*"}
        return next(k for k, form in forms.items() if re.fullmatch(form, v, re.S))
    if isinstance(v, dict) or not v:
        return ("m" if isinstance(v, dict) else "s") + ("c" if v else "")
    types = {type(x) for x in v}
    table = types in ({dict}, {list}) and all(x and not {dict, list} & {*map(type, x.values() if type(x) is dict else x)} for x in v)
    entries = types == {dict} and all({"key", "value"} <= x.keys() for x in v)
    return "sc" + ("" if types & {dict, list} else "f") + ("g" if types in ({dict}, {list}) else "") + "r" * table + "e" * entries


def walk(v, path=()):
    yield path, v
    if isinstance(v, (dict, list)) and len(path) < 6:
        for k in keys(v):
            yield from walk(v[k], (*path, k))


TABLES, NAMES = {}, {}


def read_grammar():
    for line in GRAMMAR.strip().split("\n"):
        text, _, after = line.partition(" => ")
        if line[0] != " ":
            rows, usual = TABLES.setdefault(text, []), after
            continue
        weight, fits, text = text.split(None, 2)
        bare = HOLE.sub(")", text)
        for word in re.findall(r"@?[a-z]\w+", re.sub(STRING, "", bare)):
            if word not in ("null", "then", "elif", "else", "end"):
                NAMES[plain_name(word)] = word
        rows.append((fits, float(weight), text, eval(f"lambda v, h: {after or usual}"), operators(bare)))


def plain_name(word):
    return word.replace("_", "").lower()


def operators(text):
    found = set()
    for m in OPERATOR.finditer(text):
        kind, part = m.lastgroup, m[0]
        if kind == "string" and r"\(" in part:
            found.add("interpolation")
        elif kind == "path":
            found.add("glob" if "*" in part else "traverse")
        elif kind == "attribute":
            found.add(NAMES[plain_name(re.match(r"\w+", part)[0])] + "=")
        elif kind == "word" and plain_name(part) in NAMES:
            found.add(NAMES[plain_name(part)])
        elif kind in ("splat", "slice", "index"):
            found.add(kind)
        elif kind == "symbol" and part[0] == "*":
            base = "*=" if part.startswith("*=") else "*"
            found |= {base} | {"*" + flag for flag in part[len(base):]}
        elif kind in ("dots", "symbol"):
            found.add(SYMBOLS.get(part, part))
        elif kind is None and "env(" in part:
            found.add(part.split("(")[0])
    return found


read_grammar()


# an expression is a tree of (texts, holes): the text around the holes and what is in them
def leaf(text):
    return [text], []


# `.a+1`, `.a*2`, `.a-=1` and `.a>1` calculate and compare, `."a b"` is a key and `."a` an error, `first` works alone, but not `first()`
DIFFERENT = re.compile(r'''\.[^\s;{}:\[\],|.()=!"]*([+<>/%]|-=|\*["$(\d=+])|\."(?![^"\s]+")|\bfirst\b(?!\s*\(\s*[^\s)])''')
with open(os.path.join(os.path.dirname(HERE), "src", "query", "words.blood"), encoding="utf-8") as f:
    WORDS = [name.rstrip("(").replace("?", "_?") for name in re.findall(r'name: "([^"@]+)"', f.read())]
WORD = re.compile("|".join([*WORDS, "if|then|elif|else|end|c", "(?i:true|false|null)"]))
# yq writes a row with one empty cell as an empty line and can't read it again
LOST_ROW = re.compile(r"(@[ct]sv\b|to_[ct]sv).*(@[ct]svd|from_[ct]sv)", re.S)
# null is `<n>null</n>` for yq, reading that again gives a text, uq gives null
NULL_IN_XML = re.compile(r"(@xml\b|to_xml).*(@xmld|from_xml)", re.S)
# `[{}, {}] | .[] | key | [del(.)]` gives 0 for both in yq
DELETED_KEY = re.compile(r"\bkey\b.*\bdel\(\s*\.\s*\)", re.S)
# `327663360` is `3.2766336e+08` in yq
LONG_NUMBER = re.compile(r"/.*\blength\b", re.S)
# with it yq finds a merged key again that another one has replaced
SPLIT_MERGE = re.compile(r"split_?doc", re.I)


def on_purpose(expr):
    """whether uq reads it differently from yq on purpose"""
    inner = [m[0][1:-1].replace('\\"', '"') for m in re.finditer(STRING, expr)] if "eval" in expr else []
    if any(map(DIFFERENT.search, [expr, *inner])) or DELETED_KEY.search(expr):
        return True
    # `keysdel` is not `keys` and `del`
    words = re.findall(r"(?<![\w.$@+?-])(?:(?<!\*)|(?![cdn]))[A-Za-z_]\w*", re.sub(STRING, '""', expr))
    return not all(WORD.fullmatch(w) for w in words)


def render(tree):
    texts, holes = tree
    return texts[0] + "".join(render(h) + text for h, text in zip(holes, texts[1:]))


def quote(s):
    for old, new in (("\\", "\\\\"), ('"', '\\"'), ("\n", "\\n"), ("\t", "\\t"), ("\r", "\\r")):
        s = s.replace(old, new)
    return f'"{s}"'


def literal(v):
    if not isinstance(v, (dict, list)):
        return leaf(quote(v) if isinstance(v, str) else json.dumps(v))
    ends = "{}" if isinstance(v, dict) else "[]"
    parts = [([quote(k) + ": ", ""], [literal(x)]) for k, x in v.items()] if isinstance(v, dict) else [literal(x) for x in v]
    while len(parts) > 1:
        parts[-2:] = [(["", ", ", ""], parts[-2:])]
    return ([ends[0], ends[1]], parts) if parts else leaf(ends)


def bracket(tree):
    outside = re.sub(STRING + r"|\(.*\)|\[.*\]|\{.*\}", "", render(tree), flags=re.S)
    return (["(", ")"], [tree]) if re.search(r"[\s|,+*/%=]", outside) else tree


class Maker:
    """makes expressions that fit a value, each part comes with the value it has, or one like it"""

    def __init__(self, rnd, wanted):
        self.rnd, self.wanted = rnd, wanted

    def chance(self, p):
        return self.rnd.random() < p

    def row(self, table, v, depth):
        have, odd = kinds(v) + "*", self.chance(.02)
        rows = [r for r in TABLES[table] if odd or any(k in have for k in r[0])]
        weights = [r[1] * (40 if depth > 0 and self.wanted & r[4] else 1) for r in rows]
        for _ in range(9):
            _, _, text, after, _ = self.rnd.choices(rows, weights)[0]
            try:
                return self.fill(text, after, v, depth)
            except (AttributeError, LookupError, TypeError, ValueError):
                pass  # it does not fit after all
        raise Skip

    def fill(self, text, after, v, depth):
        holes, values = [], []
        for name in HOLE.findall(text):
            *views, kind = name[1:-1].split(".")
            here = v
            for view in views:
                here = values[int(view)] if view.isdigit() else self.view(view, here)
            tree, value = self.hole(kind, here, depth - 1)
            holes.append(tree)
            values.append(value)
        if "><" in text and render(holes[0]) == ".":
            holes[0] = leaf("" if render(holes[1])[0] == "." else ".")
        value = after(v, values)
        if HOLE.fullmatch(text):
            return holes[0], value
        if self.chance(.05) and re.fullmatch(r"\(([^()]|\([^()]*\))*\)", text):
            text = text[1:-1]
        if self.chance(.03):
            text = re.sub(r" ([|,=+*/%<>-]+) ", r"\1", text)
        if self.chance(.1):
            text = re.sub(r"\b(?!any_c|all_c|with_dtf|format_)([a-z]+)_(?=[a-z])", r"\1", text)
        return (HOLE.split(text), holes), value

    def view(self, name, v):
        if name == "deep":
            return self.rnd.choice(list(walk(v)))[1]
        if "c" not in kinds(v):
            raise Skip
        k = self.rnd.choice(keys(v))
        return v[k] if name == "item" else {"key": k, "value": v[k]}

    def hole(self, name, v, depth):
        if name in TABLES:
            return self.row(name, v, depth)
        if name in WORDS:
            text = self.rnd.choice(WORDS[name])
            return leaf(text), text.strip('"')
        if name in TYPES:
            return self.typed(TYPES[name], v, depth)
        if name[1:] in TYPES:
            return self.path_to([p for p in walk(v) if TYPES[name[1:]] in kinds(p[1])], v)
        return getattr(self, "hole_" + name)(v, depth)

    def typed(self, letter, v, depth):
        found = [p for p in walk(v) if letter in kinds(p[1])]
        if found and self.chance(.6):
            return self.path_to(found, v)
        for _ in range(4 if depth > 0 and self.chance(.4) else 0):
            tree, value = self.hole_x(v, depth - 1)
            if letter in kinds(value):
                return bracket(tree), value
        value = self.rnd.choice([x for x in VALUES if letter in kinds(x)])
        return literal(value), value

    def path_to(self, found, v):
        if not found:
            raise Skip
        path, value = self.rnd.choice(found)
        tree = None
        for k in path:
            text = self.part(k, v, tree is None)
            tree, v = (["", text], [tree]) if tree else leaf(text), v[k]
        return tree or leaf("."), value

    def part(self, k, v, start):
        dot, r = "." if start or self.chance(.05) else "", self.rnd.random()
        if r < (.25 if isinstance(v, list) else .07):
            return dot + "[]"
        if isinstance(v, list):
            text = f"{dot}[{k - len(v) if r > .9 else k}]"
        elif r < .11 and PLAIN.fullmatch(k):
            text = f".{k[:self.rnd.randint(1, len(k))]}*"
        elif r < .9 and PLAIN.fullmatch(k):
            text = f".{k}"
        else:
            text = f'."{k}"' if k and self.chance(.4) and not re.search(r'[ "\\]', k) else f"{dot}[{quote(k)}]"
        return text + ("?" if self.chance(.04) else "")

    def hole_p(self, v, depth):
        found = list(walk(v))
        if self.chance(.3):
            found = [p for p in found if "c" in kinds(p[1])] or found
        tree, value = self.path_to(found[1:] if len(found) > 1 and not self.chance(.08) else found, v)
        if self.chance(.04) and render(tree) != ".":
            return (["", self.rnd.choice([".nope", "[9]", "[-9]", ".nope?", ".nope.no"])], [tree]), None
        return tree, value

    def hole_x(self, v, depth):
        tree, value = self.hole_p(v, depth) if self.chance(.6) else (leaf("."), v)
        for _ in range(self.rnd.choice((0, 1, 1, 1, 2, 2, 3)) if depth > 0 else 0):
            try:
                step, value = self.row("step", value, depth)
            except Skip:
                break
            pipe = self.rnd.choice([" | "] * 40 + ["|", " | # then\n  "])
            tree = step if render(tree) == "." and self.chance(.9) else (["", pipe, ""], [tree, step])
        return tree, value

    def hole_a(self, v, depth):
        if depth <= 0 or self.chance(.65):
            return self.hole_p(v, depth) if self.chance(.55) else self.hole_lit(v, depth)
        tree, value = self.hole_x(v, depth)
        return tree if self.chance(.05) else bracket(tree), value

    def hole_change(self, v, depth):
        tree, value = self.row("step", v, depth)
        return bracket(tree), value

    def hole_lit(self, v, depth):
        if self.chance(.1):
            return self.hole("raw", v, depth)
        value = self.rnd.choice(VALUES)
        return literal(value), value

    def hole_equal(self, v, depth):
        if isinstance(v, (dict, list)) or self.chance(.2):
            return self.hole_lit(v, depth)
        if v and isinstance(v, str) and self.chance(.4):
            at = self.rnd.randrange(len(v))
            return leaf(quote(self.rnd.choice([v[:at] + "*", "*" + v[at:], "*" + v[at:at + 2] + "*"]))), v
        return literal(v), v

    def hole_like(self, v, depth):
        value = self.like(v)
        return literal(value), value

    def like(self, v):
        if "c" not in kinds(v):
            return v if self.chance(.8) else self.rnd.choice(VALUES)
        few = self.rnd.sample(keys(v), self.rnd.randint(1, min(2, len(v))))
        return {k: self.like(v[k]) for k in few} if isinstance(v, dict) else [self.like(v[k]) for k in few]

    def hole_part(self, v, depth):
        value = self.rnd.sample(v, self.rnd.randint(0, min(2, len(v))))
        return literal(value), value

    def hole_key(self, v, depth):
        value = self.rnd.choice(keys(v)) if "c" in kinds(v) and self.chance(.9) else "nope"
        return literal(value), value

    def hole_keys(self, v, depth):
        value = self.rnd.sample(keys(v), self.rnd.randint(1, len(v))) + (["nope"] if self.chance(.1) else [])
        return literal(value), value

    def hole_route(self, v, depth):
        value = list(self.rnd.choice(list(walk(v)))[0])
        return literal(value + ["new"] if not value or self.chance(.2) else value), value

    def hole_plain(self, v, depth):
        path, value = self.rnd.choice(list(walk(v)))
        if any(isinstance(k, str) and not PLAIN.fullmatch(k) for k in path):
            raise Skip
        return leaf("".join(f".[{k}]" if isinstance(k, int) else f".{k}" for k in path) or "."), value

    def hole_quoted(self, v, depth):
        tree, value = self.hole_p(v, depth)
        return leaf(quote(render(tree))), value

    def hole_bit(self, v, depth):
        value = v if isinstance(v, str) else "a"
        at, end = sorted((self.rnd.randint(0, len(value)), self.rnd.randint(0, len(value))))
        return literal(self.rnd.choice([value[at:], value[:end], value[at:end]])), value

    def hole_regex(self, v, depth):
        word = self.rnd.choice(re.findall(r"\w+", v if isinstance(v, str) else "") or ["cat"])
        forms = [word, "^" + word[:2], word[-1] + "$", "(?i)" + word.upper(), "[a-z]+", r"(\w)(\w*)", r"\d+", ".$",
                 r"\s", r"(?P<a>\w+)", r"(?P<a>[a-z]+)|(?P<n>\d+)", "[^a]", "(a|b)+", "x?", r"\b\w", "a.*?b"]
        return leaf(quote(self.rnd.choice(forms))), "a"


Case = collections.namedtuple("Case", "flags tree doc doc2")


def recorded(case):
    """the form cases.jsonl has"""
    return {"flags": " ".join(case.flags), "expr": render(case.tree), "doc": case.doc, "doc2": case.doc2, "env": ENV}


def documents(yq, pool):
    """pairs of a text and its documents as python values"""
    with open(os.path.join(HERE, "cases.jsonl"), encoding="utf-8") as f:
        texts = sorted({c[k] for c in map(json.loads, f) for k in ("doc", "doc2") if c.get(k)})
    found = []
    for texts, often in ((DOCS, 40), (texts, 1)):
        results = pool.map(lambda text: execute(yq, {"flags": "-o json -I 0", "expr": ".", "doc": text}, HERE), texts)
        for text, (code, out, _) in zip(texts, results):
            try:
                values = [json.loads(line) for line in out.splitlines()]
            except ValueError:
                continue
            if code == 0 and values:
                found += [(text, values)] * often
    return found


def words(text):
    return re.findall(r"\w+|\s+|.", text, re.S)


def make(maker, docs):
    rnd = maker.rnd
    (doc, values), (doc2, others), kind = rnd.choice(docs), rnd.choice(docs), rnd.random()
    v = rnd.choice(values)
    flags = rnd.sample(FLAGS, rnd.choice((0, 0, 0, 1, 1, 2)))
    if kind < .06:  # no file
        tree, doc, doc2 = (["", " | ", ""], [literal(v), maker.hole_x(v, 3)[0]]), "", ""
    elif kind < .16:  # two files, better the same type in both
        for _ in range(4):
            if kinds(v) != kinds(others[0]):
                doc2, others = rnd.choice(docs)
        tree = maker.row("files", v, 3)[0] if kind < .13 else maker.hole_x(v, 3)[0]
    else:
        tree, doc2 = maker.hole_x(v, 4)[0], ""
    if maker.chance(.03):
        parts = words(render(tree))
        at = rnd.randrange(len(parts))
        parts[at:at + rnd.randint(0, 2)] = rnd.choice(["", rnd.choice(parts), rnd.choice('()[]{}|.,"=-:; ')])
        tree = leaf("".join(parts))
    if "ea" in flags:
        flags.remove("ea")
        flags[:0] = ["ea"] if doc and not doc2 else []
    return Case(flags, tree, doc, doc2)


def cuts(items):
    """the list without some neighbours, big pieces first"""
    size = len(items)
    while size > 0:
        yield from (items[:at] + items[at + size:] for at in range(0, len(items) - size + 1, max(1, size // 4)))
        size = size - 1 if size < 9 else size // 2


def smaller_trees(tree):
    texts, holes = tree
    yield from (*holes, leaf("."), leaf('"a"'), leaf(""))
    for i, inner in enumerate(holes):
        yield from ((texts, [*holes[:i], new, *holes[i + 1:]]) for new in smaller_trees(inner))


SMALLER = [
    lambda c: (c._replace(flags=flags) for flags in cuts(c.flags)),
    lambda c: (c._replace(doc=doc, doc2="") for doc in (c.doc, c.doc2, "")),
    lambda c: (c._replace(tree=tree) for tree in smaller_trees(c.tree)),
    lambda c: (c._replace(doc="".join(lines)) for lines in cuts(c.doc.splitlines(True))),
    lambda c: (c._replace(doc2="".join(lines)) for lines in cuts(c.doc2.splitlines(True))),
    lambda c: (c._replace(tree=leaf("".join(parts))) for parts in cuts(words(render(c.tree)))),
    lambda c: (c._replace(doc="".join(parts)) for parts in cuts(words(c.doc))),
]


def size(case):
    return len(render(case.tree).replace('"a"', ".")) + sum(map(len, [*case.flags, case.doc, case.doc2]))


def check(yq, uq, case, timeout=TIMEOUT):
    row = recorded(case)
    got = execute(uq, row, HERE, timeout)
    if got[0] == UNSUPPORTED:
        return "unsupported", None, got
    want = execute(yq, row, HERE, TIMEOUT)
    if want[0] not in (0, 1) and got[0] in (0, 1, want[0]):
        return "skipped", want, got
    kind = verdict({**row, "exit": want[0], "stdout": want[1]}, *got[:2])
    lost_row = (want[0], got[0]) == (1, 0) and LOST_ROW.search(row["expr"])
    no_text = (want[0], got[0]) == (0, 1) and NULL_IN_XML.search(row["expr"])
    merged = "<<" in case.doc + case.doc2 + row["expr"] and SPLIT_MERGE.search(row["expr"])
    return "different on purpose" if kind == "wrong" and (lost_row or no_text or merged or LONG_NUMBER.search(row["expr"]) or on_purpose(row["expr"])) else kind, want, got


def shrink(yq, uq, case, want, got):
    """a small case that goes wrong with the same exit codes"""
    timeout = 1 if got[0] == "timeout" else TIMEOUT
    until, tried, before = time.time() + 20, set(), None

    def better():
        for new in smaller(case):
            key = str(recorded(new))
            if size(new) < size(case) and key not in tried and time.time() < until:
                tried.add(key)
                kind, *results = check(yq, uq, new, timeout)
                if kind == "wrong" and [r[0] for r in results] == [want[0], got[0]]:
                    return new, *results

    while before != case:
        before = case
        for smaller in SMALLER:
            while new := better():
                case, want, got = new
    return case, want, got


def shell(case, binaries):
    """a line to paste into a shell"""
    row = recorded(case)
    escape = {"\\": "\\\\", "%": "%%", "'": "\\047", "\n": "\\n", "\r": "\\r", "\t": "\\t"}
    files = [f"printf -- '{''.join(escape.get(c, c) for c in row[key])}' >{name}; "
             for key, name in (("doc", "sample.yml"), ("doc2", "another.yml")) if row[key]]
    env = "TZ=UTC " + ("".join(f"{k}={shlex.quote(v)} " for k, v in ENV.items()) if "env" in row["expr"] else "")
    start = 'cd "$(mktemp -d)"; ' + "".join(files) if files else ""
    return f'({start}for y in {shlex.join(binaries)}; do {env}"$y" {shlex.join(argv(row))}; echo "exit $?"; done)'


def main():
    if len(sys.argv) not in (2, 3, 4, 5):
        sys.exit(__doc__)
    uq, yq = os.path.abspath(sys.argv[1]), fetch.yq()
    seconds, seed = float((sys.argv[2:] or ["30"])[0]), int((sys.argv[3:] or ["1"])[0])
    wanted = {NAMES.get(plain_name(op), op) for op in "".join(sys.argv[4:]).split(",") if op}
    known = {"glob", "traverse", "*+", "*?", "*n", "*d", "*c"}.union(*(row[4] for rows in TABLES.values() for row in rows))
    if wanted - known:
        sys.exit(f"no operator {' '.join(sorted(wanted - known))}, there are {' '.join(sorted(known))}")
    count, unsupported, same = collections.Counter(), collections.Counter(), set()
    end, found = time.time() + seconds, {}

    def like(ops, codes):
        """how many of those found go wrong the same way with no other operators"""
        return sum(o <= ops and c == codes for o, c in found)

    with ThreadPoolExecutor(os.cpu_count()) as pool:
        docs, maker = documents(yq, pool), Maker(random.Random(seed), wanted)
        while time.time() < end and sum(like(*key) == 1 for key in found) < 10:
            cases, wrong = [], []
            while len(cases) < 300:
                case = make(maker, docs)
                if not wanted or wanted & operators(render(case.tree)):
                    cases.append(case)
            for case, (kind, want, got) in zip(cases, pool.map(lambda case: check(yq, uq, case), cases)):
                count[kind] += 1
                used = operators(render(case.tree))
                if kind == "same":
                    same |= used
                elif kind == "unsupported":
                    unsupported.update(used)
                elif kind == "wrong":
                    wrong.append((like(used, (want[0], got[0])) > 0, size(case), len(wrong), (case, want, got)))
            wrong.sort()
            todo = [job for seen, _, _, job in wrong if not seen][:8] or [job for *_, job in wrong[:2]]
            for case, want, got in pool.map(lambda job: shrink(yq, uq, *job), todo):
                found.setdefault((frozenset(operators(render(case.tree))), (want[0], got[0])), (case, want, got))
    for _, (case, want, got) in sorted(found.items(), key=lambda f: (like(*f[0]), size(f[1][0])))[:10]:
        print(shell(case, [yq, uq]))
        print(f"  yq   exit {want[0]} {want[1][:500]!r}")
        print(f"  uq  exit {got[0]} {got[1][:500]!r} {got[2].strip()[:200]}")
    never = sorted((-n, op) for op, n in unsupported.items() if op not in same)
    if never:
        more = f" and {len(never) - 50} more" if len(never) > 50 else ""
        print("only seen as unsupported: " + ", ".join(f"{op} {-n}" for n, op in never[:50]) + more)
    skipped = f", {count['skipped']} skipped because yq crashed" if count["skipped"] else ""
    meant = f", {count['different on purpose']} different on purpose" if count["different on purpose"] else ""
    print(f"seed {seed}: {count['same']} same, {count['unsupported']} unsupported, {count['wrong']} wrong{meant}{skipped}")
    sys.exit(1 if count["wrong"] else 0)


if __name__ == "__main__":
    main()
