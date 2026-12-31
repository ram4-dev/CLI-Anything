# slay_the_spire_ii

All 27 commands and options are ported (the Python harness has 28 counting the interactive `repl` command, which is
not ported). The harness has no `--json` flag: every successful command prints JSON, as Python does, and `--json` is
refused as an unknown option with exit 2 like Python. The stand-in bridge server is
`parity/fake_slay_the_spire_ii.py` and the comparison is `parity/cases/slay_the_spire_ii.py` (initial cases in
commits `1866dbe` and `87dffb5`, later cases in `0c40da7`, `35883c0`, `89e4e84` and `86c817f`).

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
  `click.ClickException`; `ApiError`/`RuntimeError` and `ValueError` (including `UnicodeDecodeError`, the
  `int()` errors of `--kv` and its 4300-digit limit) are reported that way in both.
- Unknown class in Blood: `Traceback (most recent call last):` and the class line on stderr with exit 1:
  `TypeError` for `--kv action=...` or `--kv self=...`, `OverflowError` for a `--timeout` outside CPython's
  nanosecond timestamp range (including both infinities, `1e10` and `-1e300`), `TimeoutError` when the server
  accepts the connection but does not answer in time, when the connect queue is full or when the TLS handshake
  times out, `http.client.InvalidURL` for control characters in
  the URL or a non-numeric port, `AttributeError` from a non-object shop item in a state, and
  `http.client.RemoteDisconnected`, `ConnectionResetError`, `BrokenPipeError`, `http.client.BadStatusLine` and
  `http.client.IncompleteRead` when the connection is cut while sending or after the request was sent (including
  a reset during the TLS handshake).
- In Python: the same uncaught tracebacks; parity keeps only the last line of a traceback on both sides, so the
  class and message are compared exactly.

## Defects kept for compatibility

- Every command prints JSON; there is no human-readable output and no `--json` flag.
- The shared `net` client does not say in which phase a connection was cut or timed out. A cut whose phase is
  unknown therefore reports its own error in Blood (`ConnectionResetError`, `BrokenPipeError`, `TimeoutError`),
  never `Cannot connect to the game bridge API. Is the game running with the bridge mod enabled?` after the
  request may have reached the game, because saying it could not connect invites repeating an action. `Cannot
  connect` is kept for what certainly did not arrive: refused connections, a name that does not resolve, an
  invalid address and a cut during the TLS handshake before anything was sent (which may report either exact
  text).
  - A response timeout (server accepted the connection but did not answer within `--timeout`) is an uncaught
    `TimeoutError: timed out` traceback with exit 1 in both, not the friendly connection message.
  - A connect timeout (full connect queue) and a TLS handshake timeout are also an uncaught `TimeoutError:
    timed out` traceback in Blood; Python prints the `Cannot connect` message.
  - A reset during the TLS handshake (`https` against a server that resets) is an uncaught
    `ConnectionResetError: [Errno 104] Connection reset by peer` traceback in Blood, or sometimes the `Error:
    Cannot connect ...` message when the reset happens before anything was sent as Python reports; both exact
    texts are accepted for that phase. Python prints `Cannot connect`.
  - Sending a request body over 1 MB to a server that closes without reading it is an uncaught
    `ConnectionResetError: [Errno 104] Connection reset by peer` or `BrokenPipeError: [Errno 32] Broken pipe`
    traceback in Blood; Python prints `Cannot connect`.
  Parity case `connection cut phases` pins the exact text on both sides for the TLS reset, the large body
  send, the connect timeout and the TLS handshake timeout; the response timeout is in `timeouts`.
  `--timeout 0` fails as the connection error (non-blocking connect); a negative timeout inside CPython's
  range gives `Error: Timeout value out of range`; NaN gives `Error: Invalid value NaN (not a number)`; values
  too large for CPython's nanosecond timestamp (including ±inf; observed: `9223372036.854774` is accepted,
  `9223372036.854776` and `-9223372036.854778` overflow, `-9223372036.854776` is out of range) give an
  uncaught `OverflowError: timestamp out of range for platform time_t` traceback. All of these fail before any
  request is sent.
- After a request has been sent, a connection that ends without answering shows `http.client.RemoteDisconnected:
  Remote end closed connection without response`, a reset shows `ConnectionResetError: [Errno 104] Connection reset
  by peer`, a non-HTTP reply shows `http.client.BadStatusLine` with `net`'s `bad reply at byte 0` instead of
  Python's status line, a cut response body shows `http.client.IncompleteRead` with the neutral
  `unexpected EOF before response body completed` instead of Python's byte counts, and a 1xx reply shows
  `Error: HTTP 101: ...`. More framing differences after the action was sent, all with the action arriving
  once and none saying "Cannot connect": a cut status line (`HTTP/1.1 2`) is `RemoteDisconnected` in Blood
  where Python says `http.client.BadStatusLine: HTTP/1.1 2`; cut headers are `RemoteDisconnected` where Python
  prints `Error: Expected JSON response, got: `; an invalid chunk size is `http.client.BadStatusLine: bad
  chunked body at byte 0` where Python says `http.client.IncompleteRead: IncompleteRead(0 bytes read)`; and a
  fake gzip response fails with `Error: game bridge request failed: response decoding failed` where Python
  prints the JSON. Parity cases `post-send connection cut`, `post-send bad status and truncated`, `post-send
  1xx` and `post-send framing differences` cover GET and POST and check that the stand-in received each
  request once.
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
- `action --kv` follows Python `str.isdigit()` and `int()`: decimal digits from the Unicode decimal
  blocks listed in `coerce.blood` (not all Unicode scripts; the mathematical digits U+1D7CE–U+1D7FF are
  included) become integers, including fullwidth and Arabic-Indic digits; superscripts,
  circled digits and mixed invalid digit characters fail with `invalid literal for int() with base 10: ...`. More
  than 4300 decimal digits in one value fail before any request with `Error: Exceeds the limit (4300 digits) for
  integer string conversion: value has N digits; use sys.set_int_max_str_digits() to increase the limit`.
  `true`/`false` are matched case-insensitively (ASCII); duplicate keys keep the first position and the last
  value; a key named `action` or `self` crashes with Python's duplicate-keyword `TypeError` (in key order)
  before any request; an invalid `--kv` error wins over the request error.
- Integer arguments and options (`play-card`, `use-potion`, `--ascension`, every index option) are sent as the
  exact integer, including values outside i64; more than 4300 decimal digits in an integer argument fail with
  Click's usage error (exit 2) before any request, counting the decimal digits of the text as written (leading
  zeros included; sign, underscores and spaces not counted) and showing that original text in the error as
  Python does. The check is by value, not by position: any raw argument (whole, or what follows its first `=`)
  that spells that same integer with more than 4300 decimal digits is refused, so a false positive is possible
  only if another argument holds that same long number. Parity case `refused before request` checks that the server
  received nothing for all the pre-send failures, and `big integers exact` covers every integer command.
- State normalization: an unknown/falsy `state_type` becomes `unknown` (non-string values through Python
  `str()`); wrong-typed nested fields are replaced by `{}`/`[]`; absent numeric fields default to 0/false but
  an explicit `null` stays null; a shop item that is not an object raises the same `AttributeError`.

## Shared pieces and runtime differences

- An argument that is not UTF-8 reaches the request body as U+FFFD (`\ufffd` in the JSON text); Python keeps it
  as the surrogate escape `\udcff`.
- A lone surrogate escape in a response is printed as U+FFFD; Python's JSON writer fails with
  `'utf-8' codec can't encode character ... surrogates not allowed`.
- HTTP uses the shared `net` client, which was not changed. Observed with local probes: paths are normalized
  (`/x/../y` becomes `/y`, `%zz` becomes `%25zz`, `|{}` becomes `%7C%7B%7D`); the Host header lowercases the
  name and strips leading zeros from the port (`LOCALHOST:046517` becomes `localhost:46517`); `user:pw@` is
  accepted and sends Basic auth; `host.` and `host:port:` are accepted while `0x7f.1`, `2130706433` and
  `data:` are refused; redirect `Location` values with a non-UTF-8 byte (0xF1 becomes the UTF-8 of U+FFFD) or a
  backslash resolve differently, and space/other non-ASCII Location values can differ; requests send
  `User-Agent: blood` and `Accept-Encoding: gzip, deflate`, and a gzip response is decoded (Python does not
  decompress it); more than 100 response headers and header lines over 65536 bytes are accepted (Python raises
  `HTTPException` / `LineTooLong`).
- `kit.loads` (shared, not changed) has no depth limit: at about 10000 nesting levels Blood crashes with SIGSEGV
  (shell exit 139) where Python reports `maximum recursion depth exceeded`; at 2000 levels Python fails and Blood
  prints the whole response.
- With stdout closed (`>&-`), Blood's runtime redirects stdout to `/dev/null` and exits 0 for `raw-state`;
  Python exits 1. This is runtime behavior, not the adapter.
- Ctrl-C while printing a large response prints `\nAborted!\n` and exits 1, as Click does in Python, to a
  full pipe, a regular file and a terminal nobody reads. The write runs in another task, so a blocked write to an
  unread terminal still leaves the main task watching the one SIGINT watcher, which prints `Aborted!` and exits
  without waiting for it. Parity cases `ctrl-c while printing to a pipe` and `ctrl-c while printing to a file`
  read one byte of output before sending SIGINT; `ctrl-c while printing to an unread pty` waits until the write
  is blocked on the pty and repeats 20 times. The same watcher stays open from the request through the output,
  so a signal between the response and printing is not lost either.

## Tried on the real thing

Not tried: Slay the Spire 2 (Steam) with the STS2_Bridge mod is not installed in this environment and no test talks
to a real game or its default `localhost:15526` address. All testing is against `parity/fake_slay_the_spire_ii.py`
on a free loopback port (an empty `--base-url` fails before any request). The stand-in covers all 27 commands, every
`normalize_state` branch (valid, missing and wrong-typed fields), HTTP statuses and redirects, malformed and
invalid-UTF-8 bodies, URL edge cases (empty, no scheme, spaces, non-ASCII, fragments/queries, percent-encoding),
timeouts, Ctrl-C during a request and while printing and with SIGINT already ignored, pre-send refusals, exact big
integers, post-send cut/reset/non-HTTP/truncated/1xx responses after GET and POST, and the exact request method,
path, query, Content-Type and JSON body each command sends (the server echoes them back for comparison). Ctrl-C
and the signal cases were checked against the stand-in only; the URL, header, limit, depth and surrogate
differences above were probed with ad-hoc local HTTP servers on loopback. `blood/verify.sh slay_the_spire_ii`
(with `heavy-turn --mem 2G`) ended `ALL GREEN` on the tree of commits `c773d94`, `1866dbe`, `87dffb5`,
`0c40da7`, `35883c0`, `89e4e84`, `86c817f`, `5391922`, `b78e600`, `f75915d`, `5d3dabd`, `895980b`, `59a2630`,
`8ce1d27`, `64e9725`, `9f1bb08` plus this file.
