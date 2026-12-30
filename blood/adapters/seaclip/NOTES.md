# seaclip

## Different from Python on purpose

| Command | Python | Blood |
|---|---|---|
| no subcommand / `repl` | opens the interactive REPL | refuses with exit 2 (`kit.no_repl`) |
| `--describe` | Click has no such option (exit 2) | Blood prints its own description on stdout |
| every command | `ReplSkin.__init__` creates `~/.cli-anything-seaclip/` in HOME | Blood never writes to HOME |
| `--version --help` | Click's eager `--version` prints the version | the shared kit answers `--help` first (shared parsing, not fixed here) |
| `SEACLIP_DB` is a directory | sqlite3 reports `disk I/O error` | the adapter reports the same message before opening the path with `store` |
| server sends a reason phrase that differs from Python's `HTTPStatus` table (for example FastAPI's `422 Unprocessable Content`) | `requests` puts the server's phrase in `HTTPError` | `net` uses Python's `HTTPStatus` phrase (`Unprocessable Entity`); `pkg/http` doesn't expose the server's reason (shared `net` limit) |

### Error names

- JSON flag: `--json` (root option `as_json`).
- In JSON: each command catches its backend failure and prints `{"error": "<str(e)>"}` on stdout with exit 1, exactly like Python; uncaught errors keep Python's class and traceback last line.
- Unknown class in Blood: `Traceback (most recent call last):` plus the class on stderr (Python's traceback frames are omitted).
- In Python: caught backend failures use the same `{"error": ...}` JSON; uncaught ones print a Python traceback with the same final `Class: message`.

## Details carried from Python

- Connection refused is reported with requests/urllib3's exact message (`HTTPConnectionPool(...): Max retries exceeded with url: ... (Caused by NewConnectionError(...))`), with errno 111 on Linux and 61 on macOS. Query parameters in the URL are encoded the way requests encodes them.
- HTTP non-2xx and invalid JSON go through `net`'s `raise_for_status()` and `Reply.json()`, which give requests' messages (except the server reason phrase noted above).
- The direct SQLite queries are the same SELECTs, parameters and orderings as Python; column types come back as Python's sqlite3 returns them (integers, text, NULL). A 30-second request timeout is set on every HTTP call.
- Human output reproduces `ReplSkin` (colors only on a terminal without `NO_COLOR`/`CLI_ANYTHING_NO_COLOR`): success/error/info lines, status lines, `status_block` and the box-drawing table with 40-character cells, byte for byte on a terminal (the rule's color code comes before its two spaces, as `ReplSkin.table` does). Human text goes out with the terminal codes the server sent, as Python's `print()` does, also when stdout is not a terminal; `--json` goes through `click.echo`'s stripping rules like Python.
- A `--limit` beyond 64 bits keeps its digits on the wire (`?limit=99999999999999999999`) and `activity list` fails with `Python int too large to convert to SQLite INTEGER`, as Python does; IPv6 hosts appear without brackets in connection errors (`host='::1'`, `port=1`).
- Ctrl-C while a request waits for headers or a body prints `\nAborted!\n` on stderr and exits 1, with or without `--json`; a Ctrl-C while a direct SQLite query waits on another process's lock is caught and reports the same `Aborted!` and exit 1 once the query returns at its own timeout, as Python does. When the parent left SIGINT ignored the wait runs to the end, as Click does.
- `activity list` in human mode looks up `timestamp`, `type`, `detail`/`message` while the query selects `event_type`, `summary`, `created_at`, so its table cells are empty, as in Python; `agent list` looks up `label` and `scheduler list` looks up `name`/`cron`, none of which are selected, so those columns are empty too. JSON has the real columns.
- `SEACLIP_URL` / `--url` empty value falls back to the next source (`--url` then env then `http://127.0.0.1:5200`), trailing `/` stripped.
- Every environment variable the adapter reads (`SEACLIP_URL`, `SEACLIP_DB`, `NO_COLOR`, `CLI_ANYTHING_NO_COLOR`) is read as bytes: a non-UTF-8 value is never treated as unset. A non-UTF-8 `SEACLIP_URL` still selects its server, non-UTF-8 `NO_COLOR`/`CLI_ANYTHING_NO_COLOR` still turn colors off, and a non-UTF-8 `SEACLIP_DB` fails with `unable to open database file` instead of opening a lossily named database.
- The interactive REPL is not ported.

## Defects kept for compatibility

- The human tables print blanks for the columns the SELECTs don't return (above).
- Errors from commands are caught and printed either as JSON on stdout or as the red cross line on stderr, with exit 1, exactly where Python catches `Exception`. Rendering errors after a successful call (for example a non-dict item in a list) are uncaught, as in Python.
- The HTTP client sends form/JSON as the Python harness does even where the real server expects another format: against SeaClip-Lite's FastAPI routes the mutating commands get 422, as Python's do.
- `store` and Python do not treat every SQLite lock the same: with a write transaction open in another process on a database in the default journal mode, the port waits up to `store`'s 5 s busy timeout and can end in `database is locked`, where Python reads immediately. `store` does it; not changed here.
- Click's `auto_envvar_prefix="SEACLIP"` is not honored: the shared spec and parser (`tools/gen_spec.py`, `kit`) carry no automatic prefix, so `SEACLIP_AS_JSON`, `SEACLIP_VERSION`, `SEACLIP_ISSUE_LIST_LIMIT`, `SEACLIP_ISSUE_CREATE_TITLE`, `SEACLIP_PIPELINE_START_MODE` and the other `SEACLIP_*` variables Click derives from the command names are ignored. Pending in `kit` for every port; `SEACLIP_URL` and `SEACLIP_DB` are read by the harness itself and work.
- A selected SQLite column holding a BLOB (any column can hold one) fails with `BLOB values are not supported in kit.Value (column '...')`, because `kit.Value` has no bytes; `store` reports it. Not fixed here.

## Not fixed here (shared pieces are not touched)

- Network error wording in shared `net`/`pkg/http`: a connect timeout (a full local accept queue: `net.Error.Timeout` does not say whether connect or read expired) is reported as `Read timed out. (read timeout=30)` where Python raises `ConnectTimeoutError(... connect timeout=30)`; a cut response (`malformed response: unexpected EOF...` instead of requests' `('Connection broken: IncompleteRead(...)', ...)`), a garbage status line (`malformed response: bad reply...` instead of `BadStatusLine(...)`), a server closing without answering (`connection closed...` instead of `RemoteDisconnected(...)`), an unresolvable host (`NewConnectionError(... cannot resolve ...)` instead of `NameResolutionError(...)`), a URL without a scheme (`invalid URL` instead of `No connection adapters were found for ...`), `ftp://` (`invalid URL: only http and https`), an out-of-range port (`invalid URL: bad port` instead of `Failed to parse: ...`), TLS against a plain HTTP server, and a server's own reason phrase (`Not Found` where Python prints the server's phrase). All are in `net`/`pkg/http`.
- `store` reports a truncated database as `file is not a database` where SQLite says `database disk image is malformed`, and omits `with text` in `Could not decode to UTF-8 column 'name' with text '...'`.
- A lone surrogate escape in a JSON response string (for example `\ud800`) becomes U+FFFD in the shared `kit` (`value.blood`): `--json` prints `\ufffd` where Python keeps `\ud800`, and human mode prints the replacement character where Python fails on output with `UnicodeEncodeError`.
- Arguments that are not UTF-8 become U+FFFD instead of Python's surrogate escape (`'utf-8' codec can't encode character '\udcff' ...`). `SEACLIP_URL` that is not UTF-8 is decoded with U+FFFD for the invalid bytes (so non-UTF-8 bytes in a path or query are percent-encoded differently from Python's surrogate bytes), and a database whose own path has non-UTF-8 bytes cannot be opened because `store.sqlite.open` takes a UTF-8 `str`; a non-UTF-8 `SEACLIP_DB` reports `unable to open database file` like Python does for a missing file.
- A JSON response nested 10 000 levels crashes the shared `kit.loads` with SIGSEGV; Python exits 1. Shared code, already present on `origin/blood`.
- Where Blood does better, kept and noted: a `#`, `?` or `%` in `SEACLIP_DB` is an ordinary path (Python treats `#`/`?` as a URI fragment/query and opens another, empty file, and decodes `%20` so `a%20b.db` opens `a b.db`); `:memory:` fails with `unable to open database file` (Python opens an empty in-memory database and fails later with `no such table: agents`); a FIFO as `SEACLIP_DB` fails at once with `unable to open database file` (Python blocks); a WAL database in a read-only folder opens read-only (Python fails).

## Tried on the real thing (code at 93374ef)

SeaClip-Lite from https://github.com/t4tarzan/seaclip-lite (commit 93e39a0) was cloned and run in a temporary venv, with its own HOME, database and backup folder, on port 5299. No accounts, keys or real data were used; the database got test rows of my own.

- `server health`, `issue list`, `agent list`, `scheduler list` and `activity list`, with and without `--json`, matched Python byte for byte against the real FastAPI server and its real SQLite schema (6 seeded agents, plus one schedule and one activity row inserted into the database, read directly through `SEACLIP_DB`).
- The mutating commands (`issue create`/`move`/`status`, `pipeline start`/`resume`/`stop`, `scheduler add`/`sync`) get `422` from the real routes because they expect form fields while the Python harness posts JSON; both wrappers print the same `Failed to ...: 422 Client Error: ... for url: ...` error and exit 1. The only difference is the reason phrase: Python prints `Unprocessable Content` (the server's phrase) and Blood `Unprocessable Entity` (`net`'s table), noted above.
- `issue delete` of a missing id on the real server returns HTTP 200 with an empty body; both wrappers fail parsing it as JSON with the same `Expecting value: line 1 column 1 (char 0)` message. `pipeline status` on the real response (`stage`/`mode`/`waiting`/`status`) prints the same output in both (the Python harness looks for `current_stage`/`issue_id`, so those show `unknown`/`issue id`).
- A server sleeping 35 s showed both report `HTTPConnectionPool(host='127.0.0.1', port=5301): Read timed out. (read timeout=30)` with exit 1.

## Tried with the stand-in (code at `b35b121`; tests at `9da1922`)

`parity/fake_seaclip.py` is an HTTP server with state (issues, pipelines, schedules) and mode prefixes for 500/404, bad JSON, odd responses, echo of query/body, slowness, slow answers, terminal codes in answers and a response cut after 1 s; the case also generates SQLite databases (`seed.db`, `lock.db`, `empty.db`, `notables.db`, `nocol.db`, a text file, a directory and two symlinks, relative and absolute, as `SEACLIP_DB`), runs human output on a pty to compare the colored bytes, and sends SIGINT once the server has received the slow request (plain, `--json`, and with SIGINT ignored from the parent); that case passed 20 runs in a row with two `nice -n 19` CPU load processes at `9da1922`. Another case holds `BEGIN EXCLUSIVE` on `lock.db` in a second process and sends SIGINT once the CLI is in SQLite's busy wait. At `b35b121`: 18 of 18 cases pass (307 commands compared), including both `SEACLIP_DB` symlink steps, refused connections whose URLs carry a path, query, fragment, userinfo or odd ids, and non-UTF-8 `SEACLIP_URL`, `SEACLIP_DB`, `NO_COLOR` and `CLI_ANYTHING_NO_COLOR` values (the URL case checks the request reached the local echo server, and the DB case checks a lossily named file was not opened); `tools/py.sh python tools/io_test.py seaclip` passed 14 checks. A refused connection (IPv4 and IPv6), missing file, directory, bad schema, request cut, bad terminal codes and unicode/emoji inputs are in those cases.

## Not tried

- The interactive REPL, as ported intentionally.
- macOS: the Linux build and tests only; the connection-refused errno is chosen at compile time for macOS but was not run there.
- TLS (the real server is plain HTTP).
- SQLite BLOB values: `store` refuses them (above), so they were not compared.
