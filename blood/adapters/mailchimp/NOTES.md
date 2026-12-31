# mailchimp

## Different from Python on purpose

| Command | Python | Blood |
|---|---|---|
| path arguments (every command with a path parameter) | — | each value is percent-encoded as a single segment: `/`, `?`, `#`, spaces, `%` and non-ASCII bytes become `%XX` (`%` as `%25`); a value that is exactly `.` or `..` goes as `%252E` or `%252E%252E`, so the segment stays one segment in the URL |
| an argument that is not valid UTF-8 | — | refused before any request with `Error: argument is not valid UTF-8` and exit 1 |
| empty path argument in a command that deletes or modifies | — | refused before any request with `Error: path argument '<name>' must not be empty.` and exit 1; read-only commands are unchanged |
| API key data-centre suffix | — | the suffix of the key must be letters and digits; any other is refused before any request with a clear error that never shows the key |
| API key with characters outside Latin-1 | — | refused before any request with `UnicodeEncodeError`; the message never repeats any part of the key |
| `MAILCHIMP_BASE_URL` | does not exist: always `https://{dc}.api.mailchimp.com/3.0` | optional API base replacing that prefix; unset uses the default; empty, blank or non-UTF-8 is refused with `requests.exceptions.InvalidURL` before any request and never falls back to the default server |
| malformed status line from the server | `requests.exceptions.ConnectionError` with `BadStatusLine(...)` | `requests.exceptions.ConnectionError` with net's `malformed response: ...` detail |
| response cut after the headers arrive | `requests.exceptions.ChunkedEncodingError` with the byte counts | `requests.exceptions.ConnectionError` `('Connection aborted.', RemoteDisconnected('Remote end closed connection without response'))`; the message does not say the connection couldn't be made |
| connection timeout | `requests.exceptions.ConnectTimeout` with `connect timeout=30` | net does not tell connect timeouts from read timeouts: reported as `requests.exceptions.ReadTimeout` with `read timeout=30` (not exercised: needs 30 s) |
| a lone surrogate (for example `\ud800`) in `--data` or in a response | kept (`\ud800` in `--json`; printing it as plain text fails with `UnicodeEncodeError`) | `kit` turns it into U+FFFD (`\ufffd` in `--json`) |
| a connection reset by the server | `requests.exceptions.ConnectionError` with `('Connection aborted.', ConnectionResetError(104, 'Connection reset by peer'))` | `requests.exceptions.ConnectionError` with `connection lost: Connection reset by peer` |
| a connection error after a redirect | names the final address, path included | names the address before the first redirect |
| HTTP proxies and `~/.netrc` | requests reads `http_proxy`/`https_proxy`/`no_proxy` and `~/.netrc` | ignored: net connects directly and uses only `MAILCHIMP_API_KEY` |
| error status with a custom reason phrase | uses the server's phrase | uses the standard `HTTPStatus` phrase (net) |
| response body in a multibyte Asian codec, or without a charset that requests guesses | requests decodes it with `charset_normalizer`/`chardet` | net's ASCII, UTF-8, BOM UTF-16, ISO-8859-1 fallback (JSON APIs here are UTF-8) |
| `DELETE` without a body | sends `Content-Length: 0` | sends no `Content-Length` |
| `--describe` | does not exist (usage error) | Blood's own description on stdout |
| interactive mode | prompt_toolkit REPL | refused with `kit.no_repl`, exit 2 |

## Error names

- JSON flag: `use_json` (`--json`).
- In JSON: command errors print `{"ok": false, "message": "<title>: <detail>", "data": <response object>}` on stderr and exit 1; `delete` prints `{"ok": true, "message": "Deleted."}` on stdout; other answers are the API JSON with indent 2. Missing-key and missing-suffix errors are plain `Error: ...` on stderr even with `--json`. Usage errors are Click's plain stderr.
- Unknown class in Blood: Python's traceback header and class on stderr (`Traceback (most recent call last):` + `Class: message`), even with `--json`, matching Python's uncaught exceptions (`requests.exceptions.ConnectionError`, `requests.exceptions.ReadTimeout`, `requests.exceptions.InvalidURL`, `requests.exceptions.TooManyRedirects`, `requests.exceptions.JSONDecodeError`, `UnicodeEncodeError`, `AttributeError`). `kit.Naming` has `traceback: true`.

## Defects kept for compatibility

- Plain output uses `print`: ANSI colour codes for the `✓`/`✗` marks and dict keys are kept even when stdout or stderr is not a terminal; `--json` has no colour. `_out_err` errors go to stderr with exit 1.
- An empty `--data` or `--extra-params` is treated as absent; `--extra-params` entries replace query options with the same name, keeping the original key position; `--extra-params` must be a JSON object while `--data` may be any JSON value (`null` sends no body, `0`/`false`/`""`/`[]` are sent as JSON).
- Error bodies: a non-JSON body becomes the status reason phrase plus its first 200 characters; a JSON body that is not an object crashes with `AttributeError` (`'list' object has no attribute 'get'`); a missing `title` falls back to the reason phrase, a missing `detail` to empty, and `null` values print as `None` / `null`.
- A `204` on POST returns `{}` (plain prints nothing); a `204` on GET/PATCH/PUT, or any successful non-JSON body, crashes with `requests.exceptions.JSONDecodeError`; DELETE ignores the answer body and prints `Deleted.` (plain or JSON).
- The data-centre suffix is everything after the last `-`; a key without `-` is the missing-suffix error. A key with Latin-1 characters (for example `clé-us1`) is sent byte-for-byte with Basic auth (`anystring` as user).
- `--json` must appear before the subcommand; `--version` prints `cli-anything-mailchimp, version 0.1.0` and wins over the rest of the command line; `ping` with no subcommand runs `ping list`; every other group with no subcommand prints its help and exits 2.
- Successful redirects are followed as requests does (30 hops, POST to GET on 301/302/303, `Authorization` dropped on a host/scheme/port change); 30 redirects give `requests.exceptions.TooManyRedirects: Exceeded 30 redirects.`
- Timeouts are 30 s for the request, as `_DEFAULT_TIMEOUT`; no retries.
- The shared `kit` boolean error lists the recognized values quoted (`'', '0', ...`); Python Click 8.3 lists them unquoted.

## Tried on the real thing

Not tried against Mailchimp's service: there are no accounts or keys here, and the tests never contact it. Everything was checked against `blood/parity/fake_mailchimp.py`, a plain HTTP stand-in: all 303 command and alias paths with every option, plain and `--json` output, mutations, all error bodies, redirects, slow answers, cut connections and malformed replies, missing/invalid keys, Latin-1 keys, bad base URLs, connection failures and query/path encoding. TLS was not exercised because the stand-in speaks HTTP.

## Pending

- Ctrl-C (SIGINT) while a request is in flight or output is blocked is not watched and not tested; this waits for the shared `kit` signal work in #117. Until then the port has no signal watcher of its own.
- The shared pieces for launching programs (#119) and saving a person's files (#118) are not needed here: mailchimp starts no programs and writes no files.
- A real 30-second timeout was not exercised (the suite avoids waits that long); connect and read timeouts are not told apart because `net` reports both as `Error.Timeout`.
