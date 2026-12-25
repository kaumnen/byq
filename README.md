<h1 align="center">uq</h1>

<p align="center">An extremely fast command line processor for YAML, JSON, XML, TOML and more, written in <a href="https://github.com/anomalyco/blood">Blood</a>.</p>

<p align="center">
  <a href="https://github.com/kaumnen/uq/actions/workflows/ci.yml"><img src="https://github.com/kaumnen/uq/actions/workflows/ci.yml/badge.svg" alt="ci"></a>
  <a href="https://github.com/kaumnen/uq/releases"><img src="https://img.shields.io/github/v/release/kaumnen/uq" alt="release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/kaumnen/uq" alt="license"></a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/speed-dark.svg">
    <img src="docs/speed-light.svg" alt="Time for 11 MB of YAML. read a value: uq 47 ms, jaq 146 ms, yq 348 ms, gojq 380 ms, dasel 415 ms; change a value: uq 81 ms, jaq 212 ms, yq 784 ms, dasel 993 ms, gojq 1.0 s; to JSON: uq 63 ms, jaq 208 ms, gojq 417 ms, dasel 598 ms, yq 795 ms" width="720">
  </picture>
</p>
<p align="center"><i>11 MB of YAML on an M1 Pro</i></p>

> [!NOTE]
> Blood is still unstable and uq evolves with it. Flags and output can change before 1.0, so use a fixed version in scripts and CI.

- queries, edits, merges and converts files
- `-i` changes only the lines it has to, spaces, empty lines and comments in the rest of a YAML, JSON, TOML, Terraform or INI file stay as they are
- keeps comments, anchors and the order of keys
- one 3 MB binary, nothing else to install

## Install

```
brew install kaumnen/tap/uq
```

Or download the binary for Linux (`amd64`, `arm64`) or Apple silicon Macs (`darwin_arm64`):

```
sudo curl -fsSL -o /usr/local/bin/uq https://github.com/kaumnen/uq/releases/latest/download/uq_linux_amd64
sudo chmod +x /usr/local/bin/uq
```

On Windows with [Scoop](https://scoop.sh):

```
scoop bucket add kaumnen https://github.com/kaumnen/scoop-bucket
scoop install uq
```

Or without Scoop, in PowerShell:

```
curl.exe -fsSL -o uq.exe https://github.com/kaumnen/uq/releases/latest/download/uq_windows_amd64.exe
```

To remove it, run `brew uninstall uq` or `scoop uninstall uq`, or delete the file.

## Usage

```
# read
uq '.services.web.image' compose.yaml

# edit the file
uq -i '.version = "2.0"' app.yaml

# convert
uq -o json . app.yaml

# merge
uq '. * load("prod.yaml")' app.yaml

# all images in a folder of manifests
uq '.. | select(has("image")) | .image' k8s/*.yaml
```

`uq --help` lists all flags. The docs have the rest:

- [Expressions](https://uq.kaumnen.com/docs/expressions/): how to read, filter and change things
- [Operators](https://uq.kaumnen.com/docs/operators/): everything an expression can use
- [Formats](https://uq.kaumnen.com/docs/formats/): YAML, JSON with and without comments, XML, TOML, HCL, INI, CSV and the others
- [Recipes](https://uq.kaumnen.com/docs/recipes/): ready to copy

## Formats

| | read | write | keeps<br>comments | exact edits<br>with `-i` |
|---|:-:|:-:|:-:|:-:|
| YAML, JSON, JSONC, TOML, HCL, INI | ✓ | ✓ | ✓ | ✓ |
| XML, KYAML, properties | ✓ | ✓ | ✓ | |
| CSV, TSV, Lua, base64, URI | ✓ | ✓ | | |
| shell variables | | ✓ | | |

Exact edits change only the lines they have to. In the other formats `-i` writes the whole file again. [All formats and their flags](https://uq.kaumnen.com/docs/formats/)

## AI agents

`uq mcp` is an MCP server. Agents can read, change and convert files below one folder with it, or see the outline of a big one. Most clients take this:

```json
{
  "mcpServers": {
    "uq": { "command": "uq", "args": ["mcp", "--root", "/path/to/project"] }
  }
}
```

[Setup and tools](docs/mcp.md)

## Comparison

| | memory | size | keeps<br>comments | edits<br>in&nbsp;place | formats besides YAML and JSON |
|---|---:|---:|:-:|:-:|---|
| **uq** | **52&nbsp;MB** | **2.8&nbsp;MB** | ✓ | ✓ | TOML, XML, CSV, TSV, INI, Lua, properties, HCL |
| [jaq](https://github.com/01mf02/jaq)&nbsp;3.2.0 | 148&nbsp;MB | 3.9&nbsp;MB | | ✓ | TOML, XML, CSV, TSV, CBOR |
| [gojq](https://github.com/itchyny/gojq)&nbsp;0.12.21 | 897&nbsp;MB | 5.8&nbsp;MB | | | none |
| [dasel](https://github.com/TomWright/dasel)&nbsp;3.12.1 | 1.1&nbsp;GB | 12&nbsp;MB | | | TOML, XML, CSV, INI, HCL |
| [yq](https://github.com/mikefarah/yq)&nbsp;4.55.1 | 1.0&nbsp;GB | 15&nbsp;MB | ✓ | ✓ | TOML, XML, CSV, TSV, INI, Lua, properties, HCL |

The chart and the memory are for [GitHub's OpenAPI description](https://github.com/github/rest-api-description), 11 MB of YAML. The memory is for changing one value in it. `python3 tests/bench.py ./uq` measures all of this on your machine.

## GitHub Actions

```yaml
- uses: kaumnen/uq@v0.2.0
  id: image
  with:
    cmd: uq '.services.web.image' compose.yaml
- run: echo "${{ steps.image.outputs.result }}"
```

Without `cmd` it only installs uq, so later steps can use it.

## Docker

```
docker run --rm -v "$PWD:/workdir" ghcr.io/kaumnen/uq '.services.web.image' compose.yaml
```

## Not supported yet

- some parts of jq's language
- Lua files with code in them
- some TOML: binary numbers, dates without a time zone
- UTF-16
- shell completion
- `uq mcp` and time zone names like `Europe/Oslo` on Windows
- Intel Macs

uq stops with exit code 3 when it can't do something. Found a bug? Please [open an issue](https://github.com/kaumnen/uq/issues).

## Build

With Blood 0.0.22:

```
blood build uq.main -o uq
blood test
python3 tests/run.py ./uq
```

## Credits

uq started as a port of [yq](https://github.com/mikefarah/yq) by Mike Farah and its contributors. Its YAML parser started from [go-yaml](https://github.com/yaml/go-yaml). Thanks to all of them.

## License

[MIT](LICENSE). Some files have code from other projects, see the `LICENSE-*` files next to them.
