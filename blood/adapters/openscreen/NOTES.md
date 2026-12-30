# openscreen

## Different from Python on purpose

| Command | Python | Blood |
|---|---|---|
| `--project` that can't be opened | crashes with a traceback | reports the error like any other command, also as JSON |
| `trim remove`, `annotation remove`, `project set-video` with `-s` | say it's done and don't save | save |
| `export render`, `preview capture` that fail | leave their temporary clips behind | remove them |
| two captures in the same second | the second one fails because its folder already exists | gets its own folder, with `_2`, `_3`... |
| a trajectory whose `steps` is a dict or string | `preview capture` appends the step to the keys or letters and rewrites the file | fails with `AttributeError` and leaves the file |
| `preview latest` with two bundles in the same second and different keys | `sorted(rglob)` orders the names lexicographically | equal ordering for different keys; `_10` sorts after `_9` for the same key, which Python's lexicographic order gets wrong |
| rendering a region with negative or infinite speed | never ends and takes all the memory | refuses the speed |
| a crop or zoom coordinate past ±10^15 pixels | `int()` of the float, unbounded | stops at ±10^15 pixels, so sums can't overflow |
| plain output with stdout on a closed pipe | prints `Unexpected error: [Errno 32] Broken pipe` and exits 120 | exits 1 (Click's EPIPE code), writing nothing |

Trajectories, bundle files and session records the harness owns are read without following a final link: a direct, chained or broken link counts as absent. On write they are replaced whole and a final link becomes an own file, leaving its target untouched. The project folder, `.cli-anything`, `previews`, `--root-dir` and a session folder may be links or lie behind one; preview searches don't descend into a subfolder that is a link.

### Error names

- JSON flag: `json_mode`.
- In JSON: `file_not_found`, `validation`, `runtime`.
- Unknown class in Blood: `unexpected`.
- In Python: `Unexpected error: ...`.

## Defects kept for compatibility

- Annotations, quality, gradients, blur, shadow and rounded corners are ignored when rendering; GIF export fails.
- If everything is trimmed, the export is the whole video.
- `session undo` and `redo` do nothing between commands.

## Tried on the real thing

ffmpeg renders, byte-identical to Python's.
