# mermaid

## Different from Python on purpose

| Command | Python | Blood |
|---|---|---|
| no subcommand, `repl` | interactive mode | refuses with `kit.no_repl` (exit 2) |
| `project new -o` at an existing file or link | — | refuses with `FileExistsError: Output already exists: <path>` and leaves it as it was |
| `project new` or any failed command with `--project` | — | does not auto-save; no default `diagram.mermaid.json` is created or changed |
| `export share` with userinfo in `MERMAID_LIVE_URL` | — | the printed URL has no userinfo |
| `MERMAID_RENDERER_URL` or `MERMAID_LIVE_URL` is not valid UTF-8 | — | fails with `UnicodeDecodeError` before any request; the default public address is never used |
| `export share` / `export render` pako payload | — | compresses with `std.compress.deflate` (zlib format); the compressed bytes differ from Python's zlib level 9 but both decompress with zlib to the same JSON state |

Empty `--text` or `--file` are chosen by whether each option has a non-empty value, as Python does (parity case
`diagram`, commit 3dab797). The project-new and auto-save differences are parity cases `project new does not
create or overwrite a default project`, `project new -o failure leaves the default project alone` and `autosave
leaves another project alone` (commit 5f7ac94). With an existing `diagram.mermaid.json`, `project new` exits 0
and writes nothing with no `--project`, with `-o ""` or with `--dry-run --project`, leaving the file untouched,
as Python does (parity case `project new with an existing default project`). Environment values are read raw as
bytes and tested in `main_tests.blood` (commit 7885443). The pako difference is checked in parity by
decompressing both sides and comparing the JSON state (commit 694829d). A project file containing `null`
counts as no open project, as in Python, in every command and with or without `--json` (parity case `null
project is not open`).

URL redaction: after trimming leading and trailing whitespace the way Python's `str.strip()` does (U+00A0 and
other Unicode whitespace included), the port removes the userinfo (everything through the last `@` of the
authority) after the first `//`, whatever the scheme or even when the scheme is missing or malformed. The
authority ends at the first `/`, `?` or `#`: a `/`, `?`, `#` or a second `//` before the `@` means those
characters are not userinfo and the URL is printed unchanged, in `export share` and `export render` alike (for
example `http://alice:s3/cret@host`, `http:///alice:s3cret@host` or a second `//` in the path); a base without
`//`, such as `mailto:me@x` or `foo@bar/x`, is also printed unchanged (parity cases `non-url bases are not
redacted` and `credentials in every URL form`, commit 14ecf28). A renderer URL with userinfo is never dialed and
no output or saved file of the port carries the user and password; an HTTP renderer URL with userinfo reports
`<urlopen error [Errno -2] Name or service not known>` (case `credentials in URLs`, commit 7635cad). The
credentials URL-form parity check compares every character of stdout and stderr after removing userinfo from
Python's text and decoding the pako tokens; the renderer forms whose error text differs are listed address by
address with the exact text of both sides (commit 4bc9473). The URL-form case tries malformed schemes, missing or invalid schemes, uppercase, surrounding
spaces and U+00A0, non-numeric ports, several `@`, `@` in the path or query, and `%40`, with both environment
variables, `export share` and `export render`, with and without `--json`.

### Error names

- JSON flag: `json_mode`.
- In JSON: none (the harness has no `except`: a failure is an uncaught traceback).
- Unknown class in Blood: `Traceback (most recent call last):` and the class on stderr, also with `--json`.
- In Python: the same.

## HTTP, files and Ctrl-C

- Renderer requests dial only `MERMAID_RENDERER_URL`; `export share` builds `MERMAID_LIVE_URL` without dialing. The
  harness has no key, user or password option or header: the only request header besides net's defaults is
  `User-Agent: Mozilla/5.0`, so no `Request.own_headers` entry is needed. No test reaches mermaid.ink or mermaid.live;
  every render in parity points to `parity/fake_mermaid.py` on 127.0.0.1, and the bad-URL case also tries the empty
  address, unknown schemes, a missing host and bare paths, all refused before dialing (parity case `renderer url is
  not a url`).
- An environment variable is used when present, even empty; the default is used only when it is absent. A value
  that is not valid UTF-8 fails before dialing instead of falling back to the default public server.
- The scheme is accepted in any case and leading/trailing whitespace around the URL is trimmed as Python's
  `str.strip()` does (ASCII whitespace, U+00A0, U+3000, U+0085 and `\x1c`), and trailing whitespace in the port is
  dropped as `int()` drops it; the printed URL keeps the original base (parity case `renderer url with uppercase
  scheme or spaces`, commit c24327b, extended with those Unicode spaces in commit 02007d3). Leading whitespace and
  trailing U+00A0 or U+0085 draw in both; trailing U+3000 or `\x1c` draws in Blood while Python fails
  (`UnicodeEncodeError` in the Host header for U+3000, `http.client.InvalidURL: nonnumeric port` for `\x1c`).
- Python's urllib dials a renderer base starting with `URL:http://...` or a shorthand host such as
  `http://127.1:...`; Blood refuses both with exit 1 (`urllib.error.URLError: <urlopen error unknown url type:
  url>` and `urllib.error.URLError: invalid URL`). A malformed scheme (`1http://` or `h ttp://`) exits 1 in both:
  Python reports `urllib.error.URLError: <urlopen error unknown url type: ...>` and Blood `ValueError: unknown
  url type: '...'` (with userinfo removed). An `ftp://` renderer base exits 1 in both: Python tries the FTP
  connection (`urllib.error.URLError: <urlopen error [Errno 111] Connection refused>` against a closed local port)
  and Blood reports `urllib.error.URLError: <urlopen error unknown url type: ftp>`. A non-numeric port behind
  userinfo (`http://alice:s3cret@127.0.0.1:abc`) fails in Python with `http.client.InvalidURL: nonnumeric port:
  'abc'` and in Blood with `<urlopen error [Errno -2] Name or service not known>`. The parity case `credentials in
  every URL form` lists the exact text of both sides for these forms (commit 4bc9473). A space, tab, newline or `\x01` in the path fails in Python with
  `http.client.InvalidURL` before connecting; Blood percent-encodes the path (`%20`, `%09`, `%0A`, `%01`) and
  dials, so it leaves 0 when the server answers 2xx and 1 on an HTTP error.
- A non-2xx response that is not a followed redirect raises `urllib.error.HTTPError` and no output file is
  written. Like Python's urllib, 301, 302, 303, 307 and 308 with a `Location` header are followed (through net's
  single-hop mode): at most 10 distinct redirect locations and 4 repeats of one, failing with Python's HTTPError
  message for loops (`The HTTP server returned a redirect error that would lead to an infinite loop.`), and a
  disallowed scheme such as `file:` fails with Python's `<status> - Redirection to url ... is not allowed`. A
  redirect `Location` with userinfo is refused before dialing with the same Errno -2 error as an initial URL with
  userinfo; no output carries it. A `Location` with spaces is followed by Blood, which percent-encodes them (a
  trailing space is trimmed by Blood where Python requests `%20`, and a tab becomes `%09` in Blood vs `%20` in
  Python); with spaces in the authority (`http://127.0.0.1:PORT /path`) Python follows while Blood fails with
  `urllib.error.URLError: invalid redirect`. A redirect to `ftp:` is followed by Python (it tries the FTP
  connection) while Blood fails with `urllib.error.URLError: invalid redirect`; a redirect whose port is not
  numeric fails in Python with `http.client.InvalidURL: nonnumeric port: '...'` and in Blood with the same
  `invalid redirect` error. Redirects without `Location` and statuses 300, 304 and 399 are not followed and
  use Python's standard HTTPStatus phrases (`Multiple Choices`, `Not Modified`, empty for 399) (parity cases `3xx
  responses are HTTP errors`, commit c24327b, and `redirects`). net asks for and decodes gzip, where Python's
  urllib neither asks nor decodes: a response marked `Content-Encoding: gzip` is decoded and saved decompressed by
  Blood while Python saves the compressed bytes, and a response that claims gzip but is not is a `URLError` in
  Blood while Python saves its bytes (parity case `gzip content encoding`). A response header line of 200 KB makes
  Python fail with `http.client.LineTooLong: got more than 65536 bytes when reading header line` and write no
  output; Blood accepts it and completes the render (exit 0).
- net does not expose the server's reason phrase, so a custom 4xx/5xx reason is printed as the standard phrase
  (for example `Not Found` for a server that said `Nope Nada`). HTTP replies that are incomplete or malformed in
  the ways Python names `IncompleteRead`, `BadStatusLine` or `RemoteDisconnected` surface as
  `urllib.error.URLError`; the exit code is still 1.
- A port above 65535 fails with `urllib.error.URLError: invalid URL: bad port`. A non-ASCII path (`ü`) in the
  base URL is percent-encoded by net and requested. Port 0 fails in Python with `urllib.error.URLError: <urlopen
  error [Errno 111] Connection refused>` and in Blood with `urllib.error.URLError: invalid URL`; `http://:PORT`
  fails in Python with `urllib.error.URLError: <urlopen error [Errno -2] Name or service not known>` and in Blood
  with `urllib.error.URLError: invalid URL: no host`. TLS to a plain server fails in Python with `urllib.error.URLError:
  <urlopen error [SSL: WRONG_VERSION_NUMBER] wrong version number (_ssl.c:1010)>` and in Blood with
  `urllib.error.URLError: <urlopen error tls protocol: Error.Protocol { rule: Rule.BadRecord, at: Phase.ServerHello }>`.
- Ctrl-C during `export render` cancels the request: stderr gets Click's `Aborted!` line, exit code 1 and no output
  file. A SIGINT ignored when the program starts stays ignored and the render completes (parity case `ctrl-c aborts
  a render`, commit ceef9ad). When the parent starts Blood with SIGINT blocked (signal mask, not ignored), Blood's
  watcher still receives it and aborts the render with `Aborted!` and exit 1, while the Python CLI completes the
  render; that blocked case is not in parity. The watcher is opened in `fetch.blood` on the calling thread before
  the worker task, so the worker inherits the signal state; task cancellation wakes the HTTP client. No child
  program is launched, so there are no PATH or child-environment cases. Outside the HTTP request — while printing
  output or while waiting to open the output file, such as a FIFO with no reader — a SIGINT kills Blood by the
  signal itself (no stderr, subprocess return code -2), while Python prints a blank line and `Aborted!` and exits 1.
  This is left for the common Ctrl-C fix across ports.
- `export render` writes like Python's `open(output, "wb")`: through links, with the umask. New files are created
  with mode 0666 minus the umask, checked with umask 000, 002, 022 and 077 and through a broken symlink; an existing
  file keeps its mode (parity case `render output mode follows umask`, commit a3d9b03). An existing output is
  refused without `--overwrite`; with `--overwrite` it is replaced, including when it is the open project file by
  another path or a symlink (parity case `render`). Output is opened once with truncation, as Python does: a longer
  regular file loses its old tail, `/dev/null` and `/dev/stdout` toward a pipe receive the bytes, and a FIFO delivers
  the bytes when it has a reader and blocks at open when it has none, as Python does (parity cases `render
  overwrites non-regular targets` and `render to a fifo blocks like Python`). Writing to `/dev/full` with
  `--overwrite` fails with `OSError: [Errno 28] No space left on device` without the path (commit b2abf29). The
  FIFO reader helper uses a daemon reader thread and a `signal.alarm` cap, and a parity case checks it ends when
  the binary fails before opening the FIFO (parity case `fifo reader script ends when the binary fails`, commit
  7a311fb). `project save /dev/full` fails with the same `OSError: [Errno 28] No space left on device` without
  the path, like Python (parity case `project open and save`, commit d4b1eca).
- A read-only output makes `export render --overwrite` fail with `PermissionError` and stay untouched; without
  `--overwrite` it fails with `FileExistsError` first. A read-only open project: `diagram set` prints its result and
  then fails with `PermissionError` during auto-save, exit 1, keeping its stdout (parity case `read-only files and
  same-file output`, commit ceef9ad). A failed auto-save after a command now keeps the command's output before the
  error.
- `project new -o` refuses an existing file or symlink (parity case `project new does not overwrite`, commit
  7635cad); an existing directory still fails as a directory from saving. Saving to a looping link (`a -> b -> a`)
  fails with Python's `OSError: [Errno 40] Too many levels of symbolic links` and leaves the link as it was; saving
  through a looping folder (`a/x.json`) creates parent folders first as Python does, and reports
  `FileExistsError: [Errno 17] File exists` naming the folder. With a looping folder and more than one missing
  level (`a/b/c/x.json`), Python reports `OSError: [Errno 40] Too many levels of symbolic links` naming `<dir>/a/b`
  and Blood reports `FileExistsError: [Errno 17] File exists` naming `<dir>/a`; both exit 1 and create no folder
  (kit's `make_dirs` ignores EEXIST only at the last level; parity covers one level). Only ELOOP (40 on Linux, 62
  on macOS) is treated as a looping link (parity case `save refuses a symlink loop`, commit 04bd6bc).
- Auto-save runs only after a successful command other than `project new`, and only when `--project` opened a
  project (parity case `autosave leaves another project alone`, commit 5f7ac94).

The HTTP, Ctrl-C, URL redaction, permissions, looping-folder and full-device details added above were probed
against a local stand-in server on commits `819f3bc` and `b2abf29`, and the Unicode whitespace, full-text
credentials and full-save details on commits `02007d3`, `4bc9473` and `d4b1eca`.

## Defects kept for compatibility

- With `--overwrite` explicitly given, `export render` onto the open project file (directly, another path or a link)
  replaces the project with the rendered bytes, as Python does; without `--overwrite` both refuse.
- `project save <path>` and auto-save replace an existing target file, keeping its permissions and following links,
  as Python does.
- A write error on the output (for example a read-only file with `--overwrite`) happens after the renderer answered,
  as in Python.

## Limits of the shared kit seen here

- A lone surrogate (`"\ud83d"`) in a project is saved as U+FFFD.
- A non-UTF-8 argument becomes U+FFFD: `-o $'\xff.json'` creates `�.json`.
- `project save` and auto-save use kit's atomic replace, so saving over a hard link cuts the link: the other name
  keeps the old inode and the saved path has a new one, where Python's in-place write keeps the inode shared.
  `export render` opens the target in place and keeps the inode.
- kit's `make_dirs` ignores EEXIST only for the final folder: through a looping folder at two or more missing
  levels, Python reports `OSError: [Errno 40]` naming `<dir>/a/b` while Blood reports `FileExistsError: [Errno 17]`
  naming `<dir>/a`; both exit 1 and create no folder.
- A JSON project with 100000 levels of nesting crashes Blood with SIGSEGV (signal 11).

## Tried on the real thing

Not tried against mermaid.ink or mermaid.live: they are online services, tested here only against
`parity/fake_mermaid.py`. The stand-in decodes the `pako:` payload with base64 and zlib and answers deterministic
SVG and PNG bodies; parity compares every command with and without `--json`, decoding each side's pako payload
with zlib and requiring the same decompressed state (36 cases, 479 commands with the full parity suite green).
A local Mermaid renderer was not installed or run, so no real render was made.

On macOS arm64, `blood/verify.sh mermaid` passed at commit `5409100b32cfba477fa98d77ee0b24ce2941b3ac` with two tests of the shared `kit/background_tests.blood` that fail on macOS skipped by hand in the working copy (not committed; tracked in [#95](https://github.com/ram4-dev/CLI-Anything/issues/95)): 36
cases, 479 commands, and io checks. The interactive-mode check accepts Python's `OSError: [Errno 22]` crash at EOF
only when `sys.platform == "darwin"`; on Linux it expects `Goodbye!`/`Aborted!` as before.
