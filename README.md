# uq

[![ci](https://github.com/kaumnen/uq/actions/workflows/ci.yml/badge.svg)](https://github.com/kaumnen/uq/actions/workflows/ci.yml)
[![release](https://img.shields.io/github/v/release/kaumnen/uq)](https://github.com/kaumnen/uq/releases)
[![license](https://img.shields.io/github/license/kaumnen/uq)](LICENSE)

An extremely fast command line processor for yaml, json, xml, toml and more.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/speed-dark.svg">
    <img src="docs/speed-light.svg" alt="uq 69 ms, jaq 208 ms, gojq 413 ms, dasel 599 ms, yq 808 ms" width="720">
  </picture>
</p>
<p align="center"><i>11 MB of yaml to json, on an M1 Pro</i></p>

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

Expressions are written like in [yq](https://github.com/mikefarah/yq), [its docs](https://mikefarah.gitbook.io/yq/) explain all operators. `uq --help` lists the flags.

## Compared

| | read a value | change a value | to json |
|---|---:|---:|---:|
| **uq** | **47 ms** | **84 ms** | **69 ms** |
| [jaq](https://github.com/01mf02/jaq) 3.2.0 | 149 ms | 210 ms | 208 ms |
| [gojq](https://github.com/itchyny/gojq) 0.12.21 | 377 ms | 890 ms | 413 ms |
| [dasel](https://github.com/TomWright/dasel) 3.12.1 | 419 ms | 953 ms | 599 ms |
| [yq](https://github.com/mikefarah/yq) 4.55.1 | 350 ms | 781 ms | 808 ms |
| [yq](https://github.com/kislyuk/yq) 4.4.5, python | 2.1 s | 14.6 s | 2.5 s |

The file is [GitHub's OpenAPI description](https://github.com/github/rest-api-description). On small files all of them take a few milliseconds, the python one 50.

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

With [Blood](https://github.com/anomalyco/blood) 0.0.20:

```
blood build uq.main -o uq
blood test
python3 tests/run.py ./uq
```

## Credits

uq started as a port of [yq](https://github.com/mikefarah/yq) by Mike Farah and its contributors. Its yaml parser started from [go-yaml](https://github.com/yaml/go-yaml). Thanks to all of them.

## License

[MIT](LICENSE). Some files have code from other projects, see the `LICENSE-*` files next to them.
