# Expressions

The examples on this page use this file:

```yaml app.yaml
# the shop
name: shop
port: 8080
tags: [web, eu]
db:
  host: localhost # only for tests
  port: 5432
users:
  - name: ana
    age: 31
    admin: true
  - name: ben
    age: 25
```

## Read

A dot and a key go one level down.

```sh
uq '.db.host' app.yaml
```

```yaml
localhost
```

Numbers in brackets are places in a list. They start at 0, negative ones count from the end.

```sh
uq '.users[0].name' app.yaml
uq '.tags[-1]' app.yaml
```

```yaml
ana
eu
```

Empty brackets give every item, a range gives a part of the list.

```sh
uq '.users[].name' app.yaml
```

```yaml
ana
ben
```

```sh
uq '.users[0:1]' app.yaml
```

```yaml
- name: ana
  age: 31
  admin: true
```

Keys with dots, spaces or other special characters need quotes: `."my.key"` or `.["my.key"]`. A `*` in a key stands for anything:

```sh
uq '.db.*o*' app.yaml
```

```yaml
localhost
5432
```

A key that isn't there gives `null`.

```sh
uq '.cache' app.yaml
```

```yaml
null
```

## Chain

`|` hands the result to the next part. When there are several results, the next part runs for each of them.

```sh
uq '.users[] | .name | upcase' app.yaml
```

```yaml
ANA
BEN
```

`,` gives the results of both sides.

```sh
uq '.name, .db.port' app.yaml
```

```yaml
shop
5432
```

## Filter

`select` keeps what the condition is true for.

```sh
uq '.users[] | select(.age > 30)' app.yaml
```

```yaml
name: ana
age: 31
admin: true
```

Conditions use `==`, `!=`, `<`, `<=`, `>`, `>=`, `and`, `or` and `not`. Text can be compared with a pattern:

```sh
uq '.users[] | select(.name == "b*") | .age' app.yaml
```

```yaml
25
```

`..` is the node and everything below it. This finds all ports, wherever they are:

```sh
uq '.. | select(has("port")) | .port' app.yaml
```

```yaml
8080
5432
```

## Change

`=` sets a value and prints the whole file. Add `-i` to write it back, then the lines that don't change [stay exactly as they are](formats.md#editing-a-file).

```sh
uq '.db.host = "db.example.com" | .db' app.yaml
```

```yaml
host: db.example.com # only for tests
port: 5432
```

Keys that don't exist yet are made on the way.

```sh
uq '.cache.size = 100 | .cache' app.yaml
```

```yaml
size: 100
```

`|=` works on the old value. On its right side `.` is that value, after a plain `=` it is the whole file.

```sh
uq '.users[].age |= . + 1 | .users' app.yaml
```

```yaml
- name: ana
  age: 32
  admin: true
- name: ben
  age: 26
```

`+=`, `-=` and `*=` are short for the same with `+`, `-` and `*`.

```sh
uq '.tags += "new" | .tags' app.yaml
```

```yaml
[web, eu, new]
```

To change only some items, put the filter in parentheses on the left side.

```sh
uq '(.users[] | select(.name == "ben") | .admin) = true | .users[1]' app.yaml
```

```yaml
name: ben
age: 25
admin: true
```

`del` removes.

```sh
uq 'del(.users, .db.port)' app.yaml
```

```yaml
# the shop
name: shop
port: 8080
tags: [web, eu]
db:
  host: localhost # only for tests
```

## Make new things

`{}` makes a map and `[]` a list. `-n` starts without a file.

```sh
uq '{"app": .name, "admins": [.users[] | select(.admin) | .name]}' app.yaml
```

```yaml
app: shop
admins:
  - ana
```

```sh
uq -n '.name = "new" | .ports = [80, 443]'
```

```yaml
name: new
ports:
  - 80
  - 443
```

## Defaults and conditions

`//` uses the right side when the left one is null or false.

```sh
uq '.cache.size // 50' app.yaml
```

```yaml
50
```

```sh
uq '.users[] | if .admin then .name + " can edit" else .name + " can read" end' app.yaml
```

```yaml
ana can edit
ben can read
```

## Text

`\( )` in a string is replaced by its result.

```sh
uq '"\(.name) listens on \(.port)"' app.yaml
```

```yaml
shop listens on 8080
```

```sh
uq '.tags | join(", ")' app.yaml
uq '.db.host | sub("local", "my")' app.yaml
uq '.name | test("^sh")' app.yaml
```

```yaml
web, eu
myhost
true
```

## Every item

`map` runs an expression on each item of a list, `map_values` on each value of a map and `with_entries` on each key and value.

```sh
uq '.users | map(.name)' app.yaml
```

```yaml
- ana
- ben
```

```sh
uq '.db | with_entries(.key |= "db_" + .)' app.yaml
```

```yaml
db_host: localhost # only for tests
db_port: 5432
```

`ireduce` goes through a list and builds one result. It starts with what is before the `;`.

```sh
uq '.users[] as $u ireduce (0; . + $u.age)' app.yaml
```

```yaml
56
```

## Variables

`as` keeps a value for later.

```sh
uq '.port as $p | .db | .port == $p' app.yaml
```

```yaml
false
```

`strenv` reads an environment variable as text. `env` does too, but `8` is a number there and `true` a boolean.

```sh
host=db.example.com uq '.db.host = strenv(host) | .db' app.yaml
```

```yaml
host: db.example.com # only for tests
port: 5432
```

## Merge

`*` puts the right map on top of the left one.

```yaml prod.yaml
port: 80
db:
  host: db.example.com
tags: [prod]
```

```sh
uq '. * load("prod.yaml") | del(.users)' app.yaml
```

```yaml
# the shop
name: shop
port: 80
tags: [prod]
db:
  host: db.example.com # only for tests
  port: 5432
```

Letters after the `*` change how it works. They can be combined:

| | |
|---|---|
| `*+` | lists are put together |
| `*d` | lists are merged item by item |
| `*n` | only adds what isn't there |
| `*?` | only changes what is there |

```sh
uq '. *+ load("prod.yaml") | .tags' app.yaml
```

```yaml
[web, eu, prod]
```

## Several documents and files

An expression runs for each document in a file. `di` is the number of the document.

```yaml all.yaml
kind: Service
name: web
---
kind: Deployment
name: web
replicas: 2
```

```sh
uq 'select(.kind == "Deployment") | .replicas' all.yaml
```

```yaml
2
```

```sh
uq 'select(di == 0)' all.yaml
```

```yaml
kind: Service
name: web
```

With several files it runs for each file. `uq eval-all`, or short `uq ea`, reads all of them first and runs once. `fi` is the number of the file.

```sh
uq ea 'select(fi == 0) * select(fi == 1) | .db' app.yaml prod.yaml
```

```yaml
host: db.example.com # only for tests
port: 5432
```

## Comments, anchors and styles

Comments stay when you change something. They can be read and changed too:

```sh
uq '.db.host | line_comment' app.yaml
```

```yaml
only for tests
```

```sh
uq '.port line_comment = "https" | .port = 443 | pick(["name", "port"])' app.yaml
```

```yaml
# the shop
name: shop
port: 443 # https
```

Anchors stay as well. `explode` replaces the aliases with what they stand for.

```yaml anchors.yaml
base: &base
  cpu: 1
  memory: 2
big:
  <<: *base
  memory: 16
```

```sh
uq '.big.cpu' anchors.yaml
```

```yaml
1
```

```sh
uq 'explode(.)' anchors.yaml
```

```yaml
base:
  cpu: 1
  memory: 2
big:
  cpu: 1
  memory: 16
```

`style` decides how a value is written: `"double"`, `"single"`, `"literal"`, `"folded"`, `"flow"` or `""` for the default.

```sh
uq '.tags style = "" | .name style = "double" | pick(["name", "tags"])' app.yaml
```

```yaml
# the shop
name: "shop"
tags:
  - web
  - eu
```
