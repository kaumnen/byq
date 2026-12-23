# Operators

What an expression can use, by topic. For how it all fits together see [Expressions](expressions.md).

The examples use this file:

```yaml app.yaml
name: shop
port: 8080
started: 2026-01-15T10:00:00Z
tags: [web, eu, web]
db: &db
  host: localhost # only for tests
  port: 5432
users:
  - {name: ana, age: 31, team: ops}
  - {name: ben, age: 25, team: dev}
  - {name: cy, age: 40, team: ops}
```

## Paths

| | |
|---|---|
| `.` | the node itself |
| `.a.b` | the key `b` in `a` |
| `."a.b"`, `.["a.b"]` | a key with special characters |
| `.a*` | all keys that start with `a` |
| `.[0]`, `.[-1]` | the first and the last item |
| `.[]` | all items or values |
| `.[1:3]` | the items 1 and 2 |
| `.a.b?` | nothing in place of an error when `a` is a list |
| `..` | the node and everything below it |
| `...` | the same with the keys |
| `parent`, `parent(2)` | one level up, two levels up |
| `parents` | all levels above |
| `root` | the top of the document |
| `key` | the key or the place in the list |
| `path` | the whole path as a list |
| `setpath(["a", "b"]; 1)` | sets the value at a path |
| `delpaths([["a", "b"]])` | removes paths |

```sh
uq '.. | select(. == "ops") | path | join(".")' app.yaml
```

```yaml
users.0.team
users.2.team
```

```sh
uq '.users[] | select(.name == "ben") | key' app.yaml
```

```yaml
1
```

## Logic and comparison

| | |
|---|---|
| `==`, `!=` | the same or not, `*` in a string on the right stands for anything |
| `<`, `<=`, `>`, `>=` | for numbers, strings and dates |
| `and`, `or`, `not` | |
| `a // b` | `b` when `a` is null or false |
| `if a then b elif c then d else e end` | |
| `select(a)` | only what `a` is true for |
| `any`, `all` | whether one item or all items are true |
| `any_c(a)`, `all_c(a)` | the same with a condition |
| `has("a")`, `has(0)` | whether there is a key or a place in a list |
| `contains(a)` | whether all of `a` is in it |

```sh
uq '.users | all_c(.age > 18)' app.yaml
uq '.tags | contains(["eu"])' app.yaml
uq '.db | has("user")' app.yaml
```

```yaml
true
true
false
```

## Math

| | |
|---|---|
| `+` | adds numbers, joins strings and lists, adds the keys of a map, moves a date |
| `-` | subtracts numbers, removes items from a list, moves a date |
| `*` | multiplies numbers, repeats a string, [merges maps](expressions.md#merge) |
| `/` | divides numbers, splits a string |
| `%` | the rest of a division |
| `=`, `\|=` | set and update |
| `+=`, `-=`, `*=` | update with `+`, `-` or `*` |
| `min`, `max` | of a list |
| `to_number` | a string to a number |

Spaces are only needed around `*` and `-` between two names: `.a*b` is a pattern and `.a-b` a key.

```sh
uq '.port + 1' app.yaml
uq '[.users[].age] | max' app.yaml
```

```yaml
8081
40
```

```sh
uq '.tags - ["web"]' app.yaml
```

```yaml
[eu]
```

## Lists

| | |
|---|---|
| `length` | the number of items or keys, or the length of a string |
| `map(a)` | runs `a` on each item |
| `filter(a)` | keeps the items `a` is true for |
| `first`, `first(a)` | the first item, or the first one `a` is true for |
| `limit(3; a)` | only the first 3 results of `a` |
| `sort`, `sort_by(a)` | |
| `reverse`, `shuffle` | |
| `unique`, `unique_by(a)` | without repeated items |
| `group_by(a)` | a list of lists, one for each value of `a` |
| `flatten`, `flatten(1)` | lists in lists to one list, all levels or only one |
| `join(", ")` | to a string |
| `pivot` | turns rows into columns |
| `array_to_map` | places become keys |
| `a as $x ireduce (start; b)` | builds one result from all items |

```sh
uq '.users | sort_by(.age) | map(.name)' app.yaml
```

```yaml
- ben
- ana
- cy
```

```sh
uq '.users | group_by(.team) | map({"team": .[0].team, "people": map(.name)})' app.yaml
```

```yaml
- team: ops
  people:
    - ana
    - cy
- team: dev
  people:
    - ben
```

```sh
uq '.users | first(.team == "ops")' app.yaml
```

```yaml
{name: ana, age: 31, team: ops}
```

```sh
uq '[limit(2; .users[].name)]' app.yaml
```

```yaml
- ana
- ben
```

```sh
uq '.users | map(pick(["name", "age"])) | pivot' app.yaml
```

```yaml
name:
  - ana
  - ben
  - cy
age:
  - 31
  - 25
  - 40
```

## Maps

| | |
|---|---|
| `keys` | |
| `map_values(a)` | runs `a` on each value |
| `pick(["a", "b"])` | only these keys |
| `omit(["a", "b"])` | all but these keys |
| `del(.a, .b)` | removes them |
| `sort_keys(.)`, `sort_keys(..)` | of this map, or of all maps below it too |
| `to_entries`, `from_entries` | to a list of `key` and `value`, and back |
| `with_entries(a)` | runs `a` on each `key` and `value` |
| `with(.a; b)` | runs `b` on `.a`, gives back the whole document |

```sh
uq '.db | to_entries' app.yaml
```

```yaml
- key: host
  value: localhost # only for tests
- key: port
  value: 5432
```

```sh
uq '.users[0] | with_entries(select(.key != "team"))' app.yaml
```

```yaml
name: ana
age: 31
```

```sh
uq 'with(.db; .host = "db.example.com" | .port = 5433) | .db' app.yaml
```

```yaml
&db
host: db.example.com # only for tests
port: 5433
```

## Text

| | |
|---|---|
| `"\(a) text"` | puts the result of `a` in a string |
| `upcase`, `downcase` | also as `ascii_upcase` and `ascii_downcase` |
| `trim` | without spaces at the start and the end |
| `split(",")` | to a list |
| `sub("a", "b")` | replaces what matches the pattern `a` |
| `test("a")` | whether it matches |
| `match("a")` | the first match with its place, `match("a"; "g")` gives all |
| `capture("(?P<x>a)")` | the named groups as a map |
| `startswith("a")`, `endswith("a")` | |
| `to_string` | |

Patterns are [RE2](https://github.com/google/re2/wiki/Syntax) regular expressions.

```sh
uq -n '"v1.4" | capture("v(?P<major>\d+)\.(?P<minor>\d+)")'
```

```yaml
major: "1"
minor: "4"
```

```sh
uq '.name | sub("(s)(h)", "${2}${1}")' app.yaml
```

```yaml
hsop
```

## Dates

| | |
|---|---|
| `now` | |
| `tz("Europe/Oslo")` | in another time zone |
| `format_datetime("2006-01-02")` | writes it another way |
| `with_dtf("2006-01-02"; a)` | runs `a` with dates that are written like this |
| `from_unix`, `to_unix` | from and to seconds since 1970 |

A format shows how this moment is written: Monday, 2 January 2006, 15:04:05.

```sh
uq '.started + "36h"' app.yaml
uq '.started | tz("Europe/Oslo")' app.yaml
uq '.started | format_datetime("Monday, 2 Jan 2006")' app.yaml
```

```yaml
2026-01-16T22:00:00Z
2026-01-15T11:00:00+01:00
Thursday, 15 Jan 2026
```

## Formats

| read | write | |
|---|---|---|
| `from_yaml`, `@yamld` | `to_yaml`, `@yaml` | |
| `from_json`, `@jsond` | `to_json`, `@json` | `to_json(0)` for one line |
| `from_xml`, `@xmld` | `to_xml`, `@xml` | |
| `from_props`, `@propsd` | `to_props`, `@props` | |
| `from_csv`, `@csvd` | `to_csv`, `@csv` | |
| `from_tsv`, `@tsvd` | `to_tsv`, `@tsv` | |
| `@base64d` | `@base64` | |
| `@base64urld` | `@base64url` | |
| `@urid` | `@uri` | |
| | `@sh` | quoted for a shell |

They work on strings inside of a file. `@json` and `@xml` write one line, `to_json` and `to_xml` several.

```sh
uq '.db | @json' app.yaml
uq '.name | @base64' app.yaml
```

```yaml
{"host":"localhost","port":5432}
c2hvcA==
```

```yaml job.yaml
settings: '{"debug": true, "level": 3}'
```

```sh
uq '(.settings | from_json | .debug) as $d | $d' job.yaml
```

```yaml
true
```

```sh
uq '.settings |= (from_json | .level = 4 | to_json(0))' job.yaml
```

```yaml
settings: '{"debug":true,"level":4}'
```

## Files and the outside

| | |
|---|---|
| `load("a.yaml")` | another file |
| `load_str("a.txt")` | as text |
| `load_xml`, `load_props`, `load_base64` | in another format |
| `filename`, `file_index`, `fi` | which file it comes from |
| `document_index`, `di` | which document of a file |
| `split_doc` | makes each result a document |
| `strenv(NAME)`, `env(NAME)` | an environment variable, `env` reads it as yaml |
| `envsubst` | replaces `${NAME}` in a string |
| `system("command")` | runs a program, needs `--security-enable-system-operator` |
| `eval(a)` | runs the string `a` as an expression |
| `error("text")` | stops with an error |

For expressions you didn't write: `--security-disable-file-ops` turns off everything that loads files, `--security-disable-env-ops` everything that reads environment variables.

```sh
printf 'image: app:${TAG}\n' | TAG=1.4 uq '.image |= envsubst'
```

```text
image: app:1.4
```

## Yaml

| | |
|---|---|
| `line_comment`, `head_comment`, `foot_comment` | next to, above and below a value |
| `... comments = ""` | removes all comments |
| `style` | how it is written |
| `tag`, `type` | such as `!!str`, `!!int`, `!!map` |
| `kind` | `scalar`, `map` or `seq` |
| `anchor`, `alias` | their names |
| `explode(.)` | replaces aliases with what they stand for |
| `line`, `column` | where it is in the file |
| `is_key` | whether it is a key |

```sh
uq '.db.host | [line, column, tag, line_comment]' app.yaml
```

```yaml
- 6
- 9
- '!!str'
- only for tests
```

```sh
uq '... comments = "" | .db' app.yaml
```

```yaml
&db
host: localhost
port: 5432
```

```sh
uq '.. | select(tag == "!!int") | key' app.yaml
```

```yaml
port
port
age
age
age
```

## Variables

| | |
|---|---|
| `a as $x \| b` | keeps the value of `a` |
| `ref $x` in place of `as $x` | keeps the place, so it can be changed |

```sh
uq '.db.port ref $p | $p = 5433 | .db.port' app.yaml
```

```yaml
5433
```
