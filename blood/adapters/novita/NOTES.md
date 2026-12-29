# novita

## Different from Python on purpose

| Command | Python | Blood |
|---|---|---|
| `config set` (the file holding the API key) | opens the file with the umask's mode, writes the JSON, then `chmod(0o600)` | writes the file whole (atomic replace, a reader never sees half) and it is 0600 from the moment it is created; still follows links and refuses a read-only file |
| saving `session.json` | truncates the file in place under a lock | replaces the file whole, still refusing a read-only file and keeping a link's target in place |
| `--describe` as the only argument | does not exist: exit 2, `No such option: --describe` | prints its own description as JSON, exit 0 (checked in `ACCEPTED`) |
| no subcommand, `repl` | opens the interactive REPL | refuses with exit 2 and one line on stderr (`kit.no_repl`); `repl` is not a command (checked in `ACCEPTED`) |

### Known differences from the shared `net`

- A streamed line that is not valid UTF-8: Python's `line.decode("utf-8")` raises `UnicodeDecodeError`
  (`handle_error` prints `Error: 'utf-8' codec can't decode ...`), while `net.stream_lines` decodes lines with
  U+FFFD replacement and the stream continues. Not fixed here because `net/` is shared; reported to the Captain.
- When the server cannot be reached, `stream` and `models` include requests/urllib3's sentence in the error
  (`HTTPConnectionPool(host=..., port=...): Max retries exceeded ...`), while `net.Error` gives Blood only its own
  detail (`Connection refused`). `chat` and `test` match exactly (`Novita API error: ` with nothing after the
  colon, as Python builds it with `resp = None`), and those cases are compared in parity.

### Error names

- JSON flag: `--json` (root option `use_json`).
- In JSON: `handle_error` catches `RuntimeError` and `ValueError`; it prints
  `{"error": str(e), "type": type(e).__name__}` on **stdout** (compact, one line) and exits 1, also with
  `--json`. The type is Python's real class name: `RuntimeError`, `ValueError`, `UnicodeDecodeError` (a
  `ValueError` subclass).
- Without `--json`: `Error: <message>` on stderr, exit 1.
- Unknown class in Blood: `Traceback (most recent call last):` and the class with its message on stderr, exit 1,
  also with `--json`.
- In Python: the same. Config commands (`config set/get/delete/path`) have no `handle_error`, so everything they
  raise, even `RuntimeError`/`ValueError`, is an uncaught traceback on stderr; Blood does that too.

## Defects kept for compatibility

- `models` ignores `--json` for its success output (one model id per line, `click.echo`, blank line for a JSON
  `null` id); its errors do follow `--json` because `handle_error` sees the root flag.
- `test` and `models` ignore the root `--api-key` and `--model`: they use `get_api_key()` (env, then config) and
  `test` uses its own `--model` or the default. Only `chat` and `stream` use the root `--api-key`/`--model`.
- Key lookup order is root `--api-key` (truthy), then non-empty `NOVITA_API_KEY`, then config `api_key`; empty
  values fall through. An API key of 10 characters or fewer is shown unmasked by `config get`/`config set`; longer
  ones show the first 10 characters and `...`.
- `session history` always sees an empty `history` from commands (nothing calls `save_history`); a seeded file's
  entries are printed. `--limit 0` returns the whole list (`history[-0:]`), a negative limit skips from the front,
  and the message counts the sliced entries. A dict history fails with `KeyError: slice(...)` as in Python.
- `config delete` of a missing key exits 0 and prints `{"error": "<key> not found"}` / `<key> not found in config`.
- A config file that is valid JSON but not an object fails as Python does (`AttributeError`/`TypeError`), and a
  config file that is not UTF-8 raises an uncaught `UnicodeDecodeError` (Python's `load_config` only catches
  `JSONDecodeError` and `IOError`).
- A broken or unreadable `session.json` (`{`, a folder, no permission) is treated as an empty session; valid JSON
  that isn't an object raises `AttributeError` when `messages` is asked for; messages that aren't a list fail as
  Python's `.copy()`/`.append()` do.
- `stream` in non-JSON prints each chunk with `click.echo(..., nl=False)` (terminal codes dropped when stdout
  isn't a terminal), then a newline, saves the session, and prints `✓ Stream completed` followed by the `content:`
  listing; with `--json` only the final JSON is printed. `chat` and `stream` save the user and assistant messages
  before printing anything, so a write to the session file that fails leaves no answer on stdout.
- Streamed chunks with no `choices`, `choices: []`, a non-string truthy `content`, or invalid JSON lines follow
  Python: invalid JSON lines are skipped, the others raise (already printed chunks stay on stdout).
- `session.json` is still created with the process umask (Python never chmods it).
- The harness launches no programs: there is no PATH lookup, child environment, Ctrl-C forwarding or cut-output
  case to compare.

## Tried on the real thing

Not tried against Novita's real service: it needs an account and a real key, and the rules here say online
services are tested against a stand-in only. `parity/fake_novita.py` stands in for `/models` and
`/chat/completions`: it checks the authorization header, echoes method, path, content type and JSON body for both
implementations, serves plain and streamed answers (SSE with CRLF, CR, invalid JSON lines, `[DONE]`, invalid
choices), HTTP 401/404/500, junk bodies, big integers and nested usage, and the config commands use the real files
under the temporary `HOME` (permissions, read-only files, links, broken and non-UTF-8 files, directory in place of
a file). The config file's mode was checked by hand after `config set`: `-rw-------` (0600).

Ran on macOS at the HEAD of this branch (full sha in the PR): `blood/build.sh novita`, `blood/parity/run.sh
novita` (30 cases, all green; `--describe` and the interactive mode under `ACCEPTED`), and `tools/py.sh python
blood/tools/io_test.py novita`. `blood/verify.sh novita` stops earlier in `store`'s tests because macOS has no
`setsid` (#94), as expected; on this Mac `/dev/full` is absent so `io_test.py` ran the closed-pipe checks only.

Not tested: the 60-second request timeout (parity can't wait a minute per case); a server that is reachable but
never answers; TLS to the real host (Blood's TLS is unaudited and TLS 1.3 only); redirects (the stand-in returns
none); `HOME` unset or with a trailing slash.
