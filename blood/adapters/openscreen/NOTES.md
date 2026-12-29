# openscreen

## Different from Python on purpose

| Command | Python | Blood |
|---|---|---|
| `--project` that can't be opened | crashes with a traceback | reports the error like any other command, also as JSON |
| `trim remove`, `annotation remove`, `project set-video` with `-s` | say it's done and don't save | save |
| `export render`, `preview capture` that fail | leave their temporary clips behind | remove them |
| two captures in the same second | the second one fails because its folder already exists | gets its own folder, with `_2`, `_3`... |
| a trajectory whose top level isn't a JSON object | crashes with Python's `AttributeError` traceback | reports `ValueError: trajectory must be a JSON object` through the common envelope |
| a trajectory with `steps` that isn't a list | fails with `TypeError` or `AttributeError` and leaves the file | fails with the same class and leaves the file; the message is the kit's |
| `preview latest` with two bundles in the same second and different keys | `sorted(rglob)` orders the names lexicographically | equal ordering for different keys; `_10` sorts after `_9` for the same key, which Python's lexicographic order gets wrong |
| rendering a region with negative or infinite speed | never ends and takes all the memory | refuses the speed |
| a crop or zoom coordinate past ±10^15 pixels | `int()` of the float, unbounded | stops at ±10^15 pixels, so sums can't overflow |
| plain output with stdout on a closed pipe | prints `Unexpected error: [Errno 32] Broken pipe` and exits 120 | exits 1 (Click's EPIPE code), writing nothing |

## Defects kept for compatibility

- Annotations, quality, gradients, blur, shadow and rounded corners are ignored when rendering; GIF export fails.
- If everything is trimmed, the export is the whole video.
- `session undo` and `redo` do nothing between commands.

## Tried on the real thing

ffmpeg renders, byte-identical to Python's.
