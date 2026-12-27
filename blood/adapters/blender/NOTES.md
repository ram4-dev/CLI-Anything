# blender

## Different from Python on purpose

| Command | Python | Blood |
|---|---|---|
| `animation fps` | answers that the speed changed but doesn't save it | saves it |
| generated scripts, text from the scene | pasted raw: a name such as `O'Brien` breaks the script | quoted when it has quotes, backslashes or line breaks, or isn't the number expected |
| generated scripts, object with only material keyframes | an empty `if` block, a syntax error | `pass` |
| several unknown modifier parameters | listed in an order that changes on every run | listed as given |
| live session files | written in place, without a lock: a poller's heartbeat can undo a command | replaced whole, under a lock |
| background poller | started as `python -m ...` when the program isn't on PATH | starts itself |

## Defects kept for compatibility

- `render execute` only writes a script; `preview capture` renders.
- `preview live stop` signals the saved process id without checking whose it is.
- Material keyframes never reach the script. Frame 0 renders the current frame. Two material names that differ in punctuation share a variable.
- Two captures within the same second collide.
- `session undo` and `redo` do nothing between commands.

## Tried on the real thing

Blender 5.3.1: `parity/blender_real.py`, same pixels.
