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
- Human output reproduces `ReplSkin` (colors only on a terminal without `NO_COLOR`/`CLI_ANYTHING_NO_COLOR`): success/error/info lines, status lines, `status_block` and the box-drawing table with 40-character cells.
- `activity list` in human mode looks up `timestamp`, `type`, `detail`/`message` while the query selects `event_type`, `summary`, `created_at`, so its table cells are empty, as in Python; `agent list` looks up `label` and `scheduler list` looks up `name`/`cron`, none of which are selected, so those columns are empty too. JSON has the real columns.
- `SEACLIP_URL` / `--url` empty value falls back to the next source (`--url` then env then `http://127.0.0.1:5200`), trailing `/` stripped.
- The interactive REPL is not ported.

## Defects kept for compatibility

- The human tables print blanks for the columns the SELECTs don't return (above).
- Errors from commands are caught and printed either as JSON on stdout or as the red cross line on stderr, with exit 1, exactly where Python catches `Exception`. Rendering errors after a successful call (for example a non-dict item in a list) are uncaught, as in Python.
- The HTTP client sends form/JSON as the Python harness does even where the real server expects another format: against SeaClip-Lite's FastAPI routes the mutating commands get 422, as Python's do.
- No timeout was added for SQLite lock waits beyond `store`'s 5 s busy timeout; Python's sqlite3 default is also 5 s.

## Tried on the real thing (code at 93374ef)

SeaClip-Lite from https://github.com/t4tarzan/seaclip-lite (commit 93e39a0) was cloned and run in a temporary venv, with its own HOME, database and backup folder, on port 5299. No accounts, keys or real data were used; the database got test rows of my own.

- `server health`, `issue list`, `agent list`, `scheduler list` and `activity list`, with and without `--json`, matched Python byte for byte against the real FastAPI server and its real SQLite schema (6 seeded agents, plus one schedule and one activity row inserted into the database, read directly through `SEACLIP_DB`).
- The mutating commands (`issue create`/`move`/`status`, `pipeline start`/`resume`/`stop`, `scheduler add`/`sync`) get `422` from the real routes because they expect form fields while the Python harness posts JSON; both wrappers print the same `Failed to ...: 422 Client Error: ... for url: ...` error and exit 1. The only difference is the reason phrase: Python prints `Unprocessable Content` (the server's phrase) and Blood `Unprocessable Entity` (`net`'s table), noted above.
- `issue delete` of a missing id on the real server returns HTTP 200 with an empty body; both wrappers fail parsing it as JSON with the same `Expecting value: line 1 column 1 (char 0)` message. `pipeline status` on the real response (`stage`/`mode`/`waiting`/`status`) prints the same output in both (the Python harness looks for `current_stage`/`issue_id`, so those show `unknown`/`issue id`).
- A server sleeping 35 s showed both report `HTTPConnectionPool(host='127.0.0.1', port=5301): Read timed out. (read timeout=30)` with exit 1.

## Tried with the stand-in (code at 93374ef)

`parity/fake_seaclip.py` is an HTTP server with state (issues, pipelines, schedules) and mode prefixes for 500/404, bad JSON, odd responses, echo of query/body and slowness; the case also generates SQLite databases (`seed.db`, `empty.db`, `notables.db`, `nocol.db`, a text file and a directory as `SEACLIP_DB`). `blood/parity/run.sh seaclip` passed 13/13 cases, 272 commands compared; `tools/py_test.sh`-style io checks: `tools/py.sh python tools/io_test.py seaclip` passed 14 checks. A refused connection, missing file, directory, bad schema and unicode/emoji inputs are in those cases.

## Not tried

- The interactive REPL, as ported intentionally.
- macOS: the Linux build and tests only; the connection-refused errno is chosen at compile time for macOS but was not run there.
- A connect timeout (only the 30 s read timeout above was measured) and TLS (the real server is plain HTTP).
- SQLite BLOB values (no selected column in this harness can be one).
