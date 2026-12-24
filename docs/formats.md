# Formats

uq picks the format by the name of the first file and prints the same one. `-p` sets what it reads, `-o` what it prints.

| | name | files | read | write |
|---|---|---|:-:|:-:|
| [YAML](#yaml) | `yaml`, `y` | `.yaml`, `.yml` | ✓ | ✓ |
| [KYAML](#kyaml) | `kyaml`, `ky` | | ✓ | ✓ |
| [JSON](#json) | `json`, `j` | `.json` | ✓ | ✓ |
| [XML](#xml) | `xml`, `x` | `.xml` | ✓ | ✓ |
| [TOML](#toml) | `toml` | `.toml` | ✓ | ✓ |
| [INI](#ini) | `ini` | `.ini` | ✓ | ✓ |
| [properties](#properties) | `props`, `p` | `.properties` | ✓ | ✓ |
| [CSV and TSV](#csv-and-tsv) | `csv`, `c`, `tsv`, `t` | `.csv`, `.tsv` | ✓ | ✓ |
| [Lua](#lua) | `lua`, `l` | `.lua` | ✓ | ✓ |
| [base64 and URI](#base64-and-uri) | `base64`, `base64url`, `uri` | | ✓ | ✓ |
| [shell](#shell) | `shell`, `s` | | | ✓ |
| [HCL](#hcl) | `hcl` | `.hcl`, `.tf` | not yet | ✓ |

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

Files in other formats are always printed as a whole.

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

## INI

Sections become maps. All values are strings.

```ini app.ini
name = shop

[db]
host = localhost
port = 5432
```

```sh
uq -o json app.ini
```

```json
{
  "name": "shop",
  "db": {
    "host": "localhost",
    "port": "5432"
  }
}
```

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

## HCL

uq can write HCL, but not read it yet. Maps become blocks. What is in `${ }` stays code, except in single quotes.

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
  ami = "${var.ami}"
  count = 2
  tags = {
    name = "web"
  }
}
```
