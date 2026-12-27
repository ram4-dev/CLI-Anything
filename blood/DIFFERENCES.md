# Where every Blood port differs from Python on purpose

What only one harness does differently is in its `adapters/NAME/NOTES.md`, together with the defects it keeps.

| What | Python | Blood |
|---|---|---|
| no subcommand, `repl` | interactive mode | refuses with exit 2 |
| `--describe` | does not exist | prints commands and parameters as JSON |
| Saving a project file | truncates in place: a concurrent reader can see half a file | replaces the file whole |
