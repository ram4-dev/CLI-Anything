# wiremock

All 25 commands and options are ported (no interactive mode exists in this harness). The stand-in server is
`parity/fake_wiremock.py`; the comparison is `parity/cases/wiremock.py`.

## Different from Python on purpose

| Situation | Python | Blood |
|---|---|---|
| `WIREMOCK_HOST`, `WIREMOCK_PORT`, `WIREMOCK_SCHEME`, `WIREMOCK_USER`, `WIREMOCK_PASSWORD` or `WIREMOCK_JSON` set to bytes that aren't UTF-8 | not compared | refuses with `✗ Environment variable NAME is not valid UTF-8` (JSON: `{"status": "error", "message": ...}`) and exit 1, before any request. A CLI option still overrides that variable |
| A stub id or scenario name in a path (`stub get`, `stub delete`, `scenario set`) with `/`, `?`, `#`, `%`, `.` or `..` | — | ids are escaped as one path segment |
| `stub import FILE` or `stub create @FILE` whose file name isn't UTF-8 | opens the file (`non-UTF-8 file paths` compares success) | opens the file from the raw bytes with the same output; the parity case is not run on macOS, with a notice, because macOS refuses to create file names that are not valid UTF-8 |
| Any other argument whose bytes aren't UTF-8 | decodes it with `surrogateescape`; `non-UTF-8 arguments` compares the difference | refuses with `✗ Argument is not valid UTF-8` (JSON: `{"status": "error", "message": ...}`) and exit 1, before any request |
| `--describe` | `No such option: --describe`, exit 2 | prints its own description as JSON, exit 0 (as every Blood port) |
| `[link=URL]` markup in a terminal | OSC 8 link with a random numeric id (`getrandbits(24)`) | OSC 8 link with id `1`; same URL, text and styles. Parity masks only the link's `\x1b]8;id=\d+;` on both sides |

Nothing reached a server with a non-UTF-8 value: each case in `wiremock.py` (`env bytes host`, `port`,
`scheme`, `user`, `password`, `json`) asks the local stand-in's `/__hits` how many admin requests arrived and checks it is 0 on
both sides, and checks that the test credentials appear in no output or file. `env bytes overridden by CLI` proves
the CLI options still win and the request goes to the stand-in with Basic auth.

### Error names

- JSON flag: `json_mode` (`--json`, env `WIREMOCK_JSON`).
- In JSON: every caught failure prints `{"status": "error", "message": ...}` on stdout with exit 1 and no class name,
  as Python's `error()`; `--json` is parsed before the command, as Click does.
- Unknown class in Blood: `serve` catches `kit.Fail` and prints it with the same `error()` envelope (`✗ message` on
  stderr without `--json`). In Python every command's `except Exception` calls `error(str(e), json_mode)`.
- Markup errors are reported as Python's `MarkupError` message through the same envelope (for example
  `closing tag '[/]' at position 0 has nothing to close`).
- Usage errors (bad option, missing argument, bad `--port`, bad boolean from `WIREMOCK_JSON`) keep Click's exit 2 and
  usage text.

## Tables (rich 15.0.0)

`requirements.txt` pins `rich==15.0.0`, the dependency `setup.py` requires (`rich>=13.0`), so parity's Python
side renders what a person installing the harness sees. `richstyle.blood`, `richtext.blood`, `richtable.blood`,
`unidata.blood` and `emojidata.blood` implement only the part of rich `print_table` uses:

- `Table(title=title, show_header=True)` with rich's default `HEAVY_HEAD` box, padding and title (`table.title`
  italic), bold header, column measurement and width collapse with rich's `ratio_reduce` rounding, title wrapping and
  centering, header bottom alignment, multi-line cells, ellipsis truncation of cells, folding of title words, empty cells
  and empty rows, cropping to the console width.
- Console size like rich's `Console()`: `COLUMNS`/`LINES`, otherwise the first terminal winsize among file
  descriptors 0, 1 and 2, otherwise 80. A dumb terminal (`TERM=dumb` or `unknown` while stdout is a terminal) gives 80
  columns and no styles.
- Color detection like rich: stdout isatty, `TTY_COMPATIBLE=0|1`, `FORCE_COLOR`; terminal color system from
  `COLORTERM` (`truecolor`/`24bit`) and `TERM` suffix (`kitty`/`256color` eight-bit, `16color` or otherwise standard),
  with rich's downgrades (standard palette matching, truecolor to eight-bit HLS). No terminal or dumb terminal emits no
  ANSI; `NO_COLOR` (non-empty) removes colors but keeps bold/italic/etc. and links, as rich does.
- Markup and text: `[bold]`, `[/]`, named closing tags with style normalization, nested and conflicting
  attributes/colors, `not` attributes, the named colors of rich, `#rrggbb`, `rgb(r,g,b)`, `color(N)`, `default`,
  `on <color>`, `link=URL`, escaped `\[` and `\\[`, loose brackets, invalid/unknown tags left unstyled,
  `MarkupError` for bad closing tags with rich's position message, tabs, control characters, and rich's emoji
  shortcodes (including `-emoji` and `-text` variants). Cell widths, grapheme splits and narrow-to-wide handling
  follow rich 15.0.0's Unicode 17.0.0 tables.

Parity cases `rich tables at 40`, `80` and `200` seed stubs, requests and scenarios with long, empty and odd
names at those columns, plus markup, emoji, newlines, title markup and markup errors (`markup errors`, `column env odd`).
`rich tables through pty` compares 13 terminal/file runs byte for byte: full pty at 256 colors, `COLUMNS` override,
`TERM=dumb`, `NO_COLOR`, truecolor, standard (`TERM=""`), stdout-only pty, stdin-only pty, `TTY_COMPATIBLE=0`,
`COLORTERM=24bit` with empty `NO_COLOR`, title markup, and stdout redirected to files at 40 and 80 columns; a pipe
with `FORCE_COLOR=1` is in `column env odd`. The links' random ids are masked only in the OSC 8 prefix `\x1b]8;id=\d+;` by `MASKS`; `id=` in table data is left alone.

## Defects kept for compatibility

- `settings get` prints JSON even without `--json`.
- `status` catches every exception in `is_alive()`: a bad host, empty host or refused connection just prints stopped
  (plain or `--json`), exit 0; only `status` does that.
- `shutdown` treats any connection error, including a refused connection, as success `Shutdown signal sent (server
  connection closed)` (JSON: `{"status": "ok", "message": "Shutdown signal sent"}`) and exit 0. On a real server
  that answers 200 it prints `Shutdown signal sent`.
- `stub quick` upper-cases the method per Unicode scalar (`ß` and `ﬀ` stay unchanged instead of expanding to `SS` and `FF`) and always adds `Content-Type` only when `--body` is given.
- `record snapshot` sends `{}` as the JSON body.
- `stub import` reads the response as JSON. WireMock 3.9.1 answers `/__admin/mappings/import` with an empty body:
  the stubs are imported and then both Python and Blood fail with `Expecting value: line 1 column 1 (char 0)`
  (checked on the real server, both sides).
- `stub create` accepts `@file` with strict UTF-8; `stub import` and the `@file` path normalize line endings as Python text mode does, and missing files give Python's `FileNotFoundError` message. Both open the file from the argument's raw bytes when its name isn't UTF-8.
- With a dict as stub id in `stub get`, Python 3.12 says `slice(None, 8, None)`; Blood says `unhashable type: 'slice'`.
- `request find` and `request count` take a JSON string only (no `@file`), as in Python.

## Shared kit and net

What this adapter checks before a request:

- `NaN`, `Infinity` and `-Infinity` in user JSON (`stub create`, `stub import`, `request find`, `request count`)
  are refused before any request with requests' message `Out of range float values are not JSON compliant: nan` (or
  `inf` / `-inf`), plain and `--json`.
- Integers beyond 64 bits are sent whole, not clamped: in JSON bodies, `stub quick STATUS`, `--limit`, `--offset`
  and `--port` (including the `status` output). The shared `kit.Value.as_i64` still clamps such a value to
  `9223372036854775807` or `-9223372036854775808` for callers that ask for `i64`; this adapter does not use it for
  those values.
- Arguments are checked as raw bytes before `kit` parses them; a non-UTF-8 argument is refused with
  `✗ Argument is not valid UTF-8` (or the JSON error envelope with `--json`) and exit 1, before any request. The shared
  `kit` itself would decode such an argument with U+FFFD.

The shared Click parser reads a `WIREMOCK_JSON` value like `maybe` as false; the adapter validates the variable itself
and emits Click's exit-2 boolean error, matching Python. The shared parser also reads env vars through
`std.sys.Env.var`, which returns none for non-UTF-8 bytes; this adapter reads the six environment variables with
`var_bytes` so a non-UTF-8 value is never treated as absent.

Other shared `net` and `kit` differences noted by the review, not changed here:

- The server's reason phrase is not used: Blood takes it from its own status table for 4xx and 5xx (418 becomes `I'm a Teapot`; on Jetty 400, 404 and 422 coincide, 500 becomes `Internal Server Error` where Jetty says `Server Error`).
- `http_proxy`, `HTTP_PROXY` and `ALL_PROXY` are ignored: the port always connects directly and sends no proxy
  credentials.
- `~/.netrc` is not read: the port sends Basic auth only from `--user`/`--password` or their environment variables.
- Error texts differ from Python for `--port 0` (port 0 is used as written, not 80), `--port 80800`, `--port -1` and `--host localhost:8080` (`invalid URL: bad port` where Python says `Failed to parse: …`), `--host 127.1` (not accepted as a shorthand), hosts with space, newline or IDN, and for truncated, malformed chunked or broken gzip responses. A failed redirect to https names the original host and port.
- A 60,000-level JSON argument or response crashes Blood with SIGSEGV in the shared `kit.loads`; Python gives its recursion error. A lone `\ud800` typed by the user reaches the server as U+FFFD. A UTF-16 or latin-1 response body without `Content-Type` is decoded differently. With forced color and at most 15 columns, Blood bolds empty header cells and Python does not (rich tables are unchanged).
- A Basic password outside latin-1 such as `pa€` is refused with a different error message.
- Lone surrogates in JSON output become U+FFFD with `--json`.
- `ß` and `ﬀ` are not expanded by upper-case (see Defects kept).

## Ctrl-C, files and write failures

- Ctrl-C while waiting at the `shutdown` prompt, during `status`, during `shutdown --yes` and while writing a table or a large JSON to a full pipe prints `\nAborted!\n` on stderr and exits 1, matching Click in Python, plain and `--json`. At the confirmation prompt it prints `Aborted!\n` without the leading newline, as Click's `confirmation_option` does, and exits 1 without waiting for a line.
- Requests run on a worker with a signal watcher. The prompt reads only bytes poll says are available, keeps later lines for the next prompt and checks SIGINT on every poll, after each read and before sending the request. Output goes in chunks only when `Poll` says the stream is writable, watching SIGINT. With SIGINT already ignored by the parent, neither cuts the request: both wait for the delayed answer and exit 0. Parity cases: `shutdown prompt`, `shutdown prompt interrupted` (pipe with a partial line, line completed after Ctrl-C, an open FIFO, and pty `y`, Ctrl-D, Ctrl-C), `ctrl-c mid request`, `ctrl-c status and shutdown`, `ctrl-c while printing`.
- Exception: while `stub create @FILE` or `stub import FILE` waits for a FIFO or another blocking file read to produce bytes, Ctrl-C kills Blood with signal 2 and no message; no request is sent. Python prints `\nAborted!\n` and exits 1.
- The harness writes no files of a person; it only reads `@file`/import files. No overwrite, symlink or read-only case
  applies.
- `tools/io_test.py wiremock` passes 14 checks: generic `stub list` plain/`--json` and bad usage, plus own cases
  for JSON error on stdout `/dev/full` (120) and closed pipe (1), and plain error on stderr `/dev/full` and closed
  pipe (120).
- Connection error text follows requests' format for refused connections (with the query string), closed-before-answer
  (`('Connection aborted.', RemoteDisconnected('Remote end closed connection without response'))`), invalid/empty
  host, missing connection adapter (empty, `ftp`) and https pool names. The 30 s timeout message is implemented but
  **not exercised** (the slow stand-in answers after 3 s; the Ctrl-C and ignored-SIGINT cases use it).

## Tried on the real thing

WireMock 3.9.1 standalone (`wiremock-standalone-3.9.1.jar`) with a portable Temurin JRE 21.0.13.1 in a temporary
folder with its own `HOME` and root dir, against the Blood binary built from the commit of the initial port (before the review fixes): `status`, `settings get`/`version`, `stub quick/create/list/get` (with markup and emoji in a name, table output), `stub save/import/delete`, `request list/find/count/unmatched/reset` after traffic served by a real stub, `scenario list/set` on a stub with `scenarioName`, `record status/start/stop/snapshot`, `reset`, and `shutdown --yes` (normal 200 response and the server stopped).
`stub import` on real WireMock returns an empty body and both sides then report the JSON decode error noted above.

Not tried on the real thing: admin Basic auth (only the stand-in checks the `Authorization` header and that
credentials are not printed), WireMock TLS, and the 30 s timeout. The earlier review's fixes (path-segment escaping, rich license headers, emoji skipping, Ctrl-C prompt/status/printing, link mask, non-finite JSON, big integers and non-UTF-8 arguments) were checked against the stand-in and in pty/pipe runs, not retried on WireMock 3.9.1. The same holds for this round's confirmation, whitespace `WIREMOCK_JSON` and non-UTF-8 file path fixes: checked against the stand-in and pty/pipe/FIFO runs on the final commit of the PR; the file-read Ctrl-C exception is noted above, not fixed. On macOS arm64, `blood/verify.sh wiremock` passed at commit `5409100b32cfba477fa98d77ee0b24ce2941b3ac` with two tests of the shared `kit/background_tests.blood` that fail on macOS skipped by hand in the working copy (not committed; tracked in [#95](https://github.com/ram4-dev/CLI-Anything/issues/95)): 40 cases, 280 commands, io and pty/pipe/FIFO checks; the `non-UTF-8 file paths` case was not run, with a notice.

## Commits of the checks

The port, stand-in, environment-byte / Ctrl-C / prompt checks, rich tables (plain and pty) and the real server run were done before the review fixes, at the state of the initial port. Review fixes and cases were added in separate commits: shutdown prompt, ids in paths, rich license, emoji and Ctrl-C, link mask and environment note, non-finite JSON, big integers and non-UTF-8 arguments; then this round's confirmation, whitespace `WIREMOCK_JSON`, non-UTF-8 file paths, notes and the file-read Ctrl-C exception note. The final `verify.sh wiremock` ran on macOS at commit `5409100b32cfba477fa98d77ee0b24ce2941b3ac`.
