# MCP

`uq mcp` lets AI agents read and change files with uq. It is a server for the [Model Context Protocol](https://modelcontextprotocol.io) that the agent starts by itself.

An agent can ask for one value of a big file in place of reading all of it. When it changes a YAML, JSON, TOML, HCL or INI file, the rest of the file stays as it is.

## Setup

Any client that can start a server with a command works. Most have a file for this:

```json
{
  "mcpServers": {
    "uq": {
      "command": "uq",
      "args": ["mcp", "--root", "/path/to/project"]
    }
  }
}
```

Others have a command, for example Claude Code. Run it in your project:

```
claude mcp add uq -- uq mcp
```

| flag | |
|---|---|
| `--root DIR` | the folder tools can use, by default the one it was started in |
| `--read-only` | without `edit` |

## Tools

| tool | arguments | |
|---|---|---|
| `query` | `file` or `text`, `expression`, `output_format` | reads values |
| `edit` | `file`, `expression` | changes a file and gives back the diff |
| `convert` | `file` or `text`, `output_format` | the whole file in another format |
| `outline` | `file` or `text`, `expression`, `depth` | keys, types and sizes without the values |

All of them also have `input_format` for files with a name that doesn't tell the format. The [expressions](expressions.md) are the same as on the command line. `query` gives back JSON for JSON files and YAML for all others.

## Limits

- Files have to be below the root folder. This is also true for `load` and for links.
- Expressions can't read environment variables or start programs.
- `edit` refuses an expression that would leave only a part of the file, like `.a` in place of `.a = 1`. It also can't take whole documents out of a file.
- Results are cut after 30,000 bytes. The agent is told how to ask for less.
- A call is stopped after 60 seconds.
- Windows has no `uq mcp` yet.

## Try it by hand

Every line is a message:

```yaml app.yaml
name: shop # keep this
image:
  repo: example.com/shop
  tag: "1.0"
```

```json messages.txt
{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25"}}
{"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "outline", "arguments": {"file": "app.yaml"}}}
{"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "edit", "arguments": {"file": "app.yaml", "expression": ".image.tag = \"1.1\""}}}
```

```sh
uq mcp < messages.txt | uq -N -p json -o yaml 'select(.id > 1) | .result.content[0].text'
```

```yaml
map, 2 keys
  name: string
  image: map, 2 keys
    repo: string
    tag: string

app.yaml changed, lines removed: 1, added: 1
@@ -1,4 +1,4 @@
 name: shop # keep this
 image:
   repo: example.com/shop
-  tag: "1.0"
+  tag: "1.1"

```
