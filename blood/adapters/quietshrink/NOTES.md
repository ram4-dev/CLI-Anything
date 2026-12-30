# quietshrink

## Different from Python on purpose

| Command | Python | Blood |
|---|---|---|
| `--describe` as the only argument | usage error (`No such option: --describe`) | answers Blood's own description, like every adapter; `--describe` with another word is the same usage error |
| `compress` to an output that already exists (given, default `<input>_compressed.<ext>`, or `<input>.quietshrink.mov` with `--replace`) | — | refuses with `Error: Output file already exists: <path>. Use --overwrite to replace.` and exit 1, unless `--overwrite` is given; checked with `lstat`, so any entry counts, including a broken symlink, and `--replace` alone does not skip the check |
| `compress --replace` when `<input>.quietshrink_backup` exists | — | refuses with `Error: Backup file already exists: <path>. It may be the only copy of the original; remove it first or compress without --replace.` and exit 1, also with `--overwrite`; the backup is checked with `lstat`, so any entry counts |
| `compress --replace` when the output resolves to `<input>.quietshrink_backup` | — | refuses with `Error: Output file is the same as the backup file: <path>. Choose a different output path.` and exit 1, also with `--overwrite`, following a broken final symlink |
| `compress` to the input file itself | — | refuses always, also with `--replace` or `--overwrite`: `Error: Output file is the same as the input file: <path>. Choose a different output path.` |
| two `compress` runs at once | — | before the existing-file checks, each run takes a non-blocking `flock` on the input, real output and `<input>.quietshrink_backup` (paths resolved as the kernel does, following links before `..`, without expanding `~`, duplicates once) in one fixed folder per user, `/tmp/.cli-anything-quietshrink-locks-<euid>`, independent of `HOME` and `TMPDIR`. The folder is created mode 0700 and checked through the opened descriptor without following a final link: it must be a folder owned by the user with mode 0700; otherwise `compress` exits 1 before the guards or script with `Error: Lock folder cannot be used: <dir>. It must be a folder you own with mode 0700, not a link; remove it or fix its ownership and mode.`, or, if it cannot be created, `Error: Cannot keep compress locks in <dir>: <reason>. It must be a folder you own with mode 0700, not a link; create it as your user with mode 0700 or remove the entry.` It never falls back to another folder and never runs without locks; `HOME` and `TMPDIR` absent, empty, relative, missing or read-only do not change the folder or stop `compress`. The directory mutex is a non-blocking `flock` on the opened folder, retried for at most 0.5 s, and exits 1 with `Error: Lock folder is busy: <dir>. Try again.` An existing lock file that fails the check exits 1 with `Error: Lock file cannot be used: <path>. It must be a regular file you own with mode 0600, not a link.` The lock descriptors are made inheritable across `exec`, so the script and `ffmpeg` keep the locks held while they write, even if the wrapper is killed with SIGKILL or leaves on Ctrl-C; the wrapper closes and unlinks its lock files only when no other holder has them, and a later run unlinks stale `.lock` files it can lock while holding the directory mutex. A second run colliding on any path exits 1 with `Error: Another compress is running on the <input|output|backup> file: <path>. Wait for it to finish and try again.` An empty output path is never created for locking |
| `compress` with an input or output path starting with `-` | — | the bash script receives the path as `./<path>` so it is a positional path and never an option; the guards and the same-file check use the input as given and compute the output from the same `./<path>` the script receives (so `-screen`'s default output is `_compressed./-screen.mov`), and the client still needs `--` before it when Click would take it as an option |
| `compress --overwrite` | `No such option: --overwrite`, exit 2 | accepted for an existing output; handled by the wrapper and never passed to the bash script. `compress --help` lists `  --overwrite                     Overwrite an existing output file` between `--replace` and `--json` (the `[OPTIONS]` usage line is unchanged); the exact difference is checked in `ACCEPTED`. It also appears in `--describe` and in the error message |
| an input that is a FIFO | passed to the bash script | the wrapper never opens the input to lock it, so it does not block; the FIFO reaches the script as in Python |
| `probe`'s ffprobe child | `argv[0]` is the bare `"ffprobe"` | `argv[0]` is the path found on PATH; a script sees the same resolved `$0` on both sides (the kernel passes the script path) and ffprobe doesn't print a binary's `argv[0]` |

`compress` and `doctor` pass the path found by `which` on both sides, so their children get the same `argv[0]`.

The output, backup and same-file guards and the per-path locks cover another `compress` run; they do not cover an unrelated program creating the output or backup path while the script is running. The compress locks cover concurrent `compress` runs of the same user on the same machine that share `/tmp`: every run of that user uses the same folder regardless of `HOME`, `TMPDIR` or working folder. They do not cover another user (each user has its own folder by euid), a service or container with a private `/tmp` or mount namespace, or a program other than `compress` writing the same paths. Another local user who creates that fixed folder first can make `compress` refuse; it cannot make it run without locks or write into the entry. If someone removes the folder while a run uses it, a second run on the same video can start. The folder's own mutex is waited for 0.5 s: with about 100 or more `compress` starting at once some exit 1 with `Lock folder is busy`. With a umask that removes the owner's write or search bits (0277, 0377) the new folder is refused.

### Error names

- JSON flag: `--json` on each subcommand (there is no root option). `kit.start` looks for `json_mode` on the root,
  where it is absent, so an uncaught exception prints Python's crash form on stderr and exits 1, also with `--json`.
- In JSON: `--json` changes only what `emit` prints (the answer dict or `presets`). Failures are either the
  harness's own dicts (`compression_failed`, `invalid_output`, `probe_failed`, `ffprobe not found`) or an uncaught
  exception's traceback on stderr, never a JSON envelope.
- ClickException from `find_bash_cli`: `Error: quietshrink bash CLI not found on $PATH. ...` on stderr, exit 1,
  also with `--json`, as Click prints it in Python.
- Unknown class in Blood: `Traceback (most recent call last):` and the class on stderr, without Python's frames
  (`Naming { keep: ["ClickException", "FileExistsError"], traceback: true }`). The output guards and the lock
  folder/file checks raise `FileExistsError`, printed as `Error: <message>` on stderr with exit 1, also with `--json`.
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
- Every child stays in the wrapper's process group (`own_group: false`), as Python's `subprocess.run` does; in a
  terminal it is in the same foreground group, so a program that calls `tcsetattr` (ffmpeg) works instead of
  stopping on SIGTTOU.
- A signal that arrived ignored stays ignored, decided once before the child starts: SIGINT, SIGTERM and SIGHUP
  (`nohup`, a background command in a shell script). The wrapper watches SIGINT only when it was not ignored;
  TERM and HUP are left to the inherited disposition, so a non-ignored TERM or HUP ends the wrapper by that signal
  as Python does, without killing the child (a child in the same group also receives the group signal).
- On SIGINT the wrapper lets a child that caught SIGINT finish for up to 0.25 s, then sends SIGKILL to the direct
  child like `subprocess.run`, reaps it, closes its watcher and prints `\nAborted!\n` on stderr with exit 1. Its
  grandchildren (ffmpeg) are not killed separately; they keep the inherited compress lock descriptors until they
  exit, so a retry is refused while they write; lock files a still-running holder keeps are not unlinked, and the
  next run sweeps stale ones once they are free.
- If the wrapper itself is killed with SIGKILL neither it nor the child is stopped by it: the child keeps running
  and holds the inherited compress lock descriptors until it exits, and the next run sweeps the stale `.lock`
  files once it can lock them. A signal delivered before the watcher opens (a very short window before the child
  starts) uses the default disposition.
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

At commits `7b254afb078771f59bbadcad46a34c6066b0c5e4`, `74de71d3b64fbe1c5f72256f323e7f35b2271a55`,
`049979e799533b85093266183356f3a2b64de8f1`, `7c13b13b07f419c2186b6ca1aacd0b87dc2718b9` and
`b4e5a6074b85e77592e079f3a5340c70dd1f70f5` on Linux x86-64, the signal and lock changes of that time were checked
only against the fake programs in the parity cases, with a temporary `HOME` and `TMPDIR` (those checks describe the
old own-group behavior, replaced by the fixes below).

At commits `7016074` (code and parity cases), `421157b` (notes), and the parity test commits `f55c2d6`, `46ca4ae`, `487923b`, `357ab53` and `12d55ba` (signal case timing, load timeouts and dispositions) on Linux x86-64, the review fixes were
checked only against the fake programs in the parity cases, with a temporary `HOME` and `TMPDIR`: a pty where the
stand-in calls `tcsetattr`; `nohup`/SIGHUP ignored and a background/SIGINT ignored; SIGINT, SIGTERM and SIGHUP to
the wrapper and to its group with a retry with `--overwrite` refused while a child still wrote; SIGKILL to the
wrapper (the child kept writing and holding the locks, a retry was refused, and later runs swept the stale lock
files); lock folder location, mode, owner, symlink, a held directory mutex, a 0666 lock file, `HOME` unset, empty
and read-only falling back to a 0700 owner-checked folder in `TMPDIR`, and both `HOME` and `TMPDIR` unusable giving
the error; the leading-dash default output guard, `~` as a folder in lock keys, an output resolving to the backup,
portable liveness checks without `/proc` (run on Linux; macOS was not tried for these fixes) and signals only to
live tracked pids. No installed program was run for these fixes, and the real script/ffmpeg checks above predate
them. `blood/verify.sh quietshrink` with `heavy-turn --mem 2G` ended `ALL GREEN` plain and under `nohup` on the
final commit (full HEAD in the PR).

At commit `58067d540f59916f0a144e52d9a76611385a69e2` on Linux x86-64 (ffmpeg 8.0.1 with libx265), the fixed
lock folder replaced the HOME/TMPDIR fallback above. The real upstream bash `quietshrink` script
(`achiya-automation/quietshrink` at `61ec389`, behind an ffmpeg wrapper that lists `hevc_videotoolbox` and swaps
it for `libx265`) ran on a 12 s 640x360 clip. In three attempts of `compress --replace v.mov` with `HOME` while a
second `env -u HOME compress --replace v.mov` started mid-encoding, the second always exited 1 with
`Error: Another compress is running on the input file: ...` and the first exited 0 with a result whose ffprobe
streams were hevc and aac. In two attempts of Ctrl-C (SIGINT only to the wrapper) mid-compression, ffmpeg stayed
alive and an immediate `env -u HOME compress --replace --overwrite v.mov` exited 1 with the same busy message while
`v.mov` kept its original bytes. The parity cases still run the fake programs only.

At commit `5596a7232852bd5d6b1c4929907a4922626f58a9` on Linux x86-64, the parity cases passed with the lock test
binaries built from a temporary copy whose internal `LOCK_ROOT` constant points under the test temporary folder
(production code has no environment variable or option for it). The other `compress` cases run the built program, so
they create and remove lock files with unique names in the real `/tmp` lock folder of the user running them, and fail if
that folder can't be used. The signal and
lock parity cases were run 10 times with two CPU-bound processes of the test run alongside; `blood/verify.sh
quietshrink` with `heavy-turn --mem 2G` ended `ALL GREEN` plain and under `nohup` on the final commit (full HEAD
in the PR). No installed program was run for these parity checks.
