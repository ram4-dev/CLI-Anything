# adguardhome

## Different from Python on purpose

| Command | Python | Blood |
|---|---|---|
| credentials embedded in `--host` (`user:pass@host`) | — | never appear in output or errors; the host is shown and reported without them |
| `config save` with a new file | — | creates it 0600; an existing file keeps its permissions |
| `config save` | — | replaces the file whole in its folder: the temporary is created 0600, then its owner, group and then its mode are set by descriptor (`fchown` before `fchmod`), it is fsynced, and it is renamed over the target; a link, direct or chained, is resolved by the system and its destination is replaced whole with the link kept. For a hard link, a folder that refuses a new file or an owner/group that cannot be restored, a regular file is rewritten in place under `flock` without truncating first: grows the file to the new length with spaces, writes the new body padded with spaces in one call and truncates to the new length, so a cut leaves the old or new JSON and a failed write keeps the original. Refuses a read-only file or a folder with the same error; no temporary remains after success, error or SIGTERM; a SIGKILL before the rename can leave one temporary with the configuration inside and the file's mode (0600 until its `fchmod`) |
| SIGTERM while `config save` writes | killed by SIGTERM with exit `-15`; a cut may leave the target truncated | removes its temporary and exits 143; the target stays the old or the new config whole |
| server unreachable, closed, reset or answering garbage | the last line is requests' `ConnectionError` detail | the same `Cannot connect to AdGuardHome at ...` message; the last line is `net`'s detail (`Connection refused`, `connection closed before the response ended`, `malformed response: ...`, `connection lost: ...`); exit code 1 and the `--json` envelope are the same |
| request times out | waiting for headers prints requests' bare `{HTTP|HTTPS}ConnectionPool(...): Read timed out. (read timeout=10)`; a body that stalls prints the `Cannot connect` message with `HTTPConnectionPool(...): Read timed out.` | `net` does not tell the two phases apart: with https it prints the bare `HTTPSConnectionPool(...): Read timed out. (read timeout=10)`; with http it prints the `Cannot connect` message with `HTTPConnectionPool(...): Read timed out. (read timeout=10)` (the detail keeps the suffix) |
| `AGH_HOST`, `AGH_PORT`, `AGH_USERNAME`, `AGH_PASSWORD` with bytes that aren't UTF-8 | Python reads them with surrogates: the URL check fails with `Failed to parse: Name '...' is not a valid IDNA label`, and a non-Latin-1 password crashes in requests' header encoding | read in bytes and decoded lossily: a non-empty value is never treated as absent; an invalid host fails with `invalid URL: invalid host name` and **no request is made to the default server**; a non-Latin-1 password is reported as `basic auth username or password is not latin-1` in the ordinary error envelope (and in `--json`), never in a crash with the value |
| `--config` or `HOME` with bytes that are not UTF-8 | uses the raw bytes; plain config save crashes under PYTHONIOENCODING=utf-8 printing the surrogate, `--json` prints it as `\udcXX` | touches the same raw file or folder; plain config save prints the lossy path, `--json` prints the same `\udcXX` escapes |
| response body cut short | — | reports the `Cannot connect` message with `malformed response: unexpected EOF before response body completed` |
| response with broken gzip | — | reports `response decoding failed` |
| redirect to a non-http scheme | — | reports `invalid redirect` |
| response with only a 1xx status | — | reports the `Cannot connect` message with `connection closed before the response ended` |
| error status with a custom reason phrase | — | uses the standard reason phrase for the status |
| `--host ::1` | — | reports `Invalid URL 'http://::1:1/control/status': No host supplied` |
| `--host` with an overlong label | — | reports `invalid URL` |
| `--host 127.1` or `0x7f.1` | — | only standard dotted-quad IPv4 and host names are accepted; these fail with `invalid URL` |
| `--host` with a backslash in the username or password | — | sends the request with them as written, keeping the backslash in the credentials |
| arguments with bytes that are not UTF-8 | — | decoded lossily, so the replacement character U+FFFD is sent; `--username` with such bytes is reported as `basic auth username or password is not latin-1` in the normal error envelope |
| a deeply nested JSON answer (5000 levels) | — | printed as received |
| several errors at once (`--config` unreadable plus a bad option or unknown command) | — | the command-line error is reported first; the unreadable `--config` error is reported when it is the only error |
| `--config` FIFO or process substitution | — | read or written through it; a signal aborts while it waits |
| `HOME` unset | uses the system user's home directory | refuses with `HOME is not set and no home directory is available` before any request or file change, in every command; `--config` still works |
| a usage error | Click's hint says `Try 'cli-anything-adguardhome -h' for help.` (this harness defines `-h`) | `Try 'cli-anything-adguardhome --help' for help.` (shared `kit` always writes `--help`) |
| HTTP proxies and `~/.netrc` | requests reads `http_proxy`/`https_proxy`/`no_proxy` and `~/.netrc` credentials | ignored: net connects directly and uses only the credentials from the command or config, never a proxy or netrc |
| interactive mode | REPL | refused with `kit.no_repl` (exit 2) |
| `--describe` | does not exist | Blood's own description |

## Signals

One SIGINT watcher is opened at the start of the run, after checking the inherited disposition with `sigaction` without
changing it, and stays open through every request, while the config file is read or written (a FIFO with no writer or
reader still aborts), and while stdout is written. Ctrl-C while a request waits for headers or a slow body cancels it at
once; Ctrl-C between two requests aborts before the next request is sent; Ctrl-C before or while printing aborts before
any further output. In every case it prints `\nAborted!\n` on stderr and exits 1, like Click in Python (plain and
`--json`). Ctrl-C while stdout is blocked on a full pipe also leaves `\nAborted!\n` and exits 1 (stdout is written in
chunks when poll says it is writable). When SIGINT was already ignored when the process started, it is not watched and
the request runs to its answer.

SIGTERM is watched only while the temporary config file exists: when it arrives the temporary is removed and the process exits 143; when SIGTERM was already ignored it stays ignored. A SIGTERM outside that window ends the process as the system does (no temporary exists then).

The watcher opens in the adapter body, after `kit` parses the arguments and writes `--help` or a usage error. A Ctrl-C
in that first instant, or while `kit` writes `--help` on a full stdout, ends the process with exit 130 and no `Aborted!`;
covering that would need the watcher opened in `kit.start`. A signal arriving between the last check and closing the
watcher is not reported. When SIGINT was blocked (not ignored) by the parent, the watcher reads the pending signal when it
is opened and the command aborts before any request. A signal arriving between the last check and sending a request can
still let that request start; no run stayed hung.

`--json` errors from `main` are Python's: `{"error": "..."}` on stdout with exit 1 (no `type` key), or the bare message on stderr without `--json`. Like Python, `main` decides JSON by looking for the exact argument `--json` anywhere in `argv`, even when Click took it as an option's value.

## Error names

- JSON flag: `as_json` (`--json`).
- In JSON: only `{"error": ...}` from `main`'s `except (RuntimeError, RequestException)`; usage errors stay Click's plain text on stderr.
- Unknown class in Blood: Python's traceback header and class on stderr (`Traceback (most recent call last):` + `Class: message`), matching Python's uncaught exceptions (`ValueError` from `AGH_PORT`, `TypeError` from a config file that isn't a dict, `UnicodeDecodeError` from a
  non-UTF-8 config file, `PermissionError`/`IsADirectoryError` from `config save`). `kit.Naming` has `traceback: true`.

## Defects kept for compatibility

- `config save` overwrites an existing config file, replacing unknown keys with the five it knows.
- `--config` pointing to a link writes through it (the link stays and its target changes).
- A SIGKILL during `config save` before the rename leaves the temporary `.NAME.blood-tmp-PID-N` in the config folder with the configuration (password included) and the file's mode (0600 until its `fchmod`, then the original mode); a later save does not remove it. `fsync` is called on the temporary before the rename and on the in-place file after its truncate, but the folder is not fsynced, so a power cut right after the rename can still lose the directory entry; power loss was not tried.
- A config file that is not valid JSON or cannot be opened (the default path, or a directory) is silently ignored and defaults apply; an existing unreadable file given to `--config` is refused with Click's usage error before any request; a non-UTF-8 config file crashes. `--config` paths are used as the system resolves them: `~` is literal, `..` goes through links, and a dangling link is written through to its target. A path whose bytes are not UTF-8 is read and written under its exact bytes.
- `config show` only hides the password (`***` when set); the password is stored in plain text in the config file (new files are 0600).
- `filter toggle` and `log config --enabled/--disabled/--interval` read the current settings and then POST the merged config, keeping cookies in one session as Python's `requests.Session` does.
- Values read from a config file are used with Python's types (`port: true`, `null`, strings); `config test` spreading a non-dict response fails with `TypeError` as Python does.
- No `Request.own_headers` are needed: the only credential header is Basic `Authorization`, which `net` already drops on a redirect to another server; cookies from `Set-Cookie` stay in the session.
- The 10 s request timeout is Python's; its read-timeout detail keeps requests' `(read timeout=10)` suffix, and the timeout was run in the parity cases against a stalled body and against headers that never arrive over http and https.

## Tried on the real thing

Every command, its `--json` form, its request method/path/query/body, Basic auth, cookies, redirects, non-JSON/empty/error
answers, config files (load/save, links, hard links, self-links, read-only, folders, bad types, an unreadable `--config` and default file, non-UTF-8 `--config` and `HOME` bytes, `HOME` unset, invalid URLs), environment overrides (including non-UTF-8 bytes
and non-Latin-1 passwords), connection refused, a server that closes without answering, answers something that is not HTTP, resets the connection, stalls a body past 10 s (plain and `--json`), times out waiting for headers over http and https, Ctrl-C during a delayed request, while config waits on a FIFO and the stand-in's hit log are covered
against `parity/fake_adguardhome.py` in `parity/cases/adguardhome.py`. `config save` was also checked against `parity/fake_adguardhome.py` for file modes
(new 0600, existing owner, group, mode and links kept), literal `~` and `..` through a link, a dangling link, a process
substitution, direct and chained links replaced whole, a folder without search permission for `--config` matching
Python's `PermissionError` with no request, a hard link and a protected folder with a full disk (`ulimit -f`) keeping
the original, `fchown` before `fchmod` and `fsync` before the rename by syscall trace, a held `flock`, two processes
at once on one hard link, and SIGKILL and SIGTERM at every syscall (Linux only; the distinct-group branch runs only
where the user can use another group, and was skipped on the verify machine). No temporary remained after success,
error or SIGTERM; a SIGKILL before the rename left one. The Ctrl-C cases set the server mode after the reset, require
the process alive at the signal (reading one output byte for the full pipe) and wait for a blocked FIFO read on Linux;
a copy built to ignore Ctrl-C failed every aborting Ctrl-C case (the already-ignored case passed it, as expected), and
80 runs of the FIFO read were stable. Code and tests were checked at commit `b9d51ad`; this note is the only change
after it. Credentials in `--host` were checked across output and every error kind the stand-in produces. With `HOME` unset the port refuses before any request and works with `--config`. Raw local sockets were used to check the broken gzip, cut body, ftp redirect, 1xx status, custom reason phrase, overlong label, `127.1`/`0x7f.1`, non-UTF-8 username and 5000-level JSON answers listed above.

Also tried with the official AdGuardHome v1.0.3 Linux amd64 binary in a temporary folder on 127.0.0.1 (high web and DNS
ports, configured through its install wizard, test credentials): both versions gave the same stdout, stderr and exit
code for `config show`, `server status`, `server version`, `tls status`, `filter status/list/toggle on/off`,
`blocking parental/safebrowsing/safesearch status`, `blocked-services list/set/list`, `clients show`,
`stats config` (get and `--interval`), `log config` (get, `--disabled`, `--enabled`), `log show/clear`, `rewrite add/list/
remove/list`, `dhcp status/leases` and `stats reset`, each plain and `--json`. `clients list` includes live ARP neighbours that
changed between runs; with the real server's `"clients": null`, `clients show` raises the same `TypeError` in both. The
`clients add`/`remove` runs shared one live server, so the second version's identical call was answered 400 by the server;
that case is covered against the stand-in instead. Not tried against the real program: `server restart`,
`filter add/remove/enable/disable/refresh` (they fetch remote URLs), `dhcp add-static`/`remove-static` (DHCP off), and the
10 s timeout.
