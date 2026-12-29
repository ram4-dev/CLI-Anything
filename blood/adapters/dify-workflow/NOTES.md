# dify-workflow

## Different from Python on purpose

| Command | Python | Blood |
|---|---|---|
| upstream found as a Python module | asks the interpreter running the wrapper | asks `python3` on PATH whether `dify_workflow` is installed, then `python` if `python3` has no module; the module is looked up only among the installed ones; otherwise the same install guidance |

### Error names

- JSON flag: none (`--json` goes to upstream).
- In JSON: none (it only forwards).
- Unknown class in Blood: `Traceback (most recent call last):` and the class on stderr.
- In Python: the same.

## Environment, temp file and Ctrl-C

- Every child (upstream program, module lookup and module run) is launched through `RawCommand` with
  `env = .Some(std.sys.Env.snapshot())` (with `PYTHONPATH` cleaned for the module), inside the adapter. `std.sys.Command.env`
  takes `Vec<str>` and mangles or drops values and names that are not UTF-8, so it is not used. With `EnvMap`,
  `std` passes non-UTF-8 values and names through intact: a stand-in recording `os.environb` received
  `WEIRD=caf\xe9` and `DIFY_ENV_\xffNAME=valor` byte for byte on the program normal/raw and module normal/raw paths
  (parity case `environment bytes reach upstream intact`).
- The stderr temp file is created `0600` with `O_EXCL` (falling back to `/tmp`), unlinked as soon as
  the child starts, and read through the descriptor the parent keeps open. A SIGTERM or SIGHUP sent to the wrapper
  while the child runs leaves no `cli-anything-dify-*.err` file in `TMPDIR` (parity case `terminate and hangup leave
  no stderr temp file with raw arguments`); only a signal in the instant between creating the file and starting the
  child can leave one.
- Both the ordinary and the raw-argument paths wait for stdout EOF, as `subprocess.run(capture_output=True)` does:
  if the program leaves a background process holding stdout open, the wrapper waits for its output to end too
  (parity case `background process holding stdout open is awaited`). If the program closes stdout and stays alive,
  Ctrl-C still aborts after the 0.25 s grace instead of blocking in `ReadPipeChild.close` (parity case `ctrl-c aborts
  after stdout closes with raw arguments`).

## Defects kept for compatibility

- The wrapper never interprets forwarded arguments: every upstream failure becomes `Error: <message>` with exit code 1, and when upstream writes both streams on failure only stderr (or stdout if stderr is empty) is kept, trimmed.
- When upstream succeeds, what it wrote on stderr is dropped, as Python's `_emit` does.
- No timeout on the upstream command: if it never exits, both versions wait forever.
- When the module fallback crashes, its traceback adds one leading `File "<string>", line 1, in <module>` frame before the `runpy` frames (the last line, message and exit code match `python -m`).
- Root `--version` with another argument the shared kit parser rejects (`--version --bad`, `--version nope`) exits 2 as that error, and `--version --help` prints help, instead of printing the version like Click's eager option; `--help=value` is treated as help instead of Click's `Option '--help' does not take a value.` That is the shared kit's parsing, not fixed here.
- Shared `kit` differences seen through this adapter, pending #4 and not touched here: `dify-workflow` is looked up only in the folders named by `PATH`; `kit.which` accepts a file executable only by others, which then fails as `PermissionError` where Python says the command is not found; an ENOEXEC upstream says `[Errno 8] Unknown error 8` instead of Python's `[Errno 8] Exec format error`.

## Tried on the real thing

Upstream `dify-ai-workflow-tools` 0.1.1 cloned from https://github.com/Akabane71/dify-workflow-cli.git in a temporary venv with its own HOME: `list-node-types -j`, `guide -j`, `create -o w.yaml --template llm -j`, `validate -j`, `inspect` (plain and `-j`), `edit add-node`/`add-edge`/`remove-node`, `config set-model`/`add-variable`, `layout -j`, `export` (stdout JSON and `-o`), `import` to JSON, `diff` (matching and missing file) and `checklist`. Stdout, stderr and exit codes matched the Python wrapper, and the YAML/JSON files left by both were identical; upstream crashes and checklist failures went through both wrappers identically. Piping JSON to `edit update-node --data-file /dev/stdin` gave the same `✓ Updated node: code1` and the same YAML as Python; a Latin-1 filename argument reached upstream byte for byte (macOS refuses that name in both with the same `Illegal byte sequence` error). Against a stand-in upstream, Ctrl-C sends SIGINT to the wrapper and upstream: both print `Aborted!`, exit 1 and leave no upstream process, and give upstream 0.25 s to finish when it ignores SIGINT or cleans up for 0.1 s before exiting (parity case `ctrl-c aborts and kills upstream`), and the same holds with non-UTF-8 arguments when upstream dies from the signal, ignores it, catches it and exits 0, or cleans up for 0.1 s (parity case `ctrl-c aborts with raw arguments`). A stand-in closing stdout and staying alive, a SIGTERM/SIGHUP to the wrapper with a raw argument, a background process holding stdout open and non-UTF-8 environment values/names are covered by parity cases rather than the real upstream. Ctrl-C and those signal/temp-file cases were not retested against the real upstream.
