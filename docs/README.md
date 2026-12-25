# uq

- [Expressions](expressions.md): how to read, filter and change things
- [Operators](operators.md): everything an expression can use
- [Formats](formats.md): YAML, JSON, XML, TOML, HCL, INI, CSV and the others
- [Recipes](recipes.md): ready to copy
- [MCP](mcp.md): uq as a tool for AI agents

```
uq [flags] [expression] [file]...
```

Without an expression uq prints the whole file. Without a file it reads what comes through a pipe. `uq --help` lists all flags.

The ones you need most:

| flag | |
|---|---|
| `-i` | write the result back to the file, in YAML, JSON, TOML, HCL and INI files [only what changed](formats.md#editing-a-file) |
| `--reformat` | with `-i`, print the whole file again |
| `-o json` | print another format |
| `-p json` | read another format, only needed when the file name doesn't tell |
| `-n` | start with nothing, to make a new file |
| `-e` | exit with 1 when the result is null or false |
| `-r=false` | keep the quotes around single values |
| `-I 0` | the number of spaces to indent, 0 puts JSON on one line |

## Windows

PowerShell 7 and Git Bash take all examples as they are. Windows PowerShell 5 needs `\"` in place of `"`, cmd also needs double quotes around the expression:

```
uq '.a = \"x\"' file.yml
uq ".a = \"x\"" file.yml
```

With `>` Windows PowerShell 5 makes UTF-16 files, which uq can't read yet.

## Exit codes

| code | |
|---|---|
| 0 | all good |
| 1 | something is wrong with the file or the expression, or `-e` found nothing |
| 3 | uq can't do this yet |
