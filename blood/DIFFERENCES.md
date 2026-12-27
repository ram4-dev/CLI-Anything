# Where the Blood ports differ from Python on purpose

| Harness | Command | Python | Blood |
|---|---|---|---|
| all | no subcommand, `repl` | interactive mode | refuses with exit 2 |
| all | `--describe` | does not exist | prints commands and parameters as JSON |
| all with a project file | saving | truncates in place: a concurrent reader can see half a file | replaces the file whole |
| ollama | streamed output | prints tokens as they arrive | prints them when the answer ends |
| obsidian | `note open` | overwrites the active note with the path | opens the note; fails when it doesn't exist or has `#` in its name, because Obsidian would create another one |
| obsidian | paths with `#`, `?`, `%` | truncated: different notes can become one file | encoded |
| obsidian | paths with `..` | reach other API routes, such as deleting the active note | refused |
| obsidian | certificate | never checked | checked against `OBSIDIAN_CA_FILE` when set, else the system's store |
| blender | `animation fps` | answers that the speed changed but doesn't save it | saves it |
| blender | generated scripts, text from the scene | pasted raw: a name such as `O'Brien` breaks the script and a crafted project can run code | quoted when it has quotes, backslashes or line breaks, or isn't the number expected |
| blender | generated scripts, object with only material keyframes | an empty `if` block, a syntax error | `pass` |
| blender | several unknown modifier parameters | listed in an order that changes on every run | listed as given |
| blender | live session files | written in place, without a lock: a poller's heartbeat can undo a command | replaced whole, under a lock |
| blender | background poller | started as `python -m ...` when the program isn't on PATH | starts itself |
| openscreen | `--project` that can't be opened | crashes with a traceback | reports the error like any other command, also as JSON |
| openscreen | `trim remove`, `annotation remove`, `project set-video` with `-s` | say it's done and don't save | save |
| openscreen | `export render`, `preview capture` that fail | leave their temporary clips behind | remove them |
| openscreen | rendering a region with negative or infinite speed | never ends and takes all the memory | refuses the speed |
| drawio | `--project` with a missing or broken file | traceback, nothing on stdout with `--json` | the harness's own error, also as JSON |
| drawio | `session list` | one damaged record makes it fail | skips that record |
| drawio | `export render` without the app | replaces any `.drawio` with the output's name, even another diagram | refuses without `--overwrite` |
| drawio | `export render`, app file without `#!` that isn't a binary | `Exec format error` | the system hands it to `sh`: it may run, or fail with other words |
| drawio | files in encodings other than UTF-8, UTF-16, ASCII, Latin-1 | opens other single-byte ones | refuses them as unknown |
| drawio | order of words inside `<!ELEMENT>`, `<!ATTLIST>`, `<!NOTATION>` | checked | not checked |
| browser | `--daemon`, `session daemon-start` | the connection dies as soon as it opens: tracebacks, and a new server for each line sent | one server for the whole command. A line is sent again only if the first server never got it |
| browser | a failed call to DOMShell | `unhandled errors in a TaskGroup (1 sub-exception)` | the reason, such as `Connection closed` or the server's message |
| browser | a server that never answers | waits forever | gives up after 5 minutes per request |
| browser | checking that DOMShell is there | runs `npx` twice, the second time for a version it doesn't show | runs it once |
| browser | lines on the server's stdout that aren't messages | one notice and a traceback each | the notice |
| browser | a request from the server it doesn't know | answers "invalid parameters" and prints its validation errors | answers "method not found" |
| browser | warnings of the MCP library (ids that aren't numbers, a group that ended before its signal) | on stderr | none |
