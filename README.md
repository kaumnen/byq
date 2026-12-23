# uq

[![ci](https://github.com/kaumnen/uq/actions/workflows/ci.yml/badge.svg)](https://github.com/kaumnen/uq/actions/workflows/ci.yml)
[![release](https://img.shields.io/github/v/release/kaumnen/uq)](https://github.com/kaumnen/uq/releases)
[![license](https://img.shields.io/github/license/kaumnen/uq)](LICENSE)

An extremely fast command line processor for yaml, json, xml, toml and more, written in [Blood](https://github.com/anomalyco/blood).

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/speed-dark.svg">
    <img src="docs/speed-light.svg" alt="uq is the fastest of six tools at reading a value, changing a value and converting to json, the numbers are in the table below" width="720">
  </picture>
</p>
<p align="center"><i>11 MB of yaml on an M1 Pro, the cut bars are too long to show</i></p>

- queries, edits, merges and converts files
- keeps comments, anchors and the order of keys
- one 2 MB binary, nothing else to install

## Install

```
brew install kaumnen/tap/uq
```

Or download the binary for Linux (`amd64`, `arm64`) or Apple silicon Macs (`darwin_arm64`):

```
sudo curl -fsSL -o /usr/local/bin/uq https://github.com/kaumnen/uq/releases/latest/download/uq_linux_amd64
sudo chmod +x /usr/local/bin/uq
```

To remove it, run `brew uninstall uq` or delete the file.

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

- [Expressions](docs/expressions.md): how to read, filter and change things
- [Operators](docs/operators.md): everything an expression can use
- [Formats](docs/formats.md): yaml, json, xml, toml, ini, csv and the others
- [Recipes](docs/recipes.md): ready to copy

## Compared

| | read a value | change a value | to json |
|---|---:|---:|---:|
| **uq** | **47 ms** | **80 ms** | **64 ms** |
| [jaq](https://github.com/01mf02/jaq) 3.2.0 | 145 ms | 211 ms | 209 ms |
| [gojq](https://github.com/itchyny/gojq) 0.12.21 | 378 ms | 1.0 s | 421 ms |
| [dasel](https://github.com/TomWright/dasel) 3.12.1 | 426 ms | 975 ms | 612 ms |
| [yq](https://github.com/mikefarah/yq) 4.55.1 | 349 ms | 781 ms | 804 ms |
| [yq](https://github.com/kislyuk/yq) 4.4.5, python | 2.3 s | 15.7 s | 2.6 s |

The file is [GitHub's OpenAPI description](https://github.com/github/rest-api-description). `python3 tests/bench.py ./uq` downloads all of this and measures it on your machine. On small files all of them take a few milliseconds, the python one 50.

| | uq | jaq | gojq | dasel | yq | yq, python |
|---|:-:|:-:|:-:|:-:|:-:|:-:|
| keeps comments | ✓ | | | | ✓ | ✓ |
| edits files in place | ✓ | ✓ | | | ✓ | ✓ |
| xml, toml | ✓ | ✓ | | ✓ | ✓ | ✓ |
| csv | ✓ | ✓ | | ✓ | ✓ | |
| ini | ✓ | | | ✓ | ✓ | |
| lua, properties | ✓ | | | | ✓ | |
| hcl (terraform) | writes | | | ✓ | ✓ | |
| jq's whole language | | ✓ | ✓ | | | ✓ |

## GitHub Actions

```yaml
- uses: kaumnen/uq@v0
  id: image
  with:
    cmd: uq '.services.web.image' compose.yaml
- run: echo "${{ steps.image.outputs.result }}"
```

Without `cmd` it installs uq for the steps after it.

## Docker

```
docker run --rm -v "$PWD:/workdir" ghcr.io/kaumnen/uq '.services.web.image' compose.yaml
```

## Not supported yet

- reading hcl and `.tf` files
- lua files with code in them
- utf-16
- shell completion
- Windows and Intel Macs

uq stops with exit code 3 when it can't do something. Found a bug? Please [open an issue](https://github.com/kaumnen/uq/issues).

## Build

With Blood 0.0.20:

```
blood build uq.main -o uq
blood test
python3 tests/run.py ./uq
```

## Credits

uq started as a port of [yq](https://github.com/mikefarah/yq) by Mike Farah and its contributors. Its yaml parser started from [go-yaml](https://github.com/yaml/go-yaml). Thanks to all of them.

## License

[MIT](LICENSE). Some files have code from other projects, see the `LICENSE-*` files next to them.
