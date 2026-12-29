# quietshrink

## Different from Python on purpose

| Command | Python | Blood |
|---|---|---|
| `--describe` as the only argument | usage error (`No such option: --describe`) | answers Blood's own description, like every adapter; `--describe` with another word is the same usage error |
| `compress` to an output that already exists | runs the script, which overwrites it | refuses with `Error: Output file already exists: <path>. Use --overwrite to replace.` and exit 1, unless `--overwrite` or `--replace` is given (with `--replace` alone, as before) |
| `compress` to the input file itself (same path, link or hard link) | runs the script, which can truncate the input and, with `--replace`, leave only `<input>.quietshrink_backup` | refuses always, also with `--replace` or `--overwrite`: `Error: Output file is the same as the input file: <path>. Choose a different output path.` |
| `compress --overwrite` | `No such option: --overwrite`, exit 2 | accepted for an existing output; handled by the wrapper and never passed to the bash script; `--help` keeps Python's text, so it isn't listed there |
| `probe`'s ffprobe child | `argv[0]` is the bare `"ffprobe"` | `argv[0]` is the path found on PATH; a script sees the same resolved `$0` on both sides (the kernel passes the script path) and ffprobe doesn't print a binary's `argv[0]` |

`compress` and `doctor` pass the path found by `which` on both sides, so their children get the same `argv[0]`.

### Error names

- JSON flag: `--json` on each subcommand (there is no root option). `kit.start` looks for `json_mode` on the root,
  where it is absent, so an uncaught exception prints Python's crash form on stderr and exits 1, also with `--json`.
- In JSON: `--json` changes only what `emit` prints (the answer dict or `presets`). Failures are either the
  harness's own dicts (`compression_failed`, `invalid_output`, `probe_failed`, `ffprobe not found`) or an uncaught
  exception's traceback on stderr, never a JSON envelope.
- ClickException from `find_bash_cli`: `Error: quietshrink bash CLI not found on $PATH. ...` on stderr, exit 1,
  also with `--json`, as Click prints it in Python.
- Unknown class in Blood: `Traceback (most recent call last):` and the class on stderr, without Python's frames
  (`Naming { keep: ["ClickException", "FileExistsError"], traceback: true }`). The output guards raise `FileExistsError`,
  printed as `Error: <message>` on stderr with exit 1, also with `--json`.
- In Python: the same.

## Children, environment and signals

- Every child (`quietshrink`, `ffprobe`, `ffmpeg`) is looked up only in the folders `PATH` names and started
  through `RawCommand` with `env = .Some(std.sys.Env.snapshot())`, so non-UTF-8 environment values reach
  it byte for byte. `std.sys.Command.env` (text only) is not used.
- `probe` looks for `ffprobe` itself along `PATH`, skipping entries that can't start (empty, text, missing or
  broken `#!`) and trying the next one, as Python's exec search does; if none can start it reports the first broken
  one's error. `compress` and `doctor` use `kit.which`, which takes the first executable entry.
- stdin is inherited; stdout is a pipe and stderr a private `0600` temp file in `TMPDIR` (falling back to `/tmp`),
  so neither stream can deadlock the other. The temp file is opened `O_EXCL` for reading and writing, unlinked as
  soon as the child starts, and read through the descriptor the parent keeps open; a SIGTERM or SIGHUP sent to
  the wrapper while the child runs leaves no `cli-anything-quietshrink-*.err` file (only a signal in the instant
  between creating the file and starting the child can leave one).
- Ctrl-C: a signal watcher for SIGINT aborts even after the child closed stdout (the wrapper waits for the child's
  exit polling signals every 10 ms). On SIGINT the wrapper gives the child up to 0.25 s to finish (like Python's
  `subprocess.run`), then kills it with SIGKILL by its pid, reaps it and prints `\nAborted!\n` on stderr with exit 1.
- stdout and stderr are decoded strictly as UTF-8 with CPython's `UnicodeDecodeError` words (`byte 0x.. in
  position ..` / `bytes in position a-b: invalid start byte | invalid continuation byte | unexpected end of
  data`), stdout before stderr, then CRLF and CR become LF.
- A program that can't start: a file that is neither Mach-O (macOS) nor ELF (Linux) nor a `#!` script is refused
  with `OSError: [Errno 8] Exec format error: '<name>'`; a `#!` whose interpreter is missing gives
  `FileNotFoundError`, one whose interpreter can't run gives `PermissionError`. With `probe` the name is
  `'ffprobe'`, with the other commands the path `which` found, as in CPython.

## Defects kept for compatibility

- `compress` copies the bash CLI's stdout; JSON that is not an object crashes plain output with Python's
  `AttributeError: '...' object has no attribute 'items'`, and a non-zero exit or bad JSON prints the error dict
  even with `--json`.
- `probe` does not catch bad JSON from ffprobe nor bad values inside it (`duration: "N/A"`, wrong-shaped
  `streams`/`format`); Python crashes with a traceback, and Blood copies the class and words.
- `doctor` decodes ffmpeg's stdout and stderr strictly before checking the exit code, though it only looks for
  `hevc_videotoolbox` in stdout; a non-zero exit becomes `hevc_videotoolbox available: false`, while a spawn error
  crashes. `platform.machine()` and `platform.system()` are read at runtime (target OS plus `host_arch`).
- `probe` prints `str(Path(...))` for the path (doubled slashes and `.` parts removed, `..` kept); copied.

## Shared parser note

Blood's shared click parser (`kit/click.blood`) does not reparse the rest as root options after a leading `--` at
the root when the next word looks like an option (`-- --bogus` says `No such option: --bogus` in Python and `No
such command '--bogus'` in Blood). Eager `--version`/`--help` are handled before `kit.start`, including after a
leading `--`; root errors after `--` are left to the shared parser. Reported to the Captain.

## Tried on the real thing

At commit `d69d5f7720439158e9b148515a13e541d893fcf6`, on macOS arm64 with Homebrew ffmpeg/ffprobe 8.1.2
(`hevc_videotoolbox` listed): generated a 1.5 s 320x180 testsrc + sine clip (libx264/aac) in a temporary folder with
its own `HOME` and `TMPDIR`, and a temporary bash `quietshrink` stand-in that really ran ffmpeg with
`hevc_videotoolbox`. `probe` (plain and `--json`), `doctor` (plain and `--json`) and `compress` (plain and `--json`,
tiny and transparent) gave identical stdout, stderr and exit code in Python and Blood; both compressed files were
hevc, with the same ffprobe output and sizes (28370 and 30118 bytes; the tiny clip grew because of hardware HEVC
overhead).

Not tried: the real upstream bash `quietshrink` script (not installed; parity uses `parity/fake_quietshrink.py` and
the real check above used the temporary stand-in), real screen recordings, and Linux (where `hevc_videotoolbox`
does not exist and `doctor` reports it absent). The parity cases run the fake programs only, never an installed
program, and use a temporary `HOME` and `TMPDIR`.
