# quietshrink

## Different from Python on purpose

| Command | Python | Blood |
|---|---|---|
| `--describe` as the only argument | usage error (`No such option: --describe`) | answers Blood's own description, like every adapter; `--describe` with another word is the same usage error |
| `compress` to an output that already exists (given, default `<input>_compressed.<ext>`, or `<input>.quietshrink.mov` with `--replace`) | — | refuses with `Error: Output file already exists: <path>. Use --overwrite to replace.` and exit 1, unless `--overwrite` is given; checked with `lstat`, so any entry counts, including a broken symlink, and `--replace` alone does not skip the check |
| `compress --replace` when `<input>.quietshrink_backup` exists | — | refuses with `Error: Backup file already exists: <path>. It may be the only copy of the original; remove it first or compress without --replace.` and exit 1, also with `--overwrite`; the backup is checked with `lstat`, so any entry counts |
| `compress` to the input file itself | — | refuses always, also with `--replace` or `--overwrite`: `Error: Output file is the same as the input file: <path>. Choose a different output path.` |
| two `compress` runs at once | — | before the existing-file checks, each run takes a non-blocking `flock` on the resolved input, real output and `<input>.quietshrink_backup` (duplicate resolved paths once) in a hidden per-user lock folder under `/tmp`, holds all three until the script finishes, and unlinks its lock files under a short directory mutex on release; if the lock folder cannot be used the run goes on unchecked. A second run colliding on any path exits 1 with `Error: Another compress is running on the <input|output|backup> file: <path>. Wait for it to finish and try again.` If the process dies the kernel releases the locks and a later run reuses and unlinks the sentinel; an empty output path is never created for locking |
| `compress --overwrite` | `No such option: --overwrite`, exit 2 | accepted for an existing output; handled by the wrapper and never passed to the bash script. `compress --help` lists `  --overwrite                     Overwrite an existing output file` between `--replace` and `--json` (the `[OPTIONS]` usage line is unchanged); the exact difference is checked in `ACCEPTED`. It also appears in `--describe` and in the error message |
| an input that is a FIFO | passed to the bash script | the wrapper never opens the input to lock it, so it does not block; the FIFO reaches the script as in Python |
| `probe`'s ffprobe child | `argv[0]` is the bare `"ffprobe"` | `argv[0]` is the path found on PATH; a script sees the same resolved `$0` on both sides (the kernel passes the script path) and ffprobe doesn't print a binary's `argv[0]` |

`compress` and `doctor` pass the path found by `which` on both sides, so their children get the same `argv[0]`.

The output, backup and same-file guards and the per-path locks cover another `compress` run; they do not cover an unrelated program creating the output or backup path while the script is running.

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

## Shared kit and gen_spec notes

These come from `kit` or `tools/gen_spec.py`, not from this adapter, and are left as they are:

- Click `Path` readability: `gen_spec.py` doesn't emit `readable` and `kit/click.blood` doesn't check it, so an
  input without read permission is not rejected by the parser; the port passes that path to the child for
  `compress` and `probe` without checking whether it can be read. No parity case covers it.
- Arguments that aren't UTF-8: Blood gives the adapter text with U+FFFD in place of the bad bytes (Linux; pm2 notes
  the same), so a path that doesn't exist can become another name and an output path can be renamed before it
  reaches the script. The port uses the decoded strings, as every other adapter does.
- `kit.which` (used by `compress` and `doctor`, and followed by `probe`'s own `PATH` scan): programs are looked up only in
  the folders `PATH` names; without `PATH`, Python uses `/bin:/usr/bin` and
  here nothing is found; a folder ending in `//` leaves a double slash in the path. The port doesn't change
  `PATH` lookup.
- JSON read and written with `kit.loads`, `kit.dumps` and `std.json`: a lone surrogate such as `\ud800` becomes
  U+FFFD; 100,000 levels of nesting crashes Blood with SIGSEGV where Python raises `RecursionError`; integers
  longer than 4,300 digits are accepted here where Python rejects them. The port adds no limit or conversion. A
  real `quietshrink` or `ffprobe` doesn't produce any of these.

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

Not tried: real screen recordings, and macOS with real `ffmpeg`/`ffprobe` since the first check. The parity
cases run the fake programs only, never an installed program, and use a temporary `HOME` and `TMPDIR`.

At commit `24e5cf45deacce4266ad8b726c7e6a7319c51ecf` on Linux x86-64, the output guards (existing output, same
input by path, link or hard link, `--overwrite`), the Ctrl-C/output-closed/0.25 s grace behavior, the SIGTERM and
SIGHUP temp-file cleanup and the broken-`ffprobe` lookup were checked only against `parity/fake_quietshrink.py` in
the parity cases.

At commit `8b267158da630206cf0493ec45255532feb6b21d` on Linux x86-64 (`ffmpeg` 8.0.1 with `libx265`), the real
upstream bash `quietshrink` script (`achiya-automation/quietshrink` at `61ec389`) ran in temporary folders with
their own `HOME` and `TMPDIR` on a 1 s 160x90 clip, with `/usr/bin/ffmpeg` behind a wrapper that lists the macOS
encoder name and swaps it for `libx265`. Blood, plain and `--json`: an existing given output, an existing default
`<input>.quietshrink.mov` and an existing `<input>.quietshrink_backup` are refused with exit 1 and the message,
and the file and the input keep their bytes (hashes before and after); `--overwrite` writes a different output
(hevc/aac) and leaves the input; an output that is a link to the input is refused; `--replace` on a free name
rewrites the input once and leaves no backup; of two runs at once over the same input, the second exits 1 with
the message while the first finishes with exit 0. The same cells were run through the Python harness for comparison; the parity cases still run the
fake programs only.

At commits `2333043cde36fdca970d8843bcca825ca4e92239`, `c61e419c1ce3efd81edf4ecb1dbdd1a60a1755c8` and
`46e52f3bc731ce0fed03fb0af0cd7d46c25c507a` on Linux x86-64, the per-path locks (given and default outputs with
and without `--replace`, the output of one run as the input of the other, the same input through a symlink), the
FIFO input, the broken-link output and `compress --help` were checked only against `parity/fake_quietshrink.py` in
the parity cases; no installed program was run for these fixes, and the real script/ffmpeg checks above predate them.
