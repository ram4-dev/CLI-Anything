# exa

The harness speaks to Exa's REST API (`POST /search`, `POST /contents`) with the same requests as `exa-py` 2.31.0:
same body keys and order (camelCase, `contents` as a nested object for `/search`, top-level content keys for
`/contents`, `maxAgeHours` only for `always = 0` and `never = -1`, default `text` at 10 000 characters added by the
SDK when nothing was asked for), same headers (`x-api-key`, `User-Agent: cli-anything`, `Content-Type:
application/json`, `x-exa-integration: cli-anything`), same base URL resolution (`EXA_BASE_URL` stripped, trailing
slashes dropped, else `https://api.exa.ai`; `EXA_BASE_URL` is read in bytes, invalid UTF-8 kept and
percent-encoded like Python's surrogateescape), same 600 s timeout wording (`HTTPConnectionPool(host=...,
port=...): Read timed out. (read timeout=600.0)`) and the same response parsing (camelCase to snake_case with
non-ASCII keys lowercased like Python, the nine result fields kept when not None, the same errors for malformed
`statuses`, `entities` and all `properties` fields, and for a JSON body that is not an object, `cost_dollars` as
the Python `CostDollars` dataclass text) and the same `ExaWarning` lines on stderr for `/search` response
`warnings`, written raw before results or errors (with the code line in `core/search.py` or
`utils/exa_backend.py`, without repeats).

## Different from Python on purpose

| Command | Python | Blood |
|---|---|---|
| no subcommand or `repl` | opens the interactive REPL | refused with `kit.no_repl`: one line on stderr, nothing on stdout, exit 2 |
| `--describe` | no such option | prints commands and parameters as JSON, exit 0 |
| a redirect to another host, port or scheme | — | the key is sent only to the requested server (`net.Request.own_headers`); on a redirect within the requested server it still goes |
| a transport or URL error the `requests` library words itself | e.g. `Invalid URL 'notaurl/search': No scheme supplied...`, `No connection adapters were found for 'ftp://x/search'`, `Invalid leading whitespace, reserved character(s), or return character(s) in header value: 'key\nline'`, `'latin-1' codec can't encode...` | the same class and exit code with the network layer's own words (`invalid URL`, `invalid URL: only http and https`, `invalid header`); connection failures use `requests`' wording for host, port and url (no userinfo; a DNS failure gives `NameResolutionError`), except that an IPv6 literal keeps the network layer's cause since it does not dial IPv6 |
| `EXA_API_KEY` with non-Latin-1 text | encoded as Latin-1 into the header (`ñ` goes as byte 0xF1); an emoji fails with `UnicodeEncodeError` | sent as UTF-8 (`ñ` goes as two bytes); no client-side refusal; invalid UTF-8 bytes do give Python's `'latin-1' codec can't encode character ...` error |
| `EXA_API_KEY` with a control byte such as `\x01` | sent in the header | rejected by the network layer with `invalid header` |
| the `ExaWarning` line for a `/search` response warning | the absolute path of the installed `cli_anything/exa/core/search.py:58` (or `utils/exa_backend.py:51` for `server status`) | the same package-relative path and line, `cli_anything/exa/core/search.py:58` / `cli_anything/exa/utils/exa_backend.py:51` |

### Error names

- JSON flag: `use_json` (`--json`, root only, as in Python).
- In JSON: the harness has no `kit.Naming` renames: `_handle_errors` prints `{"error": "..."}` without a type, and
  `server status` prints `{"ok": false, "message": "..."}`.
- Unknown class in Blood: not reachable through this harness's envelopes; every failure is the harness's own
  `Error: ...` (plain) or `{"error": ...}` (`--json`), matching Python's `except RuntimeError` / `except Exception`.
- In Python: `Error: <message>` for `RuntimeError`, `Error: Unexpected error: <message>` for anything else, both
  exit 1; `server status` wraps every failure as `[ERROR] Exa API error: <message>`.

## Defects kept for compatibility

- `server status` parses the reply like `search` and prints `Exa API error: 'results'` (or the other parse error)
  for a damaged 200 response, exiting 1.
- `--json` output is not valid JSON for the `cost_dollars` key: `json.dumps(..., default=str)` turns the
  `CostDollars` dataclass into `"CostDollars(total=0.005, search=None, contents=None)"`, a string. Blood copies it.
- `contents --content highlights` also asks for `text` (10 000 characters) because the SDK adds the default text
  option whenever neither `text` nor `summary` was passed; `contents` has no `none` mode.
- `search --content none` sends the SDK's default `{"text": {"maxCharacters": 10000}}` instead of no contents.
- A reply whose JSON is missing `results` fails with `Unexpected error: 'results'`, like Python's `KeyError`.
- `search` and `contents` don't validate dates, location, domains or the query string: whatever Click accepted is
  sent as it is.

## Remaining differences and shared limits

- A lone `\ud800` in a response string becomes `\ufffd` in Blood with `--json`; Python keeps the escape in JSON and
  fails in plain mode encoding UTF-8.
- An argument that is not UTF-8 reaches the query as `\ufffd` instead of Python's surrogate-escaped `\udcff`.
- A JSON response whose result contains an object nested about 1,000 levels deep fails in Python with
  `maximum recursion depth exceeded` (its JSON error envelope) while Blood prints it; from about 10,000 levels
  the shared `kit.loads` overflows the stack (SIGSEGV). Shared code, not changed here.

## Signals

Ctrl-C is the run's single watcher from `kit.start_watched` (`kit/interrupt.blood`): a request checks `inv.interrupted()`
before it starts and `inv.cancelable` cancels it while it waits. Ctrl-C while a request waits for headers or a slow
body, or while stdout is blocked on a full pipe (and also while writing `--help`, `--version` or a usage error),
leaves `\nAborted!\n` on stderr and exits 1, like Click in Python (plain and `--json`; also `server status`).
A blocked pending SIGINT aborts before the body; when SIGINT was already ignored at start it stays ignored and the
request runs to its answer.

## Not tested

- The real Exa API: no key was used (the harness may only be tried against a stand-in). `parity/fake_exa.py` covers
  the requests and answers, including odd shapes (no `results`, non-object results, `costDollars` that isn't an
  object, malformed `statuses`, a table of damaged responses with malformed `entities` and `properties` on
  search, contents and server status, non-text result fields, `warnings` in order and raw, 204, non-JSON body,
  Latin-1 charset, broken UTF-8, slow headers, a slow body and a 200 KB body blocking stdout), and connection
  failures (refused port, path, query, IPv6, uppercase scheme and an unresolvable host) were compared on local or
  reserved names. Blood reached API hosts over TLS 1.3 only (its TLS speaks only TLS 1.3). The default
  `https://api.exa.ai` base URL and `EXA_BASE_URL` invalid UTF-8 bytes were checked by unit test without a request;
  an invalid-UTF-8 base path was also compared on a local stand-in.
- The 600 s timeout itself was not waited out: its wording was unit-tested from the URL pieces and its exit code
  matches Python.
- The shared `kit.loads` limit was probed on a local stand-in: a result with a nested object of 900 levels
  matched; at 1,000 levels Python failed with `maximum recursion depth exceeded` and Blood printed it; at 10,000
  levels Blood crashed with SIGSEGV (Python had already failed).
- `EXA_API_KEY` containing a newline, an emoji or a tab: Python's wording differs or it refuses (see above); only
  the Latin-1 key `ñ`, spaces and invalid UTF-8 bytes (`key\udcff`) were compared on the wire.
- Redirects and a start with SIGINT ignored: compared against the stand-in on two local ports (302 and 307 to the
  same server and to another port, also from `server status`), never against the real API.

## Tried on the real thing

Compared with the Python harness at commit `a4256bd`, the last change to its code, and the Blood code at commit
`438ac7bff3596da254dfe15044404be10741a6c5` (later commits here only update these notes).

Only against `parity/fake_exa.py` (a Python stand-in speaking the API's JSON), a closed local port and a reserved
unresolvable name (`nonexistent.invalid`): every command with and without `--json` matches the Python harness
through `exa-py` 2.31.0. Wire-level edge cases tried by hand on a local stand-in: 204 no content,
`charset=latin-1`, a non-JSON `Content-Type` with a JSON body, invalid UTF-8 inside the body, truncated responses:
same output as Python.
