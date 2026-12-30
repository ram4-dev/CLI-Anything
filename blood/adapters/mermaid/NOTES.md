# mermaid

## Different from Python on purpose

| Command | Python | Blood |
|---|---|---|
| no subcommand, `repl` | interactive mode | refuses with `kit.no_repl` (exit 2) |
| `project new -o` at an existing file or link | writes the new project over it | refuses with `FileExistsError: Output already exists: <path>` and leaves it as it was |
| `export share` with userinfo in `MERMAID_LIVE_URL` | keeps the userinfo in the printed URL | leaves the userinfo out of the printed URL |

`MERMAID_RENDERER_URL` with userinfo is never dialed: both fail with `<urlopen error [Errno -2] Name or service not known>` and exit 1, without printing the userinfo (parity case `credentials in URLs`, commit 7635cad).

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
- Ctrl-C during `export render` cancels the request: stderr gets Click's `Aborted!` line, exit code 1 and no output
  file. A SIGINT ignored when the program starts stays ignored and the render completes (parity case `ctrl-c aborts
  a render`, commit ceef9ad). The watcher is opened in `fetch.blood` on the calling thread before the worker task, so
  the worker inherits the blocked mask; task cancellation wakes the HTTP client. No child program is launched, so
  there are no PATH or child-environment cases.
- `export render` writes like Python's `open(output, "wb")`: through links, with the umask. An existing output is
  refused without `--overwrite`; with `--overwrite` it is replaced, including when it is the open project file by
  another path or a symlink (parity case `render`).
- A read-only output makes `export render --overwrite` fail with `PermissionError` and stay untouched; without
  `--overwrite` it fails with `FileExistsError` first. A read-only open project: `diagram set` prints its result and
  then fails with `PermissionError` during auto-save, exit 1, keeping its stdout (parity case `read-only files and
  same-file output`, commit ceef9ad). A failed auto-save after a command now keeps the command's output before the
  error.
- `project new -o` refuses an existing file or symlink (parity case `project new does not overwrite`, commit
  7635cad); an existing directory still fails as a directory from saving.

## Defects kept for compatibility

- With `--overwrite` explicitly given, `export render` onto the open project file (directly, another path or a link)
  replaces the project with the rendered bytes, as Python does; without `--overwrite` both refuse.
- `project save <path>` and auto-save replace an existing target file, keeping its permissions and following links,
  as Python does.
- A write error on the output (for example a read-only file with `--overwrite`) happens after the renderer answered,
  as in Python.

## Tried on the real thing

Not tried against mermaid.ink or mermaid.live: they are online services, tested here only against
`parity/fake_mermaid.py`. The stand-in decodes the `pako:` payload with base64 and zlib and answers deterministic
SVG and PNG bodies; parity compares every command with and without `--json`, including the share URL's exact `pako:`
payload (19 cases, 274 commands with the full suite green at 7635cad). A local Mermaid renderer was not installed or
run, so no real render was made.
