# slay_the_spire_ii

All 27 commands and options are ported (the Python harness has 28 counting the interactive `repl` command, which is
not ported). The harness has no `--json` flag: every successful command prints JSON, as Python does, and `--json` is
refused as an unknown option with exit 2 like Python. The stand-in bridge server is
`parity/fake_slay_the_spire_ii.py` and the comparison is `parity/cases/slay_the_spire_ii.py` (commits `1866dbe` and `87dffb5`).

## Different from Python on purpose

| Situation | Python | Blood |
|---|---|---|
| Help and usage program name | hardcodes its console script `cli-anything-sts2` | the Blood binary `cli-anything-slay_the_spire_ii` prints its own name from `spec.sh`; the longer name also wraps the 80-column Usage header over more lines |
| No subcommand, `repl` | interactive mode | refuses with exit 2 (shared by every port) |
| `--describe` | `No such option: --describe`, exit 2 | prints its own description as JSON, exit 0 (shared by every port) |

Parity cases `help everywhere` and `usage errors` are accepted with an exact check that the only difference is that
program name (and the Usage header wrap it causes); `--describe` and `interactive mode not ported` have their own
exact checks. Nothing else differs on purpose: there are no files, no code execution from files and no environment
variables, so the other Python behaviors are copied and listed below.

### Error names

- JSON flag: none. `--json` is an unknown option (exit 2), as in Python.
- In JSON: errors are not JSON. A caught failure prints `Error: <message>` on stderr with exit 1, like Python's
  `click.ClickException`; `ApiError`/`RuntimeError` and `ValueError` (including `UnicodeDecodeError` and the
  `int()` errors of `--kv`) are reported that way in both.
- Unknown class in Blood: `Traceback (most recent call last):` and the class line on stderr with exit 1:
  `TypeError` for `--kv action=...`, `OverflowError` for an infinite `--timeout`, `TimeoutError` when the
  server accepts the connection but does not answer in time, `http.client.InvalidURL` for control characters in
  the URL or a non-numeric port, `AttributeError` from a non-object shop item in a state.
- In Python: the same uncaught tracebacks; parity keeps only the last line of a traceback on both sides, so the
  class and message are compared exactly.

## Defects kept for compatibility

- Every command prints JSON; there is no human-readable output and no `--json` flag.
- A response timeout (server accepted the connection but did not answer within `--timeout`) is an uncaught
  `TimeoutError: timed out` traceback with exit 1, not the friendly connection message; only connection/URLError
  failures show `Cannot connect to the game bridge API. Is the game running with the bridge mod enabled?`.
  `--timeout 0` fails as that connection error (non-blocking connect); a negative timeout gives
  `Error: Timeout value out of range`; NaN gives `Error: Invalid value NaN (not a number)`; ±inf gives an uncaught
  `OverflowError` traceback.
- HTTP errors use only the status code and the response body decoded as UTF-8 with replacement
  (`HTTP <code>: <text>`), ignoring the reason phrase; a 204/2xx with an empty body fails JSON parsing.
- Redirects: 301/302/303 on POST become GET with no body and no Content-Type; 307/308 on POST are not followed and
  fail with `HTTP 307: <body>`/`HTTP 308: <body>`; GET follows 301/302/303/307/308; a missing Location/URI is an
  HTTP error; a redirect to a scheme outside http/https/ftp is an HTTP error; repeated targets stop at 4 repeats
  and 10 distinct URLs; 300 and 304 are HTTP errors. GET responses are decoded as strict UTF-8 and parsed by
  Python's JSON rules (NaN/Infinity accepted, duplicate keys keep the first position and the last value).
- A non-object JSON response reports Python's type name (`Expected object response, got: list`); a non-JSON body
  reports the first 200 characters of the text (`Expected JSON response, got: ...`), and invalid UTF-8 reports
  CPython's `UnicodeDecodeError` message.
- `action --kv` follows Python `str.isdigit()` and `int()`: decimal digits from all Unicode scripts (and the
  Unicode digit blocks) become integers, including fullwidth and Arabic-Indic digits; superscripts, circled digits
  and mixed invalid digit characters fail with `invalid literal for int() with base 10: ...`. `true`/`false`
  are matched case-insensitively (ASCII); duplicate keys keep the first position and the last value; a key named
  `action` crashes with Python's duplicate-keyword `TypeError` before any request; an invalid `--kv` error wins
  over the request error.
- State normalization: an unknown/falsy `state_type` becomes `unknown` (non-string values through Python
  `str()`); wrong-typed nested fields are replaced by `{}`/`[]`; absent numeric fields default to 0/false but
  an explicit `null` stays null; a shop item that is not an object raises the same `AttributeError`.

## Tried on the real thing

Not tried: Slay the Spire 2 (Steam) with the STS2_Bridge mod is not installed in this environment and no test talks
to a real game or its default `localhost:15526` address. All testing is against `parity/fake_slay_the_spire_ii.py`
on a free loopback port (an empty `--base-url` fails before any request). The stand-in covers all 27 commands, every
`normalize_state` branch (valid, missing and wrong-typed fields), HTTP statuses and redirects, malformed and
invalid-UTF-8 bodies, URL edge cases (empty, no scheme, spaces, non-ASCII, fragments/queries, percent-encoding),
timeouts, Ctrl-C during a request and with SIGINT already ignored, and the exact request method, path, query,
Content-Type and JSON body each command sends (the server echoes them back for comparison). Ctrl-C and the signal
cases were checked against the stand-in only. `blood/verify.sh slay_the_spire_ii` (with `heavy-turn --mem 2G`)
ended `ALL GREEN` on the tree of commits `c773d94`, `1866dbe`, `87dffb5` plus this file.
