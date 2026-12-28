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
| `preview live stop` | signals the saved process id, even when a different process has that number by then | signals only when the pid still has the process start time saved at launch (`process_start`, field 22 of `/proc/<pid>/stat` or `ps -o lstart=`); a foreign process is left alone, and `running` is false. A session without `process_start` (like one written by the Python harness) is not taken as ours: `running` is false and `stop` doesn't signal it. Python's live session code copies the `poller` dict, so it preserves `process_start` when it rewrites session.json |
| two captures in the same second | the second one fails because its folder already exists | gets its own folder, with `_2`, `_3`... |
| an error the harness doesn't know (a bug) | Python's traceback on stderr, also with `--json` | **still** `Traceback (most recent call last):` and the class on stderr, even with `--json`: kept on purpose, see below |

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

## Defects kept for compatibility

- `render execute` only writes a script; `preview capture` renders.
- Material keyframes never reach the script. Frame 0 renders the current frame. Two material names that differ in punctuation share a variable.
- `session undo` and `redo` do nothing between commands.

## Tried on the real thing

Blender 5.3.1: `parity/blender_real.py`, same pixels.

Python's harness wrote a live session in poll mode: Blood's `preview live status` reported `running: false` and `preview live stop` returned `terminated: false` without signalling its poller. Python's `preview live push` rewrote a Blood session and kept `process_start`, so Blood still saw the poller as its own. With a `#!/bin/sh` wrapper using `exec` and with a pip-style `#!/usr/bin/python3` entry point on PATH, four `preview live start --mode poll --source-poll-ms 250` left one poller, and `preview live stop` terminated it.
