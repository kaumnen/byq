# Formats

uq picks the format by the name of the first file and prints the same one. `-p` sets what it reads, `-o` what it prints.

| | name | files | read | write | comments | exact edits |
|---|---|---|:-:|:-:|:-:|:-:|
| [YAML](#yaml) | `yaml`, `y` | `.yaml`, `.yml` | ✓ | ✓ | ✓ | ✓ |
| [KYAML](#kyaml) | `kyaml`, `ky` | | ✓ | ✓ | ✓ | |
| [JSON](#json) | `json`, `j` | `.json` | ✓ | ✓ | ✓ | ✓ |
| [JSONC](#jsonc) | `jsonc` | `.jsonc` | ✓ | ✓ | ✓ | ✓ |
| [TOML](#toml) | `toml` | `.toml` | ✓ | ✓ | ✓ | ✓ |
| [HCL](#hcl) | `hcl`, `tf` | `.hcl`, `.tf`, `.tfvars` | ✓ | ✓ | ✓ | ✓ |
| [XML](#xml) | `xml`, `x` | `.xml` | ✓ | ✓ | ✓ | |
| [properties](#properties) | `props`, `p` | `.properties` | ✓ | ✓ | ✓ | |
| [INI](#ini) | `ini` | `.ini` | ✓ | ✓ | ✓ | ✓ |
| [Lua](#lua) | `lua`, `l` | `.lua` | ✓ | ✓ | | |
| [CSV and TSV](#csv-and-tsv) | `csv`, `c`, `tsv`, `t` | `.csv`, `.tsv` | ✓ | ✓ | | |
| [base64 and URI](#base64-and-uri) | `base64`, `base64url`, `uri` | | ✓ | ✓ | | |
| [shell](#shell) | `shell`, `s` | | | ✓ | | |

- **comments**: they are still there when uq writes the same format. Lua files lose them, also with `-i`. Properties files lose those below the last key.
- **exact edits**: `-i` changes only what it has to, see [Editing a file](#editing-a-file). In the other formats it writes the whole file again.

Null is an empty value in CSV, XML, INI, properties and shell. TOML leaves the key out.

Most examples use this file:

```yaml app.yaml
name: shop
db:
  host: localhost # only for tests
  ports: [5432, 5433]
```

## YAML

Comments, anchors, quotes and the order of keys stay as they are. In what uq prints, the indentation is the same everywhere, `-I` sets how wide it is and `-c` doesn't indent lists below their key. `-P` prints everything in the usual block style.

New text gets quotes when a parser could take it for something else. That includes `no`, `on` and `22:22`, which are booleans and numbers for older ones.

```sh
uq -P app.yaml
```

```yaml
name: shop
db:
  host: localhost # only for tests
  ports:
    - 5432
    - 5433
```

### Editing a file

`-i` changes only the lines it has to. Spaces, empty lines, comments and the way lists are indented stay as they are everywhere else, and new lines take the indentation of the file. Windows line breaks stay too.

```yaml values.yaml
replicas:   1

image:
    repository: shop
    tag: "1.0"    # set by ci

resources: {}
  # limits:
  #   cpu: 100m

args:
- serve
```

```sh
uq -i '.image.tag = "2.0" | .args += "--debug"' values.yaml
cat values.yaml
```

```yaml
replicas:   1

image:
    repository: shop
    tag: "2.0"    # set by ci

resources: {}
  # limits:
  #   cpu: 100m

args:
- serve
- --debug
```

These print the whole file again:

- `--reformat`, `-P`, `-I`, `-c`, `-N` and `-0`
- expressions that turn a document into something else, like `.image` or `to_entries`
- more than one file, except with `eval-all`

JSON, TOML, HCL and INI files work the same way. Lines that change in HCL get the layout of `terraform fmt`. Files in other formats are always printed as a whole.

## KYAML

The strict YAML that Kubernetes tools can print. All strings have quotes, so nothing is taken for a number or a boolean by accident.

```sh
uq -o kyaml app.yaml
```

```yaml
{
  name: "shop",
  db: {
    host: "localhost", # only for tests
    ports: [
      5432,
      5433,
    ],
  },
}
```

## JSON

```sh
uq -o json app.yaml
```

```json
{
  "name": "shop",
  "db": {
    "host": "localhost",
    "ports": [
      5432,
      5433
    ]
  }
}
```

`-I 0` prints one line for each result.

```sh
uq -o json -I 0 '.db' app.yaml
```

```json
{"host":"localhost","ports":[5432,5433]}
```

## JSONC

JSON with comments, like in `tsconfig.json` and the settings of VS Code. A comma after the last item is fine too.

```jsonc tsconfig.json
{
  "compilerOptions": {
    "target": "es2022", // node 18
    "lib": ["es2022"],
    /* checks */
    "strict": true,
  }
}
```

`-i` only changes what it has to, here and in JSON without comments.

```sh
uq -i '.compilerOptions.target = "es2024" | .compilerOptions.lib += "dom"' tsconfig.json
cat tsconfig.json
```

```jsonc
{
  "compilerOptions": {
    "target": "es2024", // node 18
    "lib": ["es2022", "dom"],
    /* checks */
    "strict": true,
  }
}
```

A single value is printed without its comment.

```sh
uq .compilerOptions.target tsconfig.json
```

```json
"es2024"
```

Files that end with `.json` can have comments too and keep them. `-o json` prints JSON without comments, `-o jsonc` with them.

```sh
uq -o json -I 0 tsconfig.json
```

```json
{"compilerOptions":{"target":"es2024","lib":["es2022","dom"],"strict":true}}
```

In YAML they become YAML comments.

```sh
uq -o yaml .compilerOptions tsconfig.json
```

```yaml
target: es2024 # node 18
lib:
  - es2022
  - dom
# checks
strict: true
```

## XML

Attributes get a `+@` in front of their name. The text of an element that has attributes too is `+content`. Elements that come more than once become a list.

```xml shop.xml
<shop open="yes">
  <item id="1">apple</item>
  <item id="2">pear</item>
</shop>
```

```sh
uq -o yaml shop.xml
```

```yaml
shop:
  +@open: "yes"
  item:
    - +content: apple
      +@id: "1"
    - +content: pear
      +@id: "2"
```

```sh
uq '.shop.item[0].+content = "plum"' shop.xml
```

```xml
<shop open="yes">
  <item id="1">plum</item>
  <item id="2">pear</item>
</shop>
```

The `--xml-...` flags change these names and what is kept.

## TOML

Comments stay here too.

```toml app.toml
title = "shop"

[db]
host = "localhost" # only for tests
port = 5432
```

```sh
uq '.db.port = 5433' app.toml
```

```toml
title = "shop"

[db]
host = "localhost"  # only for tests
port = 5433
```

`-i` only changes what it has to. New lines get the quotes, the indentation and the commas of the lines around them.

```toml pyproject.toml
[project]
name = "shop"
dependencies = [
    "httpx>=0.27", # api
    "rich"
]

# checks
[tool.ruff]
line-length   = 100
```

```sh
uq -i '.project.version = "1.0" | .project.dependencies += "attrs"' pyproject.toml
cat pyproject.toml
```

```toml
[project]
name = "shop"
dependencies = [
    "httpx>=0.27", # api
    "rich",
    "attrs"
]
version = "1.0"

# checks
[tool.ruff]
line-length   = 100
```

## HCL

Terraform files and all others in HCL. A block is a map below its type and labels. When there are more with the same type and labels they are a list. If only some blocks of a type have labels, those are in a map in the list.

```hcl main.tf
# all servers
resource "aws_instance" "web" {
  ami           = var.ami
  instance_type = "t3.micro" # small

  ebs_block_device {
    volume_size = 10
  }
  ebs_block_device {
    volume_size = 20
  }

  tags = { Name = "web-${var.env}" }
}
```

```sh
uq -o yaml . main.tf
```

```yaml
resource:
  aws_instance:
    # all servers
    web:
      ami: var.ami
      instance_type: "t3.micro" # small
      ebs_block_device:
        - volume_size: 10
        - volume_size: 20
      tags: {Name: "web-${var.env}"}
```

Expressions are text, uq doesn't calculate them. In HCL they stay expressions. New text gets quotes, put it in `${ }` to write an expression.

```sh
uq '.resource.aws_instance.web |= (.ami = "${data.aws_ami.main.id}" | .instance_type = "t3.small")' main.tf
```

```hcl
# all servers
resource "aws_instance" "web" {
  ami           = data.aws_ami.main.id
  instance_type = "t3.small" # small

  ebs_block_device {
    volume_size = 10
  }
  ebs_block_device {
    volume_size = 20
  }

  tags = { Name = "web-${var.env}" }
}
```

The layout is the one of `terraform fmt`, with `-i` [only for lines that change](#editing-a-file). Comments, empty lines, the order of blocks and heredocs stay as they are.

New maps in a block get a `=`, like `tags = { }`. They become blocks when the file has blocks of that name, or when it is one that Terraform knows, like `lifecycle`. For all others an empty style makes a block:

```sh
uq '.module.db.source = "./db" | .module.db.tags.team = "data" | .module.db.disk.size = 10 | .module.db.disk style = "" | .module.db' main.tf
```

```hcl
source = "./db"
tags = {
  team = "data"
}

disk {
  size = 10
}
```

From other formats all maps become blocks, except those with the style `flow`. In YAML these are maps in braces, and `${ }` in single quotes is no expression.

```yaml server.yaml
resource:
  aws_instance:
    web:
      ami: ${var.ami}
      count: 2
      tags: {name: web}
```

```sh
uq -o hcl server.yaml
```

```hcl
resource "aws_instance" "web" {
  ami   = var.ami
  count = 2
  tags = {
    name = "web"
  }
}
```

## INI

Sections become maps. All values are strings.

```ini app.ini
; settings of the shop
name = shop

; the main database
[db]
host    = localhost   ; only for tests
port    = 5432
; user = admin
```

```sh
uq -o yaml app.ini
```

```yaml
# settings of the shop
name: shop
# the main database
db:
  host: localhost # only for tests
  port: "5432"
  # user = admin
```

```sh
uq -i '.db.port = 5433 | .db.password = "a;b" | .cache.size = 10' app.ini
cat app.ini
```

```ini
; settings of the shop
name = shop

; the main database
[db]
host    = localhost   ; only for tests
port    = 5433
; user = admin
password = `a;b`

[cache]
size = 10
```

A comment starts with `;` or `#`, and new ones get the sign that the file has. One above a section or key belongs to that key: `.db | key | head_comment` reads it and `.db head_comment = "new"` sets it.

Values that take others with `%(name)s` are printed with the result. With `-i` they stay as they are in the file, except those that the expression changes. A key that is only `-` becomes `#1`, `#2` and so on.

`--ini-preserve-quotes` keeps the quotes around values, `--ini-key-value-delimiters` sets the characters that can be between a key and its value, by default `=:`.

## Properties

```sh
uq -o props app.yaml
```

```properties
name = shop

# only for tests
db.host = localhost
db.ports.0 = 5432
db.ports.1 = 5433
```

`--properties-array-brackets` writes `ports[0]`, `--properties-separator` changes the ` = `.

## CSV and TSV

The first row has the names. Each other row becomes a map.

```csv people.csv
name,age
ana,31
ben,25
```

```sh
uq -o yaml people.csv
```

```yaml
- name: ana
  age: 31
- name: ben
  age: 25
```

```sh
uq 'map(select(.age > 30))' people.csv
```

```csv
name,age
ana,31
```

CSV can be made from a list of maps or a list of lists. `--csv-separator` sets another character.

## Lua

```sh
uq -o lua app.yaml
```

```lua
return {
	["name"] = "shop";
	["db"] = {
		["host"] = "localhost"; -- only for tests
		["ports"] = {
			5432,
			5433,
		};
	};
};
```

Files that only have data can be read, files with code in them can't.

## Base64 and URI

They read and write one string.

```sh
uq -o base64 '.name' app.yaml
```

```text
c2hvcA==
```

## Shell

One variable for each value, ready for `eval`.

```sh
uq -o shell app.yaml
```

```ini
name=shop
db_host=localhost
db_ports_0=5432
db_ports_1=5433
```
