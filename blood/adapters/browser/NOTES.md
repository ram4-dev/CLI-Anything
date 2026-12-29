# browser

## Different from Python on purpose

| Command | Python | Blood |
|---|---|---|
| `--daemon`, `session daemon-start` | the connection dies as soon as it opens: tracebacks, and a new server for each line sent | one server for the whole command. A line is sent again only if the first server never got it |
| a failed call to DOMShell | `unhandled errors in a TaskGroup (1 sub-exception)` | the reason, such as `Connection closed` or the server's message |
| a server that never answers | waits forever | gives up after 5 minutes per request |
| checking that DOMShell is there | runs `npx` twice, the second time for a version it doesn't show | runs it once |
| lines on the server's stdout that aren't messages | one notice and a traceback each | the notice |
| a request from the server it doesn't know | answers "invalid parameters" and prints its validation errors | answers "method not found" |
| warnings of the MCP library (ids that aren't numbers, a group that ended before its signal) | on stderr | none |

### Error names

- JSON flag: `use_json`.
- In JSON: `RuntimeError` as `runtime_error`; `ValueError`, `IndexError` and their subclasses as their own names
  (`JSONDecodeError`, `UnicodeDecodeError`...).
- Unknown class in Blood: its own name, `Error: ...` on stderr.
- In Python: `handle_error` has no `except Exception`: an unknown class is an uncaught traceback on stderr
  (`Error: ...` with its name is what Blood did before and still does).

## Defects kept for compatibility

- Each one-shot command uses its own tab group, so `page open` then `fs ls` see different tabs. Use `--daemon`.
- Page text reaches the agent unfiltered: the harness defines `sanitize_dom_text` and never calls it.
- Private networks are allowed by default, and the option that blocks them doesn't cover every way of writing an address.
- DOMShell's own errors exit with 0.

## Tried on the real thing

**Not tried on a real browser**: only a stand-in for DOMShell. The MCP client was tried on another real MCP server.
