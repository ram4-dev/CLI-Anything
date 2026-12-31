# rms

Port of `cli-anything-rms` (Teltonika RMS REST API): all 76 commands and their options plain and with `--json`,
except the hidden `repl` (refused). The stand-in server is `parity/fake_rms.py`; the comparison is
`parity/cases/rms.py`. Python runs with `click==8.3.1`, `requests==2.32.5` and `prompt-toolkit==3.0.52` (the
harness's `install_requires`, pinned in `requirements.txt`).

## Different from Python on purpose

| Situation | Python | Blood |
|---|---|---|
| a resource id in a path (`devices get/delete/update`, `location history`, `logs get`, ...) | — | escaped as one path segment; `/`, `?`, `#`, `%`, spaces and non-ASCII are percent-encoded and `.`/`..` are double-encoded so they never change the endpoint |
| an empty resource id (`devices delete ""`, any get, update or delete, `location history`, ...) | — | refused before any request with `Resource id must not be empty`; it never reaches the collection URL |
| a token with CR, LF or another control character (in `--token`, config or `RMS_API_TOKEN`) | — | refused before any request with `Invalid header value`; the value is not repeated |
| `RMS_API_BASE` parse errors (`MissingSchema`, `InvalidSchema`, `InvalidURL`) | — | the URL is reported without its userinfo; connection and timeout errors also omit it |
| `RMS_API_BASE` with credentials in the URL | — | sends the API token as `Bearer`; the credentials in the URL are not used |
| a config file that cannot be read or parsed right before saving (`config set`) | — | refused with `Error: Config file ... refusing to overwrite it`, file untouched; a directory or invalid UTF-8 fails as Python's own traceback; chmod-000 file is refused the same clear way |
| a damaged or unreadable session file before saving (`devices get`, `session clear`) | — | refused with a clear error before the request or write, file untouched |
| `HOME` unset, empty or not UTF-8 when a home file is needed | — | refused with `HOME is not set and no home directory is available` / `HOME is not valid UTF-8`; never the current folder, `/` or the account folder; commands needing no home (for example with `RMS_API_TOKEN`) still work |
| arguments with bytes that are not UTF-8 in a path id | — | decoded lossily by `kit`, so the replacement character U+FFFD is sent; still one escaped segment |
| `RMS_API_TOKEN` with non-ASCII Latin-1 bytes | sends the token's Latin-1 bytes in `Authorization` | `net` sends header text as UTF-8, so the server sees other bytes for those characters; the token is never printed |
| a reply cut after sending, garbage instead of HTTP, or a reset | requests' `ConnectionError`/`ChunkedEncodingError` detail | the exit class prefix stays `requests.exceptions.*`; the detail is `net`'s (`connection closed before the response ended`, `malformed response: ...`, `connection lost: ...`) and never says it could not connect |
| a JSON value with a lone surrogate escape (in `--data` or a reply) | kept and escaped as `\ud800`; plain output then fails encoding | `kit.loads` turns it into U+FFFD |
| a config or session file with a hard link (`ln`) | `open("w")`/`r+` writes through the shared inode | replaced whole, breaking the hard link; the other name keeps the old content |
| a new or replaced config or session file | — | written whole with a temporary file created 0600 and renamed over the target, and left 0600; another user cannot read it mid-save |
| interactive mode | REPL | refused with `kit.no_repl` (exit 2) |
| `--describe` | does not exist | Blood's own description |

## Error names

- JSON flag: `use_json` (`--json` on the root group).
- In JSON: `handle_error` catches `RuntimeError` and `ValueError` and prints `{"error": <message>, "type": <class>}`
  on stdout with exit 1; subclasses keep their own names (`JSONDecodeError`, `UnicodeDecodeError`, `MissingSchema`,
  `InvalidSchema`, `InvalidURL`, ...). Plain output prints `Error: <message>` on stderr and exits 1.
- Usage errors (bad option, missing argument, unreadable Click `Path`, int with more than 4300 digits) are Click's
  own text on stderr with exit 2, even with `--json`.
- The `config set/get/delete` commands have no `handle_error` wrapper in Python: a non-object config file or an
  invalid UTF-8 config file crashes with `AttributeError`/`TypeError`/`KeyError`/`UnicodeDecodeError` traceback on
  stderr (even with `--json`), which the port reproduces. The new refusals of damaged files print the ordinary
  `RuntimeError` envelope (`Error: ...` / `{"error": ..., "type": "RuntimeError"}`).
- Unknown exception classes in Blood print Python's traceback header and `Class: message` on stderr, matching
  Python's uncaught exceptions (`requests.exceptions.ConnectionError`, `requests.exceptions.InvalidJSONError`,
  `PermissionError`, `IsADirectoryError`, ...).

## Defects kept for compatibility

- `devices update` with no name and no tag sends `PUT` with `{}`; `companies/users/tags/hotspots/smtp update`
  refuse with `No fields to update` (usage error, exit 2).
- Empty optional strings and zero/negative numbers follow Python truthiness: empty `--name/--host/--role/...` are
  omitted, `--port 0` is omitted, negative ports are sent, `--tag ""` sends `tag=`; `remote-access create` always
  sends its required `device_id` even empty.
- `config` reads silently treat broken JSON or an unreadable config as `{}`; `session status`/`session history`
  treat broken JSON or an unreadable session as defaults; a non-object file fails as Python does.
- `default_limit` is stored but no command uses it; `session history` never receives entries (`save_history` is
  unused). `session history --limit 0` returns everything (`history[-0:]`), a negative limit drops from the front,
  and the message counts the sliced value.
- `config get`/`config set` show an `api_token` of 10 characters or fewer unmasked and longer ones as the first 10
  plus `...`; `auth status` masks tokens of 12 characters or fewer as `***` and longer ones as first 8 + `...` +
  last 4, as Python does.
- `--password-stdin` and `smtp --password-stdin` read one line only, strip trailing `\n` but keep a `\r` before it.
- Response handling: `429` raises the rate-limit `RuntimeError` before `raise_for_status`; 4xx/5xx errors read
  `errors` and fail with `AttributeError`/`TypeError` when that structure is not a dict/list of strings; a non-JSON
  success body becomes `{"success": true, "data": <text>}`; 3xx and 6xx are not errors; statuses are read as
  `net` does (charset detection matches requests on the cases tested).
- `json.loads` of `--data` accepts `NaN`/`Infinity`/`-Infinity`; serializing the request then fails before sending
  with `requests.exceptions.InvalidJSONError` (uncaught traceback), and an integer over 4300 digits fails with
  `ValueError` before any request. Click rejects int options over 4300 digits with its usage error.
- Multipart upload sends the file basename with the file bytes; the random boundary is not compared (the stand-in
  parses the parts: field, filename, content type, size and digest).
- `RMS_API_BASE` keeps an empty or invalid value instead of using the default; trailing `/` are stripped. `ftp://`
  gives `InvalidSchema`, a missing scheme `MissingSchema`, with Click/requests' wording except the userinfo.
- A config or session file behind a symlink (including a dangling one) is written through, the link stays; a
  read-only file fails with Python's `PermissionError`.

## Pending

- Shared pieces not landed yet: Ctrl-C handling and output (#133) and launching programs (#119). The port uses
  `kit.start` and `net.send` as they are today: no signal watcher of its own. Ctrl-C is not tested and its behavior
  matches Click only as far as `kit.start` gives it.
- `kit.loads` replaces lone surrogate escapes with U+FFFD, and `kit` decodes non-UTF-8 arguments lossily (see the
  table above); both need the shared kit.

## Tried on the real thing

Not tried against Teltonika RMS: no account or token was used and no test reached
`api.rms.teltonika-networks.com`; even with `RMS_API_BASE` empty or set to non-UTF-8 bytes no request goes to the
default server. Everything below was checked against `parity/fake_rms.py` (plus a second instance for the
cross-server redirect) in `parity/cases/rms.py`:

- every command and option plain and with `--json`, `--help` of every group and command, root and command usage
  errors, minimum/maximum and over-64-bit integers, 4300-digit failures, list options on every list command,
  session history limits, JSON `--data` bodies (null, scalars, lists, NaN/Infinity, huge integers, invalid JSON,
  duplicate keys, unicode).
- the request each command sends (method, path, raw query, JSON or multipart body, Authorization scheme and a
  digest of the token, never the token), all success and error shapes: each status and `errors` structure,
  non-object/empty/HTML/latin-1/BOM/UTF-8/huge-integer bodies, 429 with and without `Retry-After`, redirects on
  the same server and to another server (the Authorization header is dropped there), a redirect loop, connection
  refused, cut replies before and after headers, garbage and reset answers, invalid/empty/ftp bases and bases with
  userinfo (the API token is sent as Bearer, never the URL credentials).
- paths: ids with `/`, `?`, `#`, `%`, spaces, emoji, `.` and `..` on four path commands; `files upload` of text,
  binary, `/dev/null`, a symlink, a literal `~`, `sub/../sub/a.txt`, an unreadable file and a directory.
- auth and credentials: missing token, `--token`/env/config precedence, short/long masks, non-latin-1 and
  non-UTF-8 tokens, control characters in tokens, redirects, a config token used for requests; no test output or
  error repeats the token, the SMTP/device password or URL userinfo (the stand-in echoes only digests).
- files: config and session files created, overwritten, read-only, symlinked, dangling-symlinked, broken JSON,
  write-only, directories, wrong JSON types, invalid UTF-8, hard link, symlink write-through; `HOME` empty, unset
  (with a faked passwd home so Python never touches a real home), non-UTF-8; config and session files created 0600
  from creation (checked with `strace` under umask 0002: the temporary is created 0600 and the final file is 0600).
- `password stdin` lines with CRLF, no final newline, empty, EOF and invalid UTF-8 (`smtp` and `passwords`).
- interactive mode and `--describe` only as refusals/own description (the REPL is not ported).

Not tested: a live server, TLS (Blood's TLS is unaudited and speaks only TLS 1.3), the 30 s / 60 s timeout
against a stalled server, proxies or `.netrc` (ignored by `net`), Ctrl-C (#133). Code and tests were checked at
commit `8f86cedfcf6d0f767ac94cad7967cb382b3ca7bf`; this note is the only change after it.
