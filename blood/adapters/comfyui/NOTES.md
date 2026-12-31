# comfyui

The harness speaks ComfyUI's REST API with the same requests as the Python CLI (click 8.3.1, requests 2.32.5):
`GET /system_stats`, `GET /`, `GET /queue`, `POST /prompt` with `{"prompt": ..., "client_id": ...}` (keys in that
order, Python's `json.dumps` spacing and escaping), `DELETE /queue` with `{"clear": true}`, `GET /history` with
`max_items` when given (exact, including integers larger than 64 bits), `GET /history/{prompt_id}`,
`POST /interrupt` with no body, `GET /object_info`, `GET /object_info/{node_class}`, and `GET /view` with `filename`,
`type` and (when truthy) `subfolder` in that order. Responses: 4xx/5xx become
`RuntimeError("ComfyUI API error {status} on METHOD endpoint: {text}")`, 204 or an empty body becomes
`{"status": "ok"}`, anything else is parsed as JSON with Python's `JSONDecodeError` message. Connection failures become
the harness's `Cannot connect to ComfyUI at {url}. Is ComfyUI running? Start it with: python main.py`; timeouts use
`Request to ComfyUI timed out: METHOD endpoint` (30 s for the JSON calls, 60 s for image downloads). `--url` is used as
given with trailing slashes stripped; its default `http://localhost:8188` is never contacted by the tests. A
generated client id is a lowercase UUID4. No environment variables are read, `HOME` is not used, no programs are
launched, and the binary links only Blood's standard library and the shared `kit`/`net`/`http` packages.

Plain output follows the harness's `output()`: the message, then indented `key: value` lines or `[i]` / `- item`
listings with Python's scalars and reprs; `--json` prints `json.dumps(..., indent=2)`. `workflow validate` prints
its result, then `  Workflow is valid.` or `  N error(s) found.` on stderr (no extra line with `--json`) and exits 0
either way. `queue clear` asks `Clear the queue? [y/N]: ` like `click.confirm(..., abort=True, err=json)`: the prompt
except its last character goes to stdout (stderr with `--json`), the last space always goes to stdout, invalid answers
repeat with `Error: invalid input`, and a no, empty answer, EOF or Ctrl-C becomes Click's `Abort`, reported by
`handle_error` as `Error: ` (plain) or `{"error": "", "type": "Abort"}` (`--json`), exit 1. With `--json` and stderr on
`/dev/full`, the failed prompt write reports `{"error": "[Errno 28] No space left on device", "type": "OSError"}`
on stdout and exits 120.

Non-UTF-8 arguments and paths are read as raw bytes with `std.os.args_bytes`; each option value is taken from its
own position in argv, and if two values cannot be told apart after lossy decoding it fails before sending or
writing. Raw argument text stays as bytes (`Text` and `RawFail`) from the argument to where it is opened, sent or
printed, with no marker inside a string: valid UTF-8, including a literal U+10FFFD followed by hex digits, is always
plain text and is never scanned, and text from the server or a workflow is likewise plain text (a NUL byte in it is
printed as-is). Plain `stderr` and JSON put an invalid byte as Python's `\udcXX` surrogate escape, and plain
`stdout` refuses a line containing one with Python's `UnicodeEncodeError` (keeping lines already printed before it,
as `workflow list` does). `queue prompt --client-id`, `images download --filename` and `--subfolder` refuse
non-UTF-8 values with `UnicodeEncodeError` before sending a request; path values in URLs (`models node-info`,
`images list`, `/history` ids and the base path) percent-encode the invalid byte's UTF-8 bytes as Python's request
path does. Workflow files, directories and image output paths stay raw bytes in `std.path.OsPath` from the argument
to the filesystem call. For `images download-all`, the output folder is created as Python does, then opened once
with the path the person wrote (the kernel resolves `..` and links there) and kept as a descriptor; every later
step is relative to it with `openat`/`mkdirat`, walking components without following links through the kernel and
resolving a link target component by component inside that folder. A non-UTF-8 output folder that is a link is
opened through it too. New image files are created with mode `0666` less the umask; created directories use `0777`
less the umask. Files and folders opened for writing are opened write-only, so with `--overwrite` a `0200` existing
file and a `0300` subfolder work as in Python.

## Different from Python on purpose

| Command | Python | Blood |
|---|---|---|
| no subcommand or `repl` | opens the interactive REPL | refused with `kit.no_repl` (root) or `No such command 'repl'`, exit 2 |
| `--describe` | no such option | prints commands and parameters as JSON, exit 0 |
| an error while `--url` has userinfo | — | masks everything up to the last `@` of the whole address, even with `/`, `?`, `#`, `%`, `\` or spaces in it and whether or not there is `://`, in plain and in `--json` |
| `models node-info` and `images list` path data | — | the value is percent-encoded as one path segment: `/`, `?`, `#`, `%` and non-ASCII never change the route or query, and a segment that is `.` or `..` has its dots encoded |
| `images download-all` with a server image name containing `..` or starting with `/` | — | refuses with `RuntimeError` before requesting `/view`: `Refusing image filename outside the output directory: <name>`; every name is checked before the first download |
| `images download-all` whose real destination folder resolves outside the requested folder | — | refuses with `RuntimeError` before requesting `/view`, or after `/view` if a link inside is swapped while it answers: `Refusing image filename outside the output directory: <name>`. The requested folder itself is opened once and may be a link; a relative link that climbs through it (`out/a -> ../out/real`) or an absolute link written through its linked path is also refused with that `RuntimeError`, even when it lands inside the folder, and a folder above the requested one or the requested folder itself swapped during `/view` still writes in the folder opened before the request |
| `images download-all` with a broken link as a destination folder component (`out/a -> nowhere`) | — | creates the target folder (`out/nowhere/`) and writes the image there |
| `images download-all` when a destination folder component is a regular file (`out/a`, image `a/b.png`) | — | fails before any `/view` request with `NotADirectoryError: [Errno 20] Not a directory: 'out/a/b.png'` |
| `images download-all` when the output folder is renamed while `/view` answers | — | writes the image through the folder opened before the request, but the reported `path` keeps the folder's old name |
| `images download-all` with a server image name containing NUL | — | raises `ValueError: embedded null byte` before creating the folder or requesting `/view` |
| `images download-all` with a link in the last part of the destination | — | refuses with `RuntimeError` before requesting `/view`, or after `/view` if the last part becomes a link while it answers: `Refusing to write image through a link: <name>`, with or without `--overwrite`; the last part is opened without following links under the opened output folder |
| a file that appears at the destination during `/view` without `--overwrite` | — | `images download` (for a non-link path) and `download-all` open with `O_EXCL` and fail with `FileExistsError`, keeping the file |
| `--url` with a password outside latin-1 | — | fails with `RequestException`: `basic auth username or password is not latin-1` (the shared `net` wording), in plain and `--json` |
| `images download` when an intermediate folder lacks search permission | — | requests `/view` before failing with `PermissionError: [Errno 13] Permission denied: '<parent>'` (for `--output mid/x/out.png`, `'mid/x'`) |
| `queue prompt` with a non-UTF-8 `--client-id`, `images download` with non-UTF-8 `--filename` or `--subfolder` | — | refuses before any request with `UnicodeEncodeError` |
| connection dropped before headers vs. body cut mid-response | `ConnectionError` wording vs. `ChunkedEncodingError` with its `IncompleteRead` counts | the shared `net` reports both as one body-read detail, so both take the `Cannot connect to ComfyUI at ...` wording (`RuntimeError`) |
| a failed prompt write on stdout (`/dev/full`, closed pipe) | exits 120 with the first `Error: [Errno ...]` line plus the interpreter's `Exception ignored` lines | exits 120 with that `Error: [Errno ...]` line (plain); in `--json` the exit code is the same |
| a transport error the shared `net` words itself (IPv6 literal, invalid header) | requests' own wording | `net`'s wording and class; connection failures instead use requests' host/port/url wording as above |
| `--url http://127.0.0.1:0` | `RuntimeError`: `Cannot connect to ComfyUI at ...` | `MissingSchema`: `Invalid URL '.../system_stats': No scheme supplied. Perhaps you meant https://...?` |
| `--url http://127.0.0.1:65536` | `InvalidURL`: `Failed to parse: http://127.0.0.1:65536/system_stats` | `InvalidURL`: `Failed to parse: '127.0.0.1:65536' is not a valid host or port` |
| `--url http://[::1` or `http://[fe80::1%25lo]:1` (no userinfo) | `InvalidURL` / connection failure | `MissingSchema`: `Invalid URL '.../system_stats': No scheme supplied. Perhaps you meant https://...?` |
| `--url` ending with a space or a newline | `InvalidURL`: `Failed to parse: Host '...' contains invalid character ' '` (or `\n`) | `InvalidURL`: `Failed to parse: '...' is not a valid host or port` (with the real newline in the quote) |
| `--url http:/h` or `http:h` | `InvalidURL`: `Invalid URL '...': No host supplied` | `MissingSchema`: `Invalid URL '...': No scheme supplied. Perhaps you meant https://...?` |

## Shared kit and net limits kept by this port

- About 10,000 nested JSON levels in a workflow or a response make the shared `kit` JSON parser stop Blood with
  SIGSEGV; ordinary nesting is handled.
- A GET whose connection is cut may be retried once by the shared `net`; POST and DELETE are not repeated.
- A 26 MB workflow takes about 28 s to parse in Blood (shared `kit` JSON parser).
- `images download --output a/../../x.png` when `a` does not exist fails with `File exists` (shared
  `kit.make_dirs`); other output paths were tried.
- Unreadable file or folder arguments surface as `PermissionError` with exit 1 instead of a path usage error (shared
  path check).
- `kit`'s own argv parser is lossy for non-UTF-8 options other than the fields this adapter reads as raw bytes.
- A lone surrogate (`\udXXX`) in a response or workflow becomes U+FFFD (shared `kit.loads`): `images list --json`,
  `system stats`, `queue history`, `models node-info`, the text `queue prompt` sends and `download-all` (which
  requests and writes `�.png` for a server name `\udcff.png`) carry U+FFFD.

### Error names

- JSON flag: `use_json` (`--json`, root only, as in Python).
- `kit.Naming` uses `keep_all: true`: plain errors are `Error: <message>` on stderr and JSON errors are
  `{"error": "<message>", "type": "<ClassName>"}` on stdout, with the Python class name (`RuntimeError`,
  `JSONDecodeError`, `ValueError`, `KeyError`, `IndexError`, `TypeError`, `AttributeError`, `OSError`,
  `PermissionError`, `IsADirectoryError`, `MissingSchema`, `InvalidURL`, `InvalidSchema`, `InvalidJSONError`,
  `UnicodeEncodeError`, `UnicodeDecodeError`, `Abort`...).
- A `ValueError` from a model list that is not a list keeps its own name and the exact
  `Expected list of checkpoint|LoRA|VAE|ControlNet names` text, as Python does; all other missing keys and bad shapes
  in model responses are wrapped as `Could not parse ... list from ComfyUI response: <Python message>`.
- Unknown class in Blood: `keep_all` gives the kind the port sets; no command can produce an unnamed class.

## Defects kept for compatibility

- `workflow list` treats unreadable or invalid JSON files (and directories named `*.json`) as `node_count: 0,
  valid: false` instead of failing; its `.json` name filter is case-sensitive and accepts names with non-UTF-8
  bytes.
- `workflow load` checks the `.json` suffix case-insensitively; a directory named `x.json` fails on opening with
  Python's `IsADirectoryError`.
- `models` list sorting uses Python's comparison order; a list of mixed types fails with Python's `TypeError`
  wording.
- `queue history` and `images list` keep Python's assumptions about response shapes: a non-dict history, a
  non-dict entry/status/output, non-list images, non-dict image entries, or a non-list `images` fail with the same
  `AttributeError`/`TypeError`/`KeyError` words as Python instead of being skipped. In `download-all`, non-text
  `subfolder` and `type` keep the request encoding (`None` omitted, numbers and booleans as text, lists repeated,
  dict keys repeated), a non-text `filename` fails with Python's `TypeError`, and a missing `filename` (empty) still
  meets the output directory as an existing path.
- `queue prompt` reports a server `error` as `ComfyUI rejected the workflow: <message or str(error)>`, including
  Python's dict/list repr when there is no `message` key.
- `workflow load`, `validate` and `queue prompt` with `NaN`, `Infinity`, `-Infinity` or `1e400` in the workflow fail
  before sending with `InvalidJSONError: Out of range float values are not JSON compliant: <value>`.
- `images download` refuses an existing output before any request unless `--overwrite`, writes through symlinks as
  `Path.write_bytes` does, follows `..` in the user's path, and accepts `/dev/null`, `/dev/stdout`, `/dev/full` and
  FIFOs; new files follow the umask.
- `download-all` leaves images already written before a later non-security failure (for example a later existing
  file or server error); name, destination-folder and last-part checks all run before the first request.
- `images download-all` does not check permissions on `--output-dir` before the history request, only before writing.

## Signals and confirmation

- Ctrl-C during a waiting request (slow `GET /history/{id}` plain and `--json`, slow `POST /prompt`, and a slow
  `/view` body) cancels the request at once, prints `\nAborted!\n` on stderr and exits 1, sent to the whole process
  group as a terminal does. When SIGINT was already ignored when the process started, the request runs to its answer
  and exits normally (plain and `--json`).
- Ctrl-C while printing a blocked response (tested with a large `system stats` reply, plain and `--json`) stops
  printing, writes `\nAborted!\n` on stderr and exits 1.
- Ctrl-C at the `queue clear` confirmation prompt in a pty gives Click's `Abort` envelope (`Error: ` plain,
  `{"error": "", "type": "Abort"}` with `--json`), exit 1, like Python. The pty test sends it only while the
  process is waiting in a read (`/proc/PID/syscall` on Linux), repeating it until the process leaves when that
  cannot be read.
- `queue clear` from stdin: non-UTF-8 bytes fail with `UnicodeDecodeError` and no `DELETE` is sent; a line over 1 MiB
  is an invalid answer and repeats the prompt; EOF aborts.
- `--url` forms with credentials (a password with `/`, `?`, `#`, `@`, `%`, `\` or spaces, invalid ports, no host,
  another scheme and forms without `://` such as `http:/u:C@h`, `//u:C@h`, `http:u:C@h` and `u:C@h`) were compared on
  local or reserved names, plain and `--json`: no text up to the last `@` shows in Blood's output. `//h` matches
  Python in plain and `--json`; the other rare forms without credentials have their exact wording in the table above.

## Not tested

- The real ComfyUI application: it was not installed or run here (it needs PyTorch and a GPU); everything was compared
  against `parity/fake_comfyui.py`, local closed ports and reserved names. The fake covers every command and option,
  malformed model/queue/history shapes, 4xx/5xx, empty/204 replies, non-JSON, gzip, Latin-1 charset, BOM, invalid
  UTF-8, NUL + hex and U+10FFFD + hex text through arguments, `--url`, replies, errors and names, a body cut
  mid-character, redirects with and without `Location`, slow headers, a slow body, a dropped connection, a
  connection cut mid-body, links swapped while `/view` answers, a folder above the output folder swapped
  repeatedly while it answers and a file appearing at the destination during `/view`.
- The 30 s and 60 s timeouts themselves: only their wording and exit code were reviewed, not waited out.
- TLS: Blood's TLS is 1.3 only and unaudited; no HTTPS server was tried.
- The default `http://localhost:8188` address was never contacted.

## Tried on the real thing

Only against `parity/fake_comfyui.py`, a closed local port (`127.0.0.1:1`) and a reserved name: every command and
option with and without `--json`, files, confirmation prompts in a pty and through stdin, signals, malformed
responses, symlinked destinations and folders above them, non-UTF-8 paths and arguments, U+10FFFD + hex and
NUL + digits texts, and URL path data compared with the Python harness.
The code was last changed at commit `ba2ab95dc22d4bfc1f77b77d76decff38810c8bf`; parity then compared 55/55 cases and
693 commands. Later commits only update these notes.

Plain `stdout` always refuses invalid bytes, whatever the locale. Python does so when its `stdout` is strict UTF-8, as
in parity (`PYTHONIOENCODING=utf-8`); with `LANG` empty, `C` or `C.UTF-8` it prints the bytes and exits 0. The position
in that error differs from Python's when the text also has terminal codes or a line break before the invalid bytes.
