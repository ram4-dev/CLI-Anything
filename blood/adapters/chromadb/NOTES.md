# chromadb

The harness speaks ChromaDB's v2 HTTP API (`/api/v2/heartbeat`, `/api/v2/version` and `/api/v2/tenants/default_tenant/databases/default_database/...`) with the same paths, methods, JSON bodies and key order as the Python harness in the cases compared here, `Content-Type: application/json` on every request of the session, no timeout (requests' default), and the same response reading (`raise_for_status` with requests' reason-phrase wording, `r.json()` ignoring the content-type, and the empty-body default `{"status": "ok"}` for document add and delete). Connection failures use `requests`' wording for host, port and url without userinfo (`HTTPConnectionPool(host=..., port=...): Max retries exceeded with url: ...`), and invalid host or port forms use its `Failed to parse`, `Invalid URL` and `No connection adapters were found` wording. The shared network layer still differs from requests in the cases listed under Remaining differences.

## Different from Python on purpose

| Command | Python | Blood |
|---|---|---|
| no subcommand | opens the interactive REPL | refused with `kit.no_repl`: one line on stderr, nothing on stdout, exit 2 |
| `--describe` | no such option | prints commands and parameters as JSON, exit 0 |
| collection names and ids | — | percent-encoded as one path segment; `.` and `..` are refused with `Refusing path segment '<name>'` |
| userinfo in `--host` | — | left out of URL parse, connection and HTTP status error messages |
| any command | creates `~/.cli-anything-chromadb/` (the REPL history folder) at startup | writes nothing to `HOME` |
| subcommand environment variables | Click reads `CHROMADB_CLI_<COMMAND>_...` | refused before any request with `Subcommand environment variables are not supported yet: NAME` (plain `  ✗ ...` on stderr, JSON `{"error": ...}`, exit 1) |
| an argument whose bytes aren't UTF-8 | decodes it with `surrogateescape` and sends it | refused before any request with `  ✗ Argument is not valid UTF-8` (JSON `{"error": ...}`), exit 1 |
| `CHROMADB_CLI_HOST` or `CHROMADB_CLI_USE_JSON` set to bytes that aren't UTF-8 | not compared | refused before any request with `  ✗ Environment variable NAME is not valid UTF-8` (JSON `{"error": ...}`), exit 1; a CLI option still overrides that variable |

### Error names

- JSON flag: `use_json` (`--json`, root only; the root environment variables `CHROMADB_CLI_HOST` and `CHROMADB_CLI_USE_JSON` work as with Click's `auto_envvar_prefix`, and CLI options win).
- In JSON: each command catches its own exceptions and prints `{"error": "..."}` on stdout, without a type and without the command prefix, exit 1.
- In Python: the same, and in plain mode `  ✗ <prefix>: <message>` on stderr, exit 1; the prefix is `Server unreachable`, `Failed to create collection`, `Failed to list collections`, `Failed to get collection info`, `Failed to delete collection`, `Failed to add documents`, `Failed to get documents`, `Failed to delete documents`, `Failed to count documents` or `Query failed`. Click's usage errors leave 2 with the usage text.
- Unknown class in Blood: none reaches the common envelope; command failures are the harness's own messages (plain on stderr, or `{"error": ...}` with `--json`).

## Defects kept for compatibility

- `--json` errors on stdout carry only the exception text, while plain errors add the command's prefix.
- Document add and delete treat an empty 200 body as `{"status": "ok"}` (shown by `--json`); collection delete ignores the response body and reports `{"status": "deleted", "name": ...}`.
- Document add does not check that `--id` and `--document` counts match; the server decides. Collection create parses `--metadata` and sends it only when the parsed value is truthy (so `null`, `{}`, `""` and numbers are omitted; whitespace or invalid JSON fails). Document add resolves the collection before parsing `--metadata`, so a missing collection wins.
- Document get and query plain output index `documents` and `metadatas` by position and fail mid-print on missing or short arrays with Python's `IndexError`/`KeyError`/`TypeError` wording; query search does not validate `--n-results` (negative numbers go to the server).
- Plain heartbeat and collection create print their success line before failing if the response is not a JSON object.
- `--limit`, `--offset` and `--n-results` accept integers beyond 64 bits exactly; more than 4300 digits are refused at parse time with Click's usage error (`Invalid value for '--limit': '...' is not a valid integer.`, exit 2), as Python's `int()` does.
- `--host` gets no client-side validation beyond what the network layer reports; trailing slashes are stripped before the path is added.

## Remaining differences and shared limits

- A response cut mid-body reports the shared network layer's wording `('Connection aborted.', RemoteDisconnected('Remote end closed connection without response'))` where Python says `('Connection broken: IncompleteRead(3 bytes read, 97 more expected)', ...)`; it is still a connection error and never says it could not connect.
- Terminal codes that come from server data are kept in plain stdout (written raw like Python's `print`) but dropped from stderr when stderr is not a terminal, because stderr goes through `kit.echo_err`; Python's `print(..., file=sys.stderr)` keeps them.
- A lone surrogate escape in a response string becomes U+FFFD in Blood's shared `kit.loads`; Python keeps it in JSON output and may fail encoding UTF-8 in plain output.
- The shared JSON parser (`kit.loads`, #121) has no digit or nesting limits: an integer over 4300 digits in a response is printed where Python fails with `Exceeds the limit`, 1000 nested levels print where Python fails with `maximum recursion depth`, and 100000 levels crash the process.
- The shared network layer (`net`) differs from requests in these cases: `--host http://[::1]:PORT` fails; host forms `127.1`, `2130706433` and `0x7f.1` are rejected; a 4xx/5xx error replaces the server's reason phrase with a fixed table (418 and 499 were compared); a status line `HTTP/1.1 200` without a reason phrase gives `ConnectionResetError`; broken gzip and `BadStatusLine` wording differ; and `DELETE` goes without `Content-Length: 0`.
- Blood's TLS speaks only TLS 1.3 and is unaudited; `https://` was not tried against a real server.
- There is no request timeout in either harness: a server that accepts and never answers waits forever.

## Pending

- #120 (shared environment options): root `CHROMADB_CLI_HOST` and `CHROMADB_CLI_USE_JSON` are reproduced here; a subcommand environment variable (for example `CHROMADB_CLI_COLLECTION_DELETE_NAME`) is refused before any request, where Python reads it.
- #133 (shared Ctrl-C and output pieces; the kit piece is #117): this adapter has no signal watcher and does not test Ctrl-C. Click's `\nAborted!\n` with exit 1 during an in-flight request is not reproduced yet; the plain outcome is `kit.Outcome.Done` with `raw`/`err` and will be replaced by the shared output piece when it lands.
- #118 and #119 do not apply: the harness edits no files and launches no programs.

## Tried on the real thing

The review fixes were compared at commit `a8272c6d996b11eafb40d8018148ff08f2431d74` (later commits on this branch only edit `NOTES.md`) with `parity/run.sh chromadb` against `parity/fake_chromadb.py`, closed local ports (`127.0.0.1:1`) and the reserved name `nonexistent.invalid`: every command and option with and without `--json`, non-finite metadata, non-string server ids, root and subcommand environment variables (including non-UTF-8 values), non-UTF-8 argument bytes, oversized integers in option order, long document dicts, userinfo in status errors, odd names, damaged JSON and odd response shapes, 404/500 statuses, invalid `--host` forms, connections closed before a response and mid-body, and stdin ignored. No request went to `localhost:8000` or the default host. `blood/verify.sh chromadb` with `heavy-turn --mem 2G` ran on the final branch HEAD (whose only later change is this `NOTES.md` edit). No live ChromaDB server was started for these review fixes.

Earlier, at Blood code commit `19407069d546507d1e3a8b959bc57d1bcaa57f85` and with the chromadb harness unchanged since commit `ebd6101`, the port was compared against `parity/fake_chromadb.py`, closed local ports (`127.0.0.1:1`) and the reserved name `nonexistent.invalid`: every command and option with and without `--json`, multi-step collection/document/query work, odd names (slash, dot segments, `?`, `%`, `#`, spaces, accents, emoji, `+`), odd server ids, damaged JSON and odd response shapes, 404/500 statuses, invalid and unsupported `--host` forms, userinfo in `--host`, connections closed before a response and mid-body, and stdin ignored. No request went to `localhost:8000` or the default host. On ChromaDB 1.5.9 started in a temporary folder with `uvx --from chromadb chroma run --path <tmp> --host 127.0.0.1 --port <port>`, both harnesses ran 18 steps (server heartbeat and version, collection list/create/info/delete, document add/count/get/delete, query search, plain and `--json`) and matched after masking collection ids, the port and the heartbeat value. On that server document add answered 422 and document count/query answered 405 for these v2 paths; both implementations reported the same errors.
