# blender

## Different from Python on purpose

| Command | Python | Blood |
|---|---|---|
| `animation fps` | answers that the speed changed but doesn't save it | saves it |
| generated scripts, text from the scene | pasted raw: a name such as `O'Brien` breaks the script | quoted when it has quotes, backslashes or line breaks, or isn't a number Python's `float()` reads; text that reads as a number (including Unicode digits and Unicode spaces) is written as Python does, a syntax error Blender refuses, not code execution |
| auto-save after a command whose output write fails | prints first; if stdout is full or the pipe is closed it exits without saving the edit | saves first and then prints, so the edit is kept; a failed save is warned about on stderr after the output |
| generated scripts, object with only material keyframes | an empty `if` block, a syntax error | `pass` |
| several unknown modifier parameters | listed in an order that changes on every run | listed as given |
| live session files | written in place, without a lock: a poller's heartbeat can undo a command | replaced whole, under a lock |
| background poller | started as `python -m ...` when the program isn't on PATH | starts itself |
| `preview live stop` | signals the saved process id, even when a different process has that number by then | uses the four states of `kit.process_state` (see `README.md`): the marker is `process_start` + `process_start_pid` (`/proc/<pid>/stat` field 22 on Linux, `ps -o lstart=` with `TZ=UTC0 LC_ALL=C` elsewhere). Only `Ours` is signalled and shown as `running:true`. `Ours` requires an alive pid whose full command line ends argument by argument in `preview live monitor --session-dir <this session folder>` (read again right before the signal), with or without its own marker: a valid marker copied with the session folder points at another session's poller and doesn't count as `Ours`; this also covers the poller of Python and of an older Blood binary. On Linux the command line is read from `/proc/<pid>/cmdline` (NUL-separated) and compared argument by argument, whatever characters the folder has; the options must be exact and the session folder is resolved on both sides (links, `.`, `..`, trailing slash; a relative argument against `/proc/<pid>/cwd`), falling back to the exact text when either can't be resolved (a deleted folder). On macOS `ps` joins the arguments with spaces and prints them through `strvis(VIS_TAB|VIS_NL|VIS_NOSLASH)`; it is asked for a UTF-8 locale (`en_US.UTF-8`), and the trailing text is matched against the raw folder and against the escaped forms (`M-C`, `\011`, `\012`, and the short `\t`/`\n`), resolving an absolute folder on both sides too. A folder that begins or ends with a space, or whose escaped text is itself another existing folder that resolves elsewhere, can't be told apart and gets no signal; the working folder of the process isn't in `ps`, so a relative folder there is only matched by its exact text, and a folder with a space is matched as trailing text rather than as separate arguments. `Unmarked` is alive without an own marker whose command line can't be read or checked (on Linux it can't be read) and not a poller of this session: busy for `live start`, not signalled, `stop` returns `terminated:false` plus a `warning`. `Reused` (our marker for the pid, or on Linux a readable command line that proves the pid now belongs to another program, or another start or a command line that doesn't name this session, as with a copied session folder) and `Dead` are nothing: `live start` launches a new one, `stop` doesn't warn and a foreign process is never signalled. The poller's heartbeat writes its own `pid`, `process_start` and `process_start_pid` together, including when it is a child of a non-`exec` wrapper. A poller that finishes after a stop won't publish or turn the session active again. Python's live session code copies the `poller` dict, so it preserves the marker keys when it changes `pid`; the old marker then counts as unmarked and the command line identifies the Python poller as `Ours` |
| two captures in the same second | the second one fails because its folder already exists | gets its own folder, with `_2`, `_3`... |
| an error the harness doesn't know (a bug) | Python's traceback on stderr, also with `--json` | **still** `Traceback (most recent call last):` and the class on stderr, even with `--json`: kept on purpose, see below |
| a trajectory that isn't valid JSON (syntax or UTF-8) | `status`, `stop`, `start` and `push` fail with `JSONDecodeError`/`UnicodeDecodeError` and leave the poller running | `status` and `stop` respond and stop (a broken trajectory counts as empty there); `start` and `push` fail with the same class and leave the file |
| a trajectory whose top level is a truthy non-object (e.g. `true`, `"x"`, `[1]`, `5`) | `status` and `stop` fail with Python's `AttributeError`; `start`/`push` too | `status` and `stop` respond and stop (broken trajectory ignored there); `start`/`push` fail with `AttributeError` like Python |
| a trajectory with `steps` that isn't a list | `status`, `stop`, `push` fail with `TypeError` or `AttributeError`; `start` with a dict or string rewrites the steps as keys/letters | `status`/`stop` respond (summary omitted); `start` and `push` fail with the same class and leave the file |
| a trajectory whose `steps` is a list of items that aren't objects (e.g. `[1,2]`) | `status`, `stop` and `push` fail with `AttributeError` (`'int' object has no attribute 'get'`); `start` appends the next step and succeeds | `status` and `stop` respond (summary omitted); `push` fails with `AttributeError` like Python and leaves the file; `start` appends the next step and succeeds |
| `preview latest` with two bundles in the same second and different keys | `sorted(rglob)` orders the names lexicographically | equal ordering for different keys; `_10` sorts after `_9` for the same key, which Python's lexicographic order gets wrong |

Session files, trajectories, bundle manifests and summaries, and poller logs the harness owns are read without following a final link: a direct, chained or broken link counts as absent. On write they are replaced whole and a final link becomes an own file, leaving its target untouched. The project folder, `.cli-anything`, `previews`, `--root-dir` and the session folder may be links or lie behind one; preview searches don't descend into a subfolder that is a link.

A `trajectory.json` without read permission counts as empty in `preview live status` and `preview live stop`: `status` responds and `stop` stops the session. In `preview latest`, a `--root-dir` that is a symlink loop reports `No Blender preview bundle found`.

## Numbers read from files and options

Number parsing (`kit.parse_int`/`kit.parse_float`) follows Python's `int()`/`float()` for values from a scene file or an option too, not only for Click options: Unicode decimal digits and Unicode White_Space count. So `render script` with location `["١", "1\u2028", " 2 "]` writes `(١, 1 ,  2 )` as Python does (a syntax error in the generated script, never code run: only digits, spaces, underscores and the float words `inf`, `nan` and `Infinity` pass; Python writes those words raw too and they give a `NameError` in Blender); other text that isn't a number is quoted by Blood (Python pastes it raw).

## Why this one keeps the `Traceback` heading

The common startup of `kit` gives every harness a clean error (`Error: ...` on stderr, or JSON under `--json`),
and an unknown class as `Unexpected error: ...`. Blender keeps the `Traceback (most recent call last):` heading
for classes it doesn't know (`Error`, `TypeError`, `KeyError`, `OverflowError`...), also when `--json` is given,
because they are the bugs of Python's own code, and the harness has never reported them any other way: a script
that reads the traceback would notice. It costs one flag in `kit.Naming` (`traceback: true`); the classes it does
know (`file_not_found`, `file_exists`, `ValueError`, `IndexError`, `RuntimeError`, `JSONDecodeError`,
`UnicodeDecodeError`) are reported by the common envelope like the rest.

### Error names

- JSON flag: `use_json`.
- In JSON: `file_not_found`, `file_exists`, `ValueError` (also `EntitiesForbidden`...), `IndexError`, `RuntimeError`,
  `JSONDecodeError`, `UnicodeDecodeError`.
- Unknown class in Blood: `Traceback (most recent call last):` and the class on stderr, also with `--json`.
- In Python: the same.

## Defects kept for compatibility

- `render execute` only writes a script; `preview capture` renders.
- Material keyframes never reach the script. Frame 0 renders the current frame. Two material names that differ in punctuation share a variable.
- `session undo` and `redo` do nothing between commands.
- `preview live stop` signals the poller's pid only; a render it already launched is its child and finishes on its own, as in Python and the base branch.

## Tried on the real thing

Blender 5.3.1: `parity/blender_real.py`, same pixels.

Python's harness wrote a live session in poll mode: Blood's `preview live status` reported `running: true` and `preview live stop` terminated its poller without a warning, matching its command line; a Blood `live start` on that project didn't spawn a second poller. Python's `preview live push` rewrote a Blood session and kept `process_start`, so Blood still saw the poller as its own. With a `#!/bin/sh` wrapper using `exec`, with a non-`exec` wrapper that runs the binary as a child, and with a pip-style entry point on PATH, repeated `preview live start --mode poll --source-poll-ms 250` left one poller, and `preview live stop` terminated it. With the non-`exec` wrapper and a four-second render, a `stop` during the render stayed stopped and the poller was gone after the render; a Python-started poller stopped during a slow render also stayed stopped and left no process in folders with a space, two spaces, a line break, quotes and non-ASCII letters, both in `--root-dir` and in the project path, and a poller-like process for a folder that starts or ends the same was not signalled. A reused pid with a stale start marker whose command line names the session is also seen as its poller and stopped. With the session folder reached through a link (in the project folder, in `.cli-anything`, in `<root-dir>/blender` and in `<root-dir>/blender/live`), addressed plain, relative, with `..` or with a trailing slash, a Python poller in a slow render and an unmarked poller are both seen as `running:true`, stopped (`terminated:true`), the session stays stopped and no process is left; a poller of another session reached the same way is never signalled. These are in `parity/blender_live_cross.py` and `parity/blender_trajectory_cross.py`, which `verify.sh` runs for Blender. macOS could not be tried here: the escaped `ps` forms are covered by the pure table in `kit/background_tests.blood`, which runs on Linux too, and the macOS branches of `is_poller_for` and the cross scripts were checked only by reading their code. The trajectory script compares `status`, `stop`, `start` and `push` against the real Python harness on broken, empty, `null`, `[]`, `0`, `""`, `true`, strings, lists, numbers and valid trajectories; the differences table above is what it reports. `blender_live_cross.py` runs a fixed sample of 12 of the 216 three-step Python/Blender turn sequences (`start`, `stop`, `status`) in `verify.sh`; run all of them by hand with `tools/py.sh python parity/blender_live_cross.py --all-turns` (69 green in 2 min 20 s on a free machine). Under very heavy load, one run beside another `verify.sh` failed a (Blood `start`, Python `stop`, Blood `status`) sequence with `session not stopped after last stop`; 20+20 direct retries on `HEAD` and on `blood` did not reproduce it, so a mix of Python `stop` and the Blood poller heartbeat can still fail when the machine is very loaded.
