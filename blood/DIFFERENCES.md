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
| blender | `animation fps` | answers that the speed changed but doesn't save it | saves it |
| blender | generated scripts, text from the scene | pasted raw: a name such as `O'Brien` breaks the script and a crafted project can run code | quoted when it has quotes, backslashes or line breaks, or isn't the number expected |
| blender | generated scripts, object with only material keyframes | an empty `if` block, a syntax error | `pass` |
| blender | several unknown modifier parameters | listed in an order that changes on every run | listed as given |
| blender | live session files | written in place, without a lock: a poller's heartbeat can undo a command | replaced whole, under a lock |
| blender | background poller | started as `python -m ...` when the program isn't on PATH | starts itself |
