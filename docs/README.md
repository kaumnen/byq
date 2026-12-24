# uq

- [Expressions](expressions.md): how to read, filter and change things
- [Operators](operators.md): everything an expression can use
- [Formats](formats.md): YAML, JSON, XML, TOML, INI, CSV and the others
- [Recipes](recipes.md): ready to copy
- [MCP](mcp.md): uq as a tool for AI agents

```
uq [flags] [expression] [file]...
```

Without an expression uq prints the whole file. Without a file it reads what comes through a pipe. `uq --help` lists all flags.

The ones you need most:

| flag | |
|---|---|
| `-i` | write the result back to the file, in YAML files [only what changed](formats.md#editing-a-file) |
| `--reformat` | with `-i`, print the whole file again |
| `-o json` | print another format |
| `-p json` | read another format, only needed when the file name doesn't tell |
| `-n` | start with nothing, to make a new file |
| `-e` | exit with 1 when the result is null or false |
| `-r=false` | keep the quotes around single values |
| `-I 0` | the number of spaces to indent, 0 puts JSON on one line |

## Exit codes

| code | |
|---|---|
| 0 | all good |
| 1 | something is wrong with the file or the expression, or `-e` found nothing |
| 3 | uq can't do this yet |
