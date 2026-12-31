# notebooklm

## Different from Python on purpose

| Command | Python | Blood |
|---|---|---|
| no arguments or `repl` | prints the placeholder banner (two lines, exit 0) | refuses like every port (`kit.no_repl`, exit 2); there is no `repl` command (the generated spec drops it); accepted in parity |
| `--describe` | exit 2, `No such option: --describe` | answers Blood's own description, like every adapter; accepted in parity |
| `HOME` unset, relative or not UTF-8 | uses the system user's home, the relative path, or surrogates decoded from the bytes | refuses with `RuntimeError` before opening the session, so the session never goes to a folder the person didn't name; accepted in parity |

Shared kit differences seen through this adapter, not touched here: `kit.which` searches only the folders `PATH` names
and has no `CS_PATH` fallback when `PATH` is unset; a file executable only by others is accepted by `kit.which` and then fails as `PermissionError`, where Python
says the command is not found; `kit.which` does not find `notebooklm` in a `PATH` folder whose name is not UTF-8, where Python finds and runs it; a lone surrogate in the program's `--json` output is printed as `\ufffd`; a `--json`
answer with an integer of 5000 digits or 3000 nested levels is printed, where Python's json gives `ValueError` or
`RecursionError`; an integer of 5001 digits in `session.json` is read by Blood and, with a root `--notebook`, the file is rewritten preserving it, where Python's json raises `ValueError` and does not touch the file; a JSON document nested about 100,000 levels deep (`session.json` or the program's `--json` output)
crashes the process with SIGSEGV in `kit.loads`, where Python raises `RecursionError`; saving a session with about
1000 or more nested levels in a key other than `active_notebook` writes the file in Blood, where Python's
`json.dumps(indent=2)` raises `RecursionError`; saving a session through `kit.save_project` replaces the file, so a hard link to `session.json` is broken and the other name keeps the old content, where Python writes in place.
Raw non-UTF-8 bytes given as arguments, as a subcommand `--notebook` value and as a root `--notebook` value do reach
the wrapped program unchanged, including after `--` and with options interspersed; the byte positions come from the
same walk as the parser and are checked against what `kit` read before sending. A root `--notebook` value is saved in
`session.json` with Python's `\udcXX` escapes and read back the same way; lone surrogates in other keys are preserved
when the session is saved unless the file also contains characters in each of the placeholder blocks `U+E000`,
`U+E800`, `U+F000` and `U+F800`..`U+FFFF` (then they are saved as `\ufffd`). Other lone surrogates in
`active_notebook` fail with Python's `UnicodeEncodeError` before anything is sent; when two or more surrogates are next
to each other, the port names only the first (`character '\ud800' in position 0`) where Python gives the range
(`characters in position 0-1`).

### Error names

- JSON flag: `--json` (root option `use_json`).
- In JSON: `handle_error` catches every exception of a command and prints `{"error": str(exc), "type": type(exc).__name__}`
  on stdout, exit 1; Blood uses `kit.Naming { keep_all: true }`, so each class keeps its own name.
- On stderr (no `--json`): `Error: <message>` for every caught exception.
- Unknown class in Blood: none (all classes are reported by name, like Python's `type(exc).__name__`).
- In Python: the same for command errors. A failure in the root callback (for example saving the session for root
  `--notebook`) is uncaught: Python prints a traceback; Blood prints `Traceback (most recent call last):` and the class
  and message on stderr, without Python's frames (same last line and exit 1).

## Environment, temp file and Ctrl-C

- The session path is `Path.home() / ".cli-anything-notebooklm" / "session.json"`: `HOME` is read as bytes and an
  empty `HOME` becomes `/`, as in Python. Without `HOME`, `std.sys.home_dir()` gives no directory here, so Blood fails
  with a clear `RuntimeError`; a relative or non-UTF-8 `HOME` fails the same way. It never reads or writes
  `./.cli-anything-notebooklm/session.json`; parity cases `HOME empty is root, not the current folder`, `HOME unset
  does not read or write the current folder`, `HOME relative does not read or write the current folder` and `HOME not
  UTF-8 does not read or write the current folder` plant a session in the current folder and check it is untouched.
- The child is launched through `RawCommand` with `env = .Some(std.sys.Env.snapshot())`, inside the adapter.
  Non-UTF-8 environment values and names reach the program byte for byte (parity case `stdin and environment`). When
  every argument is valid UTF-8 the values `kit` read are used; only with non-UTF-8 arguments are they restored from
  `std.os.args_bytes()`, at positions the same walk as the parser finds, and checked against `kit`'s value before
  sending (parity cases `raw arguments reach the program`, `raw bytes with dashes and interspersed options` and
  `dashes, interspersed options and command-like values`).
- Creating the session folder from two processes at once can fail; that race is in shared `kit` and depends on the fix tracked in #4 (not touched here).
- Any argument containing a NUL byte fails before the program is launched with Python's `ValueError` (`embedded null
  byte`) (parity case `session active notebook with a NUL byte`).
- The wrapper looks for `notebooklm` only in the folders `PATH` names (`kit.which`). A file that can't be executed
  (empty, bad format), a missing interpreter and a permissions refusal are reported with Python's class and words
  (parity case `program missing or not runnable`). It never runs a program installed on the machine or uses the
  person's HOME in its tests.
- stdout is a pipe and stderr goes to a temp file created `0600` with `O_EXCL` in `TMPDIR` (falling back to `/tmp`),
  unlinked as soon as the child starts and read through the parent's descriptor. SIGTERM/SIGHUP leave no
  `cli-anything-notebooklm-*.err` file (parity case `terminate and hangup leave no stderr temp file`).
- As `subprocess.run(capture_output=True, text=True)`, the child inherits stdin, stdout is waited to EOF (a background
  process holding it open is awaited), and both streams are decoded as UTF-8 after stdout first; a cut or invalid
  byte is the command's `UnicodeDecodeError` with Python's words (parity case `broken output encoding`).
- stderr goes to a temp file read after the child exits, not a pipe, so a background process that leaves only stderr
  open is not awaited and text it writes late is not included in the error (only a background process holding stdout
  open is covered, by parity case `slow, big, closed stdout and signal exit`).
- Ctrl-C: a watcher on SIGINT gives the child 0.25 s to exit, as Python's `subprocess.communicate` does on
  KeyboardInterrupt, then kills it and prints `\nAborted!\n` on stderr with exit 1; if SIGINT was already ignored
  when the wrapper started, it isn't watched and the child inherits the ignore (parity cases `ctrl-c aborts and kills
  the program`, `ctrl-c ignored at startup is not watched`, `ctrl-c with raw arguments`, `ctrl-c after stdout
  closes`). The case sends SIGINT to the whole process group, like a terminal. Printing a successful outcome also runs
  under the watcher, so Ctrl-C while writing a large output prints `\nAborted!\n` and exits 1 (parity case
  `ctrl-c while printing a large output to a slow reader`); terminal codes are stripped once, as `click.echo` does.
  Reading and saving `session.json` also run under the watcher: Ctrl-C while reading, including a blocked FIFO,
  prints `\nAborted!\n` and exits 1 (parity case `ctrl-c while reading session.json`); Ctrl-C while saving after the
  write started finishes the save, then prints `\nAborted!\n` and exits 1, while a signal before the save leaves the
  file untouched (parity case `ctrl-c while saving session.json finishes the save`).

## Defects kept for compatibility

- The wrapper never invents output: every upstream failure is `RuntimeError(sanitize_error(stderr or stdout))`, exit 1,
  and the message is not stripped (trailing newlines stay). On success stderr is dropped and stdout is stripped.
- `sanitize_error` copies the three Python regexes exactly, including the Windows pattern that only matches doubled
  backslashes, then replaces every remaining `storage_state.json`.
- `--json` for a command that doesn't support it (auth login, notebook summary) fails with
  `JSON output is not supported for command: ...` before looking for `notebooklm`; the session is still opened for
  notebook summary because `resolve_notebook_id` is evaluated first.
- A session file that holds valid JSON which is not an object crashes with `AttributeError` (command) or
  `TypeError` (root `--notebook`), as in Python; broken JSON silently falls back to `{"active_notebook": null}`.
- No timeout on the wrapped program: if it never exits, both versions wait forever.
- The session path trims only trailing slashes from `HOME`: repeated slashes and `.` segments stay, so a failure
  names `'/proc//nope'` or `'/proc/./nope'` where Python collapses them to `'/proc/nope'`.
- The supported-JSON list, `-n` before `--json`, the command word order and the session file format (`indent=2`,
  `ensure_ascii=True`, no trailing newline) are the Python harness's.

## Tried on the real thing

At commit `6b910b2`, `notebooklm-py` 0.8.7 was installed in a temporary venv with its own `HOME` and nothing fetched or logged in:
`auth check`, `--json auth check`, `--json auth status`, `source list` and `chat history` gave byte-identical
stdout, stderr, exit code (1, unauthenticated) and files with the Python wrapper, including the sanitized storage
path in the error and JSON error envelope. Nothing that needs a Google session or network (login, notebooks,
sources, chat, artifacts, sharing) was tried on the real CLI; those are covered against `parity/fake_notebooklm.py`
(all commands, environment bytes, raw arguments, stdin, signals, Ctrl-C, invalid output). The `HOME` and session JSON
fixes from review were checked against `parity/fake_notebooklm.py` and the parity cases only, not again on the real CLI.
No real NotebookLM account, key or profile was touched.

On macOS arm64, `blood/verify.sh notebooklm` passed at commit `5409100b32cfba477fa98d77ee0b24ce2941b3ac` with two tests of the shared `kit/background_tests.blood` that fail on macOS skipped by hand in the working copy (not committed; tracked in [#95](https://github.com/ram4-dev/CLI-Anything/issues/95)): parity
and io checks, including an empty executable `notebooklm` refused before spawning with Python's `OSError` `Exec
format error`.
