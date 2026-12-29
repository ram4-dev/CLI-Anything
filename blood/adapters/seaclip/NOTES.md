# seaclip

## Different from Python on purpose

| Command | Python | Blood |
|---|---|---|
| no subcommand / `repl` | opens the interactive REPL | refuses with exit 2 (`kit.no_repl`) |
| `--describe` | Click has no such option (exit 2) | Blood prints its own description on stdout |
| `--version --help` | Click's eager `--version` prints the version | the shared kit answers `--help` first (shared parsing, not fixed here) |
| `SEACLIP_DB` pointing at a directory | sqlite3 reports `disk I/O error` | the adapter reports the same message before opening with `store` |

### Error names

- JSON flag: `--json` (root option `as_json`).
- In JSON: each command catches its backend failure and prints `{"error": "<str(e)>"}` on stdout with exit 1, exactly like Python; uncaught errors keep Python's class and traceback last line.
- Unknown class in Blood: `Traceback (most recent call last):` plus the class on stderr (Python's traceback frames are omitted).
- In Python: caught backend failures use the same `{"error": ...}` JSON; uncaught ones print a Python traceback with the same final `Class: message`.

## Details carried from Python

- Connection refused is reported with requests/urllib3's exact message (`HTTPConnectionPool(...): Max retries exceeded with url: ... (Caused by NewConnectionError(...))`), with errno 111 on Linux and 61 on macOS.
- HTTP non-2xx and invalid JSON go through `net`'s `raise_for_status()` and `Reply.json()`, which give requests' messages.
- The direct SQLite queries are the same SELECTs and orderings as Python; column types come back as Python's sqlite3 returns them (integers, text, NULL).
- Human output reproduces `ReplSkin` (colors only on a terminal without `NO_COLOR`/`CLI_ANYTHING_NO_COLOR`): success/error/info lines, status lines, `status_block` and the box-drawing table with 40-character cells.
- `activity list` in human mode looks up `timestamp`, `type`, `detail`/`message` while the query selects `event_type`, `summary`, `created_at`, so its table cells are empty, as in Python; `agent list` looks up `label` and `scheduler list` looks up `name`/`cron`, none of which are selected, so those columns are empty too. JSON has the real columns.
- The interactive REPL is not ported.

## Defects kept for compatibility

- Same defects as above (the human tables print blanks for columns the query does not select).
- The backend timeout is 30 seconds for every request; a request that hangs waits that long in both versions.
- Errors from commands are caught and printed either as JSON on stdout or as the red cross line on stderr, with exit 1, exactly where Python catches `Exception`. Rendering errors after a successful call (for example a non-dict item in a list) are uncaught, as in Python.
- `SEACLIP_URL` / `--url` empty value falls back to the next source (`--url` then env then `http://127.0.0.1:5200`), trailing `/` stripped.

## Tried with the stand-in

`parity/fake_seaclip.py` is an HTTP server with state (issues, pipelines, schedules) and mode prefixes for errors, bad JSON, odd responses, echo of query/body and slowness; the case also builds SQLite databases (`seed.db`, `empty.db`, `notables.db`, `nocol.db`, a text file and a directory as `SEACLIP_DB`). All 13 parity cases and the io checks passed (`blood/verify.sh seaclip`).

## Not tried on the real thing

SeaClip-Lite was not installed or run here: there is no local copy of its FastAPI server or real database, and no accounts or real data were used. The HTTP contract is covered only by `parity/fake_seaclip.py`, and the SQLite reads by databases generated in the case.
