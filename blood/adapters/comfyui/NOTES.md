# comfyui

The harness speaks ComfyUI's REST API with the same requests as the Python CLI (click 8.3.1, requests 2.32.5):
`GET /system_stats`, `GET /`, `GET /queue`, `POST /prompt` with `{"prompt": ..., "client_id": ...}` (keys in that
order, Python's `json.dumps` spacing and escaping), `DELETE /queue` with `{"clear": true}`, `GET /history` with
`max_items` when given, `GET /history/{prompt_id}`, `POST /interrupt` with no body, `GET /object_info`,
`GET /object_info/{node_class}`, and `GET /view` with `filename`, `type` and (when non-empty) `subfolder` in
that order. Responses: 4xx/5xx become `RuntimeError("ComfyUI API error {status} on METHOD endpoint: {text}")`, 204 or
an empty body becomes `{"status": "ok"}`, anything else is parsed as JSON with Python's `JSONDecodeError` message.
Connection failures become the harness's `Cannot connect to ComfyUI at {url}. Is ComfyUI running? Start it with:
python main.py`; timeouts use `Request to ComfyUI timed out: METHOD endpoint` (30 s for the JSON calls, 60 s for image
downloads). `--url` is used as given with trailing slashes stripped; its default `http://localhost:8188` is never
contacted by the tests. A generated client id is a lowercase UUID4. No environment variables are read, `HOME` is not
used, no programs are launched, and the binary links only Blood's standard library and the shared `kit`/`net`/`http`
packages.

Plain output follows the harness's `output()`: the message, then indented `key: value` lines or `[i]` / `- item`
listings with Python's scalars and reprs; `--json` prints `json.dumps(..., indent=2)`. `workflow validate` prints
its result, then `  Workflow is valid.` or `  N error(s) found.` on stderr (no extra line with `--json`) and exits 0
either way. `queue clear` asks `Clear the queue? [y/N]: ` like `click.confirm(..., abort=True, err=json)`: the prompt
except its last character goes to stdout (stderr with `--json`), the last space always goes to stdout, invalid answers
repeat with `Error: invalid input`, and a no, empty answer, EOF or Ctrl-C becomes Click's `Abort`, reported by
`handle_error` as `Error: ` (plain) or `{"error": "", "type": "Abort"}` (`--json`), exit 1.

## Different from Python on purpose

| Command | Python | Blood |
|---|---|---|
| no subcommand or `repl` | opens the interactive REPL | refused with `kit.no_repl` (root) or `No such command 'repl'`, exit 2 |
| `--describe` | no such option | prints commands and parameters as JSON, exit 0 |
| an error while `--url` has userinfo | prints the base URL it was given | prints the URL without userinfo in connection and URL errors |
| `models node-info` and `images list` path data | the value goes raw into the URL path | the value is percent-encoded as one path segment: `/`, `?`, `#`, `%` and non-ASCII never change the route or query, and a segment that is `.` or `..` has its dots encoded |
| `images download-all` with a server image name containing `..` or starting with `/` | joins it onto the output folder | refuses with `RuntimeError` before requesting `/view`: `Refusing image filename outside the output directory: <name>`; names inside the folder (including subfolders) work as before |
| connection dropped before headers vs. body cut mid-response | `ConnectionError` wording vs. `ChunkedEncodingError` with its `IncompleteRead` counts | the shared `net` reports both as one body-read detail, so both take the `Cannot connect to ComfyUI at ...` wording (`RuntimeError`) |
| a failed prompt write on stdout (`/dev/full`, closed pipe) | exits 120 with the first `Error: [Errno ...]` line plus the interpreter's `Exception ignored` lines | exits 120 with that `Error: [Errno ...]` line (plain); in `--json` the exit code is the same |
| a transport error the shared `net` words itself (IPv6 literal, invalid header) | requests' own wording | `net`'s wording and class; connection failures instead use requests' host/port/url wording as above |

### Error names

- JSON flag: `use_json` (`--json`, root only, as in Python).
- `kit.Naming` uses `keep_all: true`: plain errors are `Error: <message>` on stderr and JSON errors are
  `{"error": "<message>", "type": "<ClassName>"}` on stdout, with the Python class name (`RuntimeError`,
  `JSONDecodeError`, `ValueError`, `KeyError`, `IndexError`, `TypeError`, `AttributeError`, `OSError`,
  `PermissionError`, `IsADirectoryError`, `MissingSchema`, `InvalidURL`, `InvalidSchema`, `Abort`...).
- A `ValueError` from a model list that is not a list keeps its own name and the exact
  `Expected list of checkpoint|LoRA|VAE|ControlNet names` text, as Python does; all other missing keys and bad shapes
  in model responses are wrapped as `Could not parse ... list from ComfyUI response: <Python message>`.
- Unknown class in Blood: `keep_all` gives the kind the port sets; no command can produce an unnamed class.

## Defects kept for compatibility

- `workflow list` treats unreadable or invalid JSON files (and directories named `*.json`) as `node_count: 0,
  valid: false` instead of failing.
- `workflow load` only checks the `.json` suffix case-insensitively; a directory named `x.json` fails on opening
  with Python's `IsADirectoryError`.
- `models` list sorting uses Python's comparison order; a list of mixed types fails with Python's `TypeError`
  wording.
- `queue history` and `images list` keep Python's assumptions about response shapes: a non-dict history, a
  non-dict entry/status/output, non-list images, non-dict image entries, or a non-list `images` fail with the same
  `AttributeError`/`TypeError`/`KeyError` words as Python instead of being skipped.
- `queue prompt` reports a server `error` as `ComfyUI rejected the workflow: <message or str(error)>`, including
  Python's dict/list repr when there is no `message` key.
- `images download` refuses an existing output before any request unless `--overwrite`, writes through symlinks as
  `Path.write_bytes` does, follows `..` in the user's path, and accepts `/dev/null`, `/dev/stdout`, `/dev/full` and
  FIFOs; `download-all` leaves the images already written before a later image fails.
- `images download-all` does not check permissions on `--output-dir` before the history request, only before writing.

## Signals

- Ctrl-C during a waiting request (slow `GET /history/{id}` plain and `--json`, slow `POST /prompt`, and a slow
  `/view` body) cancels the request at once, prints `\nAborted!\n` on stderr and exits 1, sent to the whole process
  group as a terminal does. When SIGINT was already ignored when the process started, the request runs to its answer
  and exits normally (plain and `--json`).
- Ctrl-C at the `queue clear` confirmation prompt in a pty gives Click's `Abort` envelope (`Error: ` plain,
  `{"error": "", "type": "Abort"}` with `--json`), exit 1, like Python.
- `--url` with userinfo, invalid URLs, empty `--url`, refused port and unresolvable host were compared on local or
  reserved names; credentials never appear in Blood's output.

## Not tested

- The real ComfyUI application: it was not installed or run here (it needs PyTorch and a GPU); everything was compared
  against `parity/fake_comfyui.py`, local closed ports and reserved names. The fake covers every command and option,
  malformed model/queue/history shapes, 4xx/5xx, empty/204 replies, non-JSON, gzip, Latin-1 charset, BOM, invalid
  UTF-8 and a body cut mid-character, redirects with and without `Location`, slow headers, a slow body, a dropped
  connection and a connection cut mid-body.
- The 30 s and 60 s timeouts themselves: only their wording and exit code were reviewed, not waited out.
- TLS: Blood's TLS is 1.3 only and unaudited; no HTTPS server was tried.
- The default `http://localhost:8188` address was never contacted.

## Tried on the real thing

Only against `parity/fake_comfyui.py`, a closed local port (`127.0.0.1:1`) and a reserved name: every command and
option with and without `--json`, files, confirmation prompts in a pty and through stdin, signals, malformed
responses and path data compared with the Python harness; the code was last changed at commit
`041e94bc5c171991bf85f323d0a61fb190e88498` (28/28 cases, 510 commands). `blood/verify.sh comfyui` with
`heavy-turn --mem 2G` ended `ALL GREEN: comfyui` on commit `3314282efc6b57b921dc6ccc9f9d38fa66461a9e` (same code; later
commits here only update these notes).
