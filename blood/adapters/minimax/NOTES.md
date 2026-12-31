# minimax

## Different from Python on purpose

| Command | Python | Blood |
|---|---|---|
| API key with non-ASCII characters or CR/LF | — | refuses before any request with a clear error that never includes the key |
| `MINIMAX_BASE_URL` containing `user:pass@` | — | sends the API key as Bearer to that server and ignores the URL's userinfo |
| `chat`/`stream` prompt or `config set` value with non-UTF-8 bytes | — | kit decodes argv lossily, so the stored/sent text contains U+FFFD; only `tts --output` checks the raw argv bytes |
| `tts --output` with a non-UTF-8 filename | — | refuses before any request with a clear error instead of writing under another name |
| `HOME` unset, empty or not UTF-8 | uses the account folder when `HOME` is unset, and `/` when it is empty or not UTF-8 | refuses before any request or path with a clear error (std offers no account folder lookup without FFI); never uses `/` |
| an existing `config.json` or `session.json` that can't be read or parsed | — | refuses with a clear error naming the file, before any request or save, and leaves it untouched |
| `tts --output` pointing to an existing regular file or symlink (also a dangling link) | — | refuses with `Output file already exists: <path>` (exit 1, also `--json`) and leaves the file, link and target untouched |
| `tts --output` pointing to an existing read-only file | uncaught `PermissionError` traceback | the same refusal as an existing file, with no traceback |
| connection errors of `stream` and `tts` | the `requests` exception text (`HTTPConnectionPool(...)`) | `net`'s detail (`Connection refused`, `timed out`, ...) after the same `MiniMax streaming error: ` / `MiniMax TTS error: ` prefix; `chat` still reports the exact same empty detail |
| `--pitch` given a number that isn't an integer (e.g. `1.5`) | Click 8.3 says `'1.5' is not a valid integer range.` | kit's Click says `'1.5' is not a valid integer.` (shared `kit`; reported to the Captain) |
| invalid UTF-8 bytes in a streamed chat line | the line fails with `UnicodeDecodeError` | `net.stream_lines` decodes with U+FFFD, streams the replacement character and finishes (parity case `invalid utf-8 from server`) |
| `MINIMAX_REGION=cn_zh` without a base URL override | calls `https://api.minimaxi.com` | refuses before connecting with a clear message: `api.minimaxi.com` only speaks TLS 1.2 and this build speaks TLS 1.3 only; use `global_en` (`https://api.minimax.io`) or `MINIMAX_BASE_URL` |
| `config set api_key` / `config get` | — | shows the key only as `***`, never any part of it; the config file still stores it with mode `0600` |
| no subcommand, or the hidden `repl` command | opens the interactive REPL | `kit.no_repl`: one line on stderr, exit 2 (`repl` is an unknown command) |
| `--describe` | does not exist (exit 2) | prints Blood's own description as JSON, exit 0 |

`api.minimax.io` is the default global endpoint and speaks TLS 1.3; `api.minimaxi.com` only speaks TLS 1.2,
which Blood's unaudited TLS does not have. No real MiniMax endpoint was contacted (see below).

### Error names

- JSON flag: `use_json`.
- In JSON: `RuntimeError` and `ValueError` (and their subclasses, such as `UnicodeDecodeError`) keep their own class
  name (`{"error": "...", "type": "RuntimeError"}`, one line on stdout). `IndexError` and any other class are not
  caught: Python's uncaught traceback goes to stderr, also with `--json`.
- In plain output: `Error: ...` on stderr for classes `handle_error` catches (`RuntimeError`, `ValueError`), exit 1;
  anything else is an uncaught traceback on stderr.
- The `config` commands have no `@handle_error` in Python: every failure there is an uncaught traceback on stderr,
  even with `--json`; Blood reproduces that, while `session`, `chat`, `stream`, `tts`, `test`, `models` and `voices`
  use the envelope above.
- `config delete` of a missing key prints `{key} not found in config` (JSON `{"error": ...}`) and exits 0, as Python does.

## Environment bytes, the key and Ctrl-C

- Environment variables are read as bytes (`Env.var_bytes`). A non-UTF-8 `MINIMAX_BASE_URL` is
  never taken as absent: its bytes are turned into URL text the way `requests` sends them (invalid bytes as their
  lone surrogate's UTF-8, percent-encoded uppercase) and the request goes there. Parity case `base url not utf-8`
  checks chat plain/JSON and TTS against the local stand-in and compares the body/path; with a missing key no
  request is made at all. `MINIMAX_API_KEY` with invalid UTF-8 is refused before any request.
- The API key travels only to the requested server: `net.Request` uses `auth: Bearer` and
  `own_headers: ["Authorization"]`, so it is dropped on a redirect to another port/host. Parity case `redirects
  drop the key` has the stand-in report only yes/no and checks yes on the same server, no after a redirect to
  another local port. No output, error, connection error or parity case prints the key (the stand-in never echoes
  it; a fake `sk-secreto` appears in no stdout/stderr in `server absent streaming` and in `config api key`).
- Ctrl-C during `chat`, `stream` or `tts` aborts the HTTP request: stderr `\nAborted!\n`, exit 1, also with
  `--json`, and streamed chunks already printed stay on stdout. The HTTP call runs in a task scope; a watcher for
  SIGINT installed on the main thread (so all threads have it blocked) cancels it. If SIGINT was already ignored
  when the process started, no watcher is installed and the request runs to completion, as Click/Python does.
  Parity case `ctrl-c mid request` covers chat, stream, tts and an inherited-ignored SIGINT against the stand-in.
- The `tts` output file is created only after a successful response, with `CreateNew` (no silent replacement);
  devices such as `/dev/null` are still accepted. Read-only folders and missing parents fail with Python's
  `PermissionError` / `FileNotFoundError` traceback text.

## Defects kept for compatibility

- Session `modified` is always `false` in a fresh process (`_save` clears it again) and `history` is never
  appended by any command (`save_history` is unused); `session history` only shows entries already in the file.
- `session history` slices `history[-limit:]` with Python's negative/zero rules (e.g. `--limit 0` shows all,
  `--limit -1` drops the first entry) and, without `--json`, prints `str(data)` (Python repr) after the message.
- `session history` accepts a JSON list or string; any other JSON value fails with
  `TypeError: '<type>' object is not subscriptable` (a dict `history` fails before slicing).
- `chat`/`stream` with a `messages` value that isn't a list or string fail before any request: a dict gives
  `TypeError: 'dict' object is not iterable`; other values give `AttributeError` on `copy`.
- An invalid UTF-8 session or config file propagates `UnicodeDecodeError`. A JSON value that isn't an object raises
  `AttributeError` on `.get`. A missing session file is still an empty session.
- Non-finite `--temperature`, `--speed` or `--vol` values are refused before any request with Python's messages
  (`chat` keeps the empty detail; `stream` and `tts` say `Out of range float values are not JSON compliant: <value>`).
- `test` ignores the root `--api-key` and `--model`; it uses the key from env/config and its own `--model`.
- `chat`/`stream` save the user and assistant messages as two writes; a failure in the request saves nothing.
- `tts` treats invalid hex chunks and invalid JSON events as skipped, does not stop at `data: [DONE]` (it keeps
  parsing later events), checks `base_resp.status_code != 0` with Python equality (so `0.0` is fine, `"0"` is an
  error), and turns a non-string `audio` into Python's `TypeError`. It splits the decoded response only on LF and
  drops the final piece without a trailing LF; whitespace inside a hex pair is invalid (whitespace between complete
  bytes is ignored), and a body cut mid-response ends in the same uncaught `ChunkedEncodingError` as Python. The
  response body is read whole before parsing, so valid UTF-8 split across server chunks decodes as one character.
- Streaming uses `click.echo` semantics: plain output drops ANSI terminal codes that come with the chunks, while
  `--json` content (and the saved session) keeps them.
- `config get ""` shows all configuration because the empty key is falsy; `api_key` is only shown as `***`.
- Model and voice catalogues are the static lists from the Python backend.

## Tried on the real thing

Not tried against the real MiniMax API: that needs a real account and key, which this work may not use. Everything
above was checked against local stand-ins (`parity/fake_minimax.py`) and the parity/io suites. The TLS 1.2
limitation of `api.minimaxi.com` comes from the issue/brief, not from a connection to it; `cn_zh` refusal was not
exercised in parity (the Python side would reach the real host), only its default global endpoint is covered as
the fallback name. A `MINIMAX_BASE_URL` server that only speaks TLS 1.2 is not exercised in parity (stand-ins use
HTTP); on that failure `chat` prints only `MiniMax API error: ` with empty detail, while `stream` and `tts` include
`net`'s connection detail, and the clear refusal message exists only for `MINIMAX_REGION=cn_zh` without an override.

Parity (`blood/parity/run.sh minimax`, 47 cases, 381 commands) and `io_test.py minimax` (22 checks) passed in
`blood/verify.sh minimax` wrapped in `heavy-turn --mem 2G` on commit `e203a3b762b04c75c1bf358eb966c15758907e18`;
the commit after it only updates this paragraph.

On macOS arm64, `blood/verify.sh minimax` passed at commit `5409100b32cfba477fa98d77ee0b24ce2941b3ac` with two tests of the shared `kit/background_tests.blood` that fail on macOS skipped by hand in the working copy (not committed; tracked in [#95](https://github.com/ram4-dev/CLI-Anything/issues/95)): 47
cases, 381 commands, and io checks. The interactive-mode check accepts Python's `OSError: [Errno 22]` crash at EOF
only when `sys.platform == "darwin"`.
