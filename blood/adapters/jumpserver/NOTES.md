# jumpserver

All 66 commands and their options are ported, with table, JSON and YAML output, dry runs and the
confirmation prompts. The Python harness keeps its session in `$HOME/.jumpserver-cli/session.json`
(`state.py` is imported but never used, so no `state.json` is written by either side). The stand-in
server is `parity/fake_jumpserver.py`; the comparison is `parity/cases/jumpserver.py` (698 commands
plus pipe and pty confirmation cases).

## Different from Python on purpose

| Command or file | Python | Blood |
|---|---|---|
| an existing session file that is unreadable, not UTF-8, not a JSON object, has an unknown field or wrong field type, or is a directory | — | refuses with a clear error naming the file, leaves it untouched, and does so before any request (login included) |
| `HOME` unset, empty, relative or not UTF-8 | — | refuses with `RuntimeError` before reading or writing anything; never falls back to the current folder or `/` |
| `JUMPSERVER_URL`, `JUMPSERVER_USERNAME` or `JUMPSERVER_PASSWORD` set to bytes that are not UTF-8 and not overridden on the command line | — | refuses with `Error: NAME is not valid UTF-8` (or the JSON error envelope) exit 1, before any request or session write; a CLI option still overrides that variable |
| a value placed in an API path (`asset_id`, `user_id`, `org_id`, `parent`, `execution_id`, ...) | — | escaped as one path segment: `/`, `?`, `#`, `%` and spaces are percent-encoded and `.`/`..` are double-encoded so they never change the endpoint |
| connection and URL errors | — | userinfo is removed from URLs shown in errors and the username, password and token never appear in them; `Authorization` and `X-JMS-ORG` are dropped on a redirect to another scheme, host or port |
| a 307/308 redirect of a request with a body to another origin | — | refused with an error naming the target without credentials; a same-origin redirect is still followed |
| `auth login -u 'v-url ñ'` | `Failed to parse: Host 'v-url ñ' contains invalid character ' '` | `Invalid URL 'v-url ñ/api/v1/authentication/auth/': No scheme supplied. Perhaps you meant https://v-url ñ/api/v1/authentication/auth/?` |
| an empty id in commands that delete or change a resource (asset, user, perm, account, asset node, session kill) | — | rejected before any request with `<name> cannot be empty` (also before dry-run, confirmation or authentication) |
| saving `session.json` | — | written whole with mode 0600 inside a 0700 folder, following a final link; a read-only file is refused untouched, an existing wider mode becomes 0600 and hard links keep the old content |
| GET on 429, 500, 502, 503 or 504 | retries twice with urllib3's backoff, then raises `RetryError` | retries twice with the same waits (0 s then 1 s), honors `Retry-After` seconds or an IMF-fixdate, then reports the same `RetryError` wording and class |
| `--describe` | no such option: exit 2, `No such option: --describe` | prints its own description as JSON, exit 0 (checked in `ACCEPTED`) |

## Error names

- JSON flag: `--json` or `--json-output` at the root, or `-o json` on a command; errors use
  `wants_json_output`, which also recognises `-o json` and `--output=json` anywhere in the arguments.
- In JSON: `CLIError` (API errors and not-authenticated) prints `{"status": "error", "message": ...}`
  with `"detail"` when present, on stderr, exit 1. `auth login` failures are a Click exception with
  `Login failed: ...` in the same envelope, exit 1. Usage errors with JSON recognized print
  `{"status": "error", "message": error.format_message()}` on stderr with Click's exit code (2).
- Plain: `Error: <message>` and an indented detail line for `CLIError` (red when stderr is a terminal);
  `Error: <message>` for Click exceptions; Click's usage text for usage errors; `Aborted!` for a
  refused prompt, exit 1.
- Confirmation prompts: `Question? [y/N]: ` on stdout; `y`/`yes` accepts, `n`/`no`/empty aborts,
  anything else prints `Error: invalid input` and asks again; EOF also aborts. Prompt and invalid input
  are written to stdout, `Aborted!` or the JSON error to stderr.
- Unknown class in Blood: uncaught failures (requests exceptions, `JSONDecodeError`, `PermissionError`,
  `OSError`, `AttributeError`, ...) are returned to `kit.start` with `traceback: true`, which prints
  `Traceback (most recent call last):` and the class's line on stderr, exit 1, also with `--json`, as
  Python's uncaught exceptions do; parity keeps only the last line. Known harness errors use their own
  envelopes above.
- In Python: `CLIError` and `click.ClickException` are caught by `cli_main`; `auth status`, `system
  health` and `system info` catch every exception and print an error payload with exit 0; everything
  else is uncaught.

## Defects kept for compatibility

- `auth status` exits 0 even when the session is expired or the API check fails, printing
  `Session exists but API check failed: ...` before the expired payload; `system health` and `system
  info` also exit 0 on errors and print an error/fallback payload.
- `require_auth`'s message says `Use: jumpserver login --url <URL> --username <USER>` although the
  command is `auth login`.
- `asset update` and `asset node create` authenticate before their `--dry-run` check, while the other
  dry-run paths run before authentication.
- Dry-run plain lines (`[DRY RUN] Would delete ...`) are printed even with `--json`/`--json-output`.
- `user reset-password` with `-o yaml` prints the green human message instead of the YAML payload.
- `auth login` prints its result inside the `try`, so a failure while printing is reported as `Login
  failed: ...` after clearing the session.
- `handle_api_error` uses a dict's `detail` (or `error`) key as both the message and the detail line
  (truncated to 200 characters), `None` becomes `"None"`, and non-dict bodies use their Python `str()`.
- `asset node list` prints the extra tree lines after its table/YAML output for any non-JSON format
  when the reply is a list; `session replay` prints `Replay URL: <base_url><url>` after the payload
  for any non-JSON format and prefers `url` over `replay_url`.
- `account secret view/history`, `session command list` with `--risk 0`, and `audit login --status`
  send the exact parameters shown (risk is the string `"0"`; login status maps success/failed to 1/0).
- `user group members` and `user group create/list` share the `users/groups/` endpoints as written,
  including `members` fetching the group object itself.
- The HTTP `timeout` field in `session.json` is stored but never passed to `requests`, so no request
  timeout is applied on either side; `--insecure` only changes the stored `verify_ssl` field in this port,
  so a certificate failure says the option does not disable verification yet (#137) and that no connection
  was made.

## Pending

- Ctrl-C / SIGINT is not handled by this adapter: there is no signal watcher, no chunked stdout write
  and no pending-prompt abort. It waits for the shared kit piece for Ctrl-C and output (#133); Ctrl-C
  is not tested.
- The harness launches no programs, so the shared launch helper (#119) is not used and there are no
  PATH, child-environment or cut-output cases.
- Session files use this adapter's own atomic writer (mode 0600, folder 0700); the shared save helper
  (#118) is not used here.

## Shared limits and things not tested

- The real JumpServer service was not tried: it needs an account and a server, and the rules here allow
  only a stand-in. `parity/fake_jumpserver.py` stands in for the REST API: it checks method, path,
  query and JSON body by echoing them, and serves pagination, tree nodes, replays, profiles, errors
  (400/401/404/500 and non-JSON bodies), damaged 200 bodies, login/profile token failures, and all
  error markers used through a base URL. Connection failures were tried on a closed local port and
  invalid URLs (`notaurl`, `ftp://`, `http://`, credentials in the URL); DNS failures and IPv6 were not
  compared because the shared `net` does not dial IPv6 and words its own cause differently.
- HTTPS/TLS and `--insecure`: tried only against a local HTTPS stand-in with a self-signed certificate.
  Blood's TLS speaks TLS 1.3 only and always verifies; certificate errors hide Blood's internal detail, and
  with `--insecure` the error adds that the option does not disable verification yet (#137) and that no
  connection was made. No real HTTPS server was tried.
- `HTTP(S)_PROXY` is ignored by `net`; `User-Agent` is `blood` where requests sends its own; a server
  phrase other than Python's `HTTPStatus` table reads differently through `net`.
- Connection errors are not retried; retry waits follow urllib3's backoff and `Retry-After` seconds or an
  IMF-fixdate (other date forms fall back to the backoff). The final error wording and class are compared
  for refused ports, invalid URLs and retried 5xx GETs. A server whose phrase is non-standard, a timeout (neither side applies one), and a
  response cut off after the request was sent were not compared against requests' wording; a cut is
  reported as `connection closed before the response ended`/`malformed response` without claiming the
  request could not be sent.
- A CLI integer with more than 4300 digits fails before any request with Click's wording (plain usage
  text or JSON envelope); integers beyond 64 bits inside 4300 digits are sent exactly in the query or
  JSON body. JSON reply integers of more than 4300 digits and deeply nested replies were not tested.
- Non-UTF-8 command-line arguments, file-system write failures other than a read-only session file
  (folder in place of a file, disk full, broken pipes while prompting), and the case of `~` in a
  server-provided replay URL were not tested.
- With `ulimit -f 0`, saving the session dies on SIGXFSZ and leaves a zero-byte `.session.json.blood-tmp-*` beside the intact session (#118).
- `HOME` unset with Python would consult the account's home folder; it was not run in parity because the
  tests must not use the person's HOME. Blood refuses it before any path is used.

## Tried on the stand-in

Compared with the Python harness at commit `e0f7bb6a05db9a581b957c9ed03439dd4dc2217a` (the code commit
of this port; a later commit only updates these notes and lets the stand-in encode a lone surrogate
from the accepted non-UTF-8 variable case): all 66 commands with and without `--json`,
`-o yaml`, `-o json`, `--json-output`, `--columns`, dry runs with and without a session, every
confirmation on a pipe and on a pty (yes, no, invalid then yes, empty, EOF), API error shapes, damaged
200 bodies, every list/get/create/update/delete body with accents and emoji, big integers and the
4300-digit limit, login/logout/status/organization flows, seeded sessions, read-only session files,
damaged session files, unsafe `HOME` values and non-UTF-8 `JUMPSERVER_*` variables.

The review fixes were verified at commit `590b7b9121db732cacb8b38dc435153be0df190a` (this notes-only
update is the only change after it) with `blood/verify.sh jumpserver` under `heavy-turn --mem 2G`: the
private session file and folder modes, links and read-only refusal, same-origin and cross-origin 307/308
body redirects, retry waits with `Retry-After`, empty ids before any request, and the certificate error
wording with `--insecure` against a local self-signed HTTPS stand-in. `strace` showed folder creation
with mode 0700 and the temporary file created with mode 0600; 20 concurrent session saves left one
whole 0600 file.
