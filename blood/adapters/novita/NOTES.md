# novita

## Different from Python on purpose

| Command | Python | Blood |
|---|---|---|
| `config set` (the file holding the API key) | writes the JSON in place | writes the file whole (atomic replace, a reader never sees half) and it is 0600 from the moment it is created; still follows links and refuses a read-only file |
| saving `session.json` | truncates the file in place under a lock | replaces the file whole, still refusing a read-only file and keeping a symbolic link's target in place |
| Ctrl-C while saving `session.json` or the config file | stops in place and can leave the file damaged | finishes the save (no temporary file is left behind), then prints `Aborted!` and exits 1 |
| an API key with non-ASCII characters | sends it over the wire (or reports the other error first) | refuses it before a non-finite temperature, a saved non-finite message or a bad or unreachable address, in every command (a damaged config or session file is reported first, as in Python), with `Error: Novita API key must contain only ASCII characters` (or its `--json` error envelope), exit 1, before any request and without echoing the key (checked in `ACCEPTED`) |
| `--describe` as the only argument | does not exist: exit 2, `No such option: --describe` | prints its own description as JSON, exit 0 (checked in `ACCEPTED`) |
| no subcommand, `repl` | opens the interactive REPL | refuses with exit 2 and one line on stderr (`kit.no_repl`); `repl` is not a command (checked in `ACCEPTED`) |

### Known differences from the shared `net`

- A stream that is not UTF-8 (including one in UTF-16) or a streamed line that is not valid UTF-8: Python's
  `line.decode("utf-8")` raises `UnicodeDecodeError` (`handle_error` prints `Error: 'utf-8' codec can't decode
  ...`), while `net.stream_lines` decodes lines with U+FFFD replacement and the stream continues. Not fixed here
  because `net/` is shared; reported to the Captain.
- When the server cannot be reached, `stream` and `models` include requests/urllib3's sentence in the error
  (`HTTPConnectionPool(host=..., port=...): Max retries exceeded ...`), while `net.Error` gives Blood only its own
  detail (`Connection refused`). `chat` and `test` match exactly (`Novita API error: ` with nothing after the
  colon, as Python builds it with `resp = None`), and those cases are compared in parity.
- A server that never answers: `net` reports only its own detail (`timed out`), so `stream` prints
  `Streaming Novita API error: timed out` and `models` prints `Failed to list models: timed out`, without
  requests' longer sentence.
- A stream cut off mid-way leaves the chunks that already arrived on stdout, with Blood's own
  `Streaming Novita API error: ...` text instead of requests' error text.
- `HTTP(S)_PROXY` is ignored by `net`: behind a proxy Python reaches the server and Blood does not.
- A control character (`\x01`, NUL, DEL, ...) in an ASCII key: Blood refuses it with `invalid header` (`Failed to
  list models: invalid header` in `models`, `Streaming Novita API error: invalid header` in `stream`, and the
  generic `Novita API error: ` in `chat`/`test`), while Python sends it. A CRLF in the key is refused by both, with
  `invalid header` in Blood and requests' long `Invalid leading whitespace, reserved character(s), or return
  character(s) in header value: ...` sentence in Python.
- `NOVITA_API_BASE` empty or without an http/https scheme, in `stream` and `models`: Blood says `invalid URL` (or
  `invalid URL: only http and https`), while Python prints requests' sentence (`Invalid URL '...': No scheme
  supplied...` or `No connection adapters were found for '...'`). In `chat` and `test` both report
  `Novita API error: `.

### Known differences not fixed here

- A `HOME`, `NOVITA_API_BASE` or `NOVITA_API_KEY` value that is not UTF-8 stops the port with `HOME is not valid
  UTF-8`, `NOVITA_API_BASE is not valid UTF-8` or `NOVITA_API_KEY is not valid UTF-8` (for the config commands,
  an uncaught `RuntimeError` traceback), instead of using another folder, the default base or the config key.
- If SIGINT is blocked in the signal mask inherited at start, Blood still prints `Aborted!` and exits 1.
- A `kill -9` or SIGTERM in the middle of saving leaves a 0600 `.config.json.blood-tmp-*` (partial JSON, possibly
  containing the key so far) or `.session.json.blood-tmp-*` beside the intact original file.
- An argument that is not UTF-8 (for example `-p $'a\377b'`) is sent and saved with U+FFFD in place of each
  invalid byte.
- With `HOME` unset, Blood uses `/.config/...` and `/.cli-anything-novita/...` instead of the account's home
  directory (it does not look it up in passwd), so it does not find the key there and `config set` can fail with
  `PermissionError`. A trailing slash in `HOME` is normalized as Python does (parity case `home trailing slash`),
  but an inner `//` or a `./` component stays in `config path` and `session status` (`HOME=/x//y`, `HOME=/x/./`);
  Python removes them.
- Hard links: Blood replaces `session.json` and the config file whole, so another hard link to the old file keeps
  the old content; Python writes in place and the other name sees the new content.
- If `~/.config/cli-anything-novita` is a file, Blood's `FileExistsError` names `.../config.json` while Python's
  names the folder; if `~/.cli-anything-novita` is a file, Blood raises `FileExistsError` naming the folder and
  Python `NotADirectoryError` naming `session.json`.
- In `stream`, a base with an `httpx`-like scheme and no host (`httpx://`) together with a non-finite temperature reports the
  temperature error, not the address error.
- Creating the config folder for the first time with two processes at once (for example `config set` and `chat`)
  can make one of them fail with `FileExistsError` from the shared `kit.make_dirs`; the other run writes the
  files correctly and no data is lost. The fix is tracked in issue #4.
- A lone surrogate (`\ud800`) in text: Python fails while printing it; Blood replaces it with U+FFFD on output
  and in `session.json`.
- A JSON response nested 5,000 levels deep: Blood accepts it, saves it and prints it; Python stops with
  `Error: maximum recursion depth exceeded` after writing only part of `session.json`. Nobody reaches that with real
  data.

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
- `session.json` is still created with the process umask.
- The harness launches no programs: there is no PATH lookup, child environment or cut-output case to compare.

## Tried on the real thing

Not tried against Novita's real service: it needs an account and a real key, and the rules here say online
services are tested against a stand-in only. `parity/fake_novita.py` stands in for `/models` and
`/chat/completions`: it checks the authorization header, echoes method, path, content type and JSON body for both
implementations, serves plain and streamed answers (SSE with CRLF, CR, invalid JSON lines, `[DONE]`, invalid
choices), HTTP 401/404/500, junk bodies, big integers and nested usage, and the config commands use the real files
under the temporary `HOME` (permissions, read-only files, links, broken and non-UTF-8 files, directory in place of
a file). The config file's mode (0600) is checked by the parity case with `stat` on a new file, on a previous
0644 file and through a link. Other parity cases cover a non-finite `--temperature` (nan, inf, 1e400) refused
before any request, `--max-tokens` outside 64 bits sent with its exact digits, an unwritable-but-readable session
file left untouched, a trailing slash in `HOME`, Ctrl-C during `chat` and `stream` (`Aborted!`, exit 1, no
session saved), Ctrl-C with SIGINT already ignored at start (the answer is returned and saved), Ctrl-C in `test`
and `models` (`Aborted!`, exit 1), Ctrl-C while saving `session.json` and the config file (the save finishes,
no temporary file is left, then `Aborted!` and exit 1), `session clear` over `[1]` or non-UTF-8 failing without
touching the file, and a saved `1e400` message refused before any request.

The streamed body is read in chunks of up to 64 KiB and the SIGINT watcher waits in 10 ms slices (`Poll.wait`),
checked on Linux. Parity also covers an API key with non-ASCII characters refused before any request and before
a temperature, message or address error (both checked in `ACCEPTED`), a config or session file that is a link to itself (`OSError`
`[Errno 40]`, file left as the link),
Ctrl-C while printing a large answer or a long session history (`Aborted!`, exit 1), and the environment
variables read as bytes (unit tests in `env_tests.blood`).

Ran on Linux at the HEAD of this branch (full sha in the PR): `blood/verify.sh novita` and `blood/parity/run.sh
novita` (50 cases, all green; `--describe`, the interactive mode, the two Ctrl-C-during-save cases, the bad-base
stream error-order case and the two non-ASCII-key cases under `ACCEPTED`). The error-order cases pair a missing
key with non-finite temperatures, `--max-tokens` outside 64 bits, broken, non-UTF-8 or non-object config files and
bad addresses; broken or non-UTF-8 config/session files with `chat`/`stream`; saved `1e400` messages with
temperatures, `--max-tokens` and bad or unreachable addresses; and bad addresses and non-UTF-8 config in
`test`/`models`. In `error
order combinations` a non-ASCII key is paired only with a non-UTF-8 or `[1]` session file; `non-ascii key before
other errors` pairs it with a non-finite temperature, a saved `1e400` message and a bad or unreachable address
(`nada`, `ftp://...`, a closed port) in `chat`, `stream`, `test` and `models`, with and without `--json` (checked in
`ACCEPTED`: the key refusal first, exit 1, Python fails on the other error, and the recording server got no request).
The config/session order, body-serialization order (saved non-finite messages before temperature) and bad-URL order
in `stream` are compared; `httpx base with nan in stream` checks that a non-finite temperature is reported before
the address error for `httpx://`.

Earlier on macOS (at the previous HEAD, before these follow-ups): `blood/build.sh novita`, `blood/parity/run.sh
novita` (30 cases, all green) and `tools/py.sh python blood/tools/io_test.py novita`; `blood/verify.sh novita`
stopped earlier in `store`'s tests because macOS has no `setsid` (#94), as expected, and `/dev/full` is absent so
`io_test.py` ran the closed-pipe checks only. This revision was not re-run on macOS.

Not tested: the 60-second request timeout (parity can't wait a minute per case); TLS to the real host (Blood's TLS
is unaudited and TLS 1.3 only); redirects (the stand-in returns none); `HOME` unset (the known difference
above).
