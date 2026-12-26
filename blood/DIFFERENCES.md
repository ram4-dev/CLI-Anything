# Where the Blood ports differ from Python on purpose

| Harness | Command | Python | Blood |
|---|---|---|---|
| all | no subcommand, `repl` | interactive mode | refuses with exit 2 |
| all | `--describe` | does not exist | prints commands and parameters as JSON |
| all with a project file | saving | truncates in place: a concurrent reader can see half a file | replaces the file whole |
| ollama | streamed output | prints tokens as they arrive | prints them when the answer ends |
| obsidian | `note open` | overwrites the active note with the path | opens the note |
| obsidian | paths with `#`, `?`, `%` | truncated: different notes can become one file | encoded |
| obsidian | paths with `..` | reach other API routes, such as deleting the active note | refused |
| obsidian | certificate | never checked | checked against `OBSIDIAN_CA_FILE` when set, else the system's store |
| openscreen | `--project` that can't be opened | crashes with a traceback | reports the error like any other command, also as JSON |
| openscreen | `trim remove`, `annotation remove`, `project set-video` with `-s` | say it's done and don't save | save |
| openscreen | `export render`, `preview capture` that fail | leave their temporary clips behind | remove them |
| openscreen | rendering a region with negative or infinite speed | never ends and takes all the memory | refuses the speed |
