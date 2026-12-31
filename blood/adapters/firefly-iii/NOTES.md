# firefly-iii

## Different from Python on purpose

| What | Python | Blood |
|---|---|---|
| Base URL credentials in error messages | — | every URL printed in an error (connection failure, invalid URL) omits any `user:pass@` userinfo; the request itself still uses the configured URL |
| Path data from commands | — | every value that goes into a path segment is percent-encoded as one segment; `.` and `..` are double-encoded so URL dot-segment removal cannot change the endpoint |
| Invalid Authorization header value | — | reported as `requests.exceptions.InvalidHeader` without repeating the header value |
| A reply cut after the request was sent | `Cannot connect...` for closed/reset/malformed replies, or `Request failed: ('Connection broken: IncompleteRead...` for a truncated body | `Request failed: <shared client detail>`; a post-request cut is never reported as a failed connection |
| Integer options with more than 4300 digits | Click reports `Invalid value for '--id': '...' is not a valid integer.` | the same message and exit 2 before the command request (the adapter checks the limit that the shared `kit` parser does not enforce) |
| Interactive mode | opens the prompt_toolkit REPL | refused with `kit.no_repl` (exit 2); `repl` is not a command |
| `--describe` | no such option (exit 2) | Blood's command description (exit 0) |

## Error names

- JSON flag: `use_json`.
- Root callback failures (`RuntimeError` from the `/api/v1/about` validation: missing config, connection, 401, HTTP error) print `Error: <message>` on stderr and leave 1, in plain and `--json` mode alike. Root missing-config output is the five-line usage text, exit 1.
- Other exceptions during validation (invalid URL/schema, invalid header, truncated reply) are uncaught tracebacks: Python prints `requests.exceptions.InvalidURL`, `requests.exceptions.MissingSchema`, `requests.exceptions.InvalidSchema`, `requests.exceptions.InvalidHeader`, `requests.exceptions.ReadTimeout` or `requests.exceptions.ChunkedEncodingError`; Blood uses `traceback: true` and prints the same class line.
- Command failures are uncaught `RuntimeError` tracebacks in Python (last line `RuntimeError: <message>`); Blood reports them through `kit.start` with `traceback: true`. `parity` masks tracebacks to `CRASH <last line>` on both sides; `--json` does not wrap command errors in an error envelope (same as Python).
- `info status` catches every exception itself, prints `Connection failed: <e>` on stderr and leaves 0 (keeping any stdout already written), with and without `--json`.
- Like Python, the root callback constructs the REPL skin before Click parses the subcommand: with stdin not a terminal it writes `Warning: Input is not a terminal (fd=0).` on stderr after validation and before subcommand option errors; with stdout a terminal it writes prompt_toolkit's cursor sequence `ESC[?12lESC[?25h` before output. A failed root validation does not print either.
- Command output is `json.dumps(..., indent=2, ensure_ascii=False)` with `--json`; otherwise the harness's small `  key: value` / `  id: name` / `  Total:` shape, including Python's `AttributeError`/`TypeError` wording on malformed reply shapes.

## Defects kept for compatibility

- `--preset` is accepted at the root and otherwise ignored.
- `budgets limit-create` sends the currency code in `currency_id`; `rules test --data` sends the string as a JSON string instead of parsing it; `info status` ignores `--json`.
- Update commands omit empty strings and omit `--rule-group-id 0`; an update with no fields prints `Error: At least one update field is required` (or `Error: Amount is required` for `budgets limit-update`) on stderr and exits 0 without a command request.
- Delete commands ask for confirmation with Click's `[y/N]` prompt (stdout) unless `--yes`; empty input, `n` and EOF abort with `Aborted!` on stderr and exit 1; invalid input prints `Error: invalid input` and asks again.
- HTTP errors map to the Python messages for 401, 404, 422 (including JSON `message`, missing `message` and non-object 422 bodies) and other statuses; 204 returns `{"status": "success", "code": 204}`; malformed 200 JSON becomes `RuntimeError: Request failed: <JSONDecodeError>`; request timeouts become `Request timeout, please check network connection`.
- `transactions create` and `piggy-banks add-money` default `--date` to local today.
- Non-ASCII `Authorization` header values up to U+00FF: Blood's shared `net` serializes header text as UTF-8 where Python sends Latin-1 bytes; values wider than U+00FF fail with Python's `'latin-1' codec can't encode character ...` `UnicodeEncodeError` before any request. Invalid UTF-8 environment bytes are kept (base URL bytes percent-encoded like Python's surrogatepass, PAT gives the Python `UnicodeEncodeError`).
- The shared `kit` boolean error lists the recognized values quoted (`'', '0', ...`); Python Click 8.3 lists them unquoted (accepted in parity).
- No command reads or writes local files and no command launches a program.

## Pending

- Ctrl-C handling for requests and confirmation prompts is pending the shared signal-watcher/output pieces (#117): the adapter uses `net.send` and a plain input read, with no signal watcher, no temporary files and no own writes; Ctrl-C is not tested. Complete in the short second pass when that lands.
- A shared `kit` helper for confirmation prompts would replace the small manual read; Ctrl-C abort behaviour in the prompt is part of the same pending piece.

## Tried on the real thing

Not tried on a real Firefly III instance: no installation or account of one was available here. Everything was checked against the deterministic stand-in `parity/fake_firefly-iii.py` (it never reaches a real service): every command with and without `--json`, all option combinations sampled in `ALL_COMMANDS`, validation/auth/HTTP/response-shape errors, malformed and cut replies, redirects (Authorization dropped on another port), invalid base URLs and credentials redaction, non-UTF-8 environment bytes, big integers and the 4300-digit limit, path escaping, query/body encoding, stdin, help/usage/`--describe`, confirmation prompts through pipes and a pty (yes/no/empty/invalid), and the interactive mode through a pty. `blood/verify.sh firefly-iii` runs the same cases on the final commit.
