# Pilot: the harnesses

Counts of lines, cases and milliseconds change with every change, so this page keeps only how each harness was tried.

| Harness | Tried on the real thing |
|---|---|
| ollama | yes, with a small model; not embeddings, which that model lacks |
| obsidian | yes, on a test vault, also behind an MCP runtime |
| drawio | files read and written by both; the app isn't installed, so no real export |
| openscreen | yes: ffmpeg renders, byte-identical |
| browser | **no**: only a stand-in for DOMShell |
| blender | yes: Blender 5.3.1, same pixels |

## What it taught
- The generated spec is what makes this scale: no parameter, help text or usage error was written by hand.
- Real applications found what stand-ins could not: Obsidian creates an empty note when asked to open one with `#` in its name.
- A faithful port keeps defects. Each `NOTES.md` lists the ones fixed and the ones kept; the most limiting are below.

## Defects kept, worth fixing next
- drawio: compressed pages, which the app often writes, can't be read. Removing an unknown shape still deletes its connectors.
- browser: each one-shot command uses its own tab group, so `page open` then `fs ls` see different tabs. Page text reaches the agent unfiltered. Private networks are allowed by default, and the option that blocks them has gaps.
- openscreen: annotations, quality, gradients, blur and corners are ignored when rendering; GIF export fails.
- blender: material keyframes never reach the script.
- drawio, openscreen, blender: undo and redo do nothing between commands.

## Done since the first pilot
- Python's exceptions over values from files live in `kit/py.blood`; `adapters/openscreen/py.blood` and `adapters/blender/py.blood` are gone.
- Every `main` shares `kit.start` (`kit/start.blood`): parsing, `--help`, `--describe`, the error envelope and the exit code. What each harness calls its errors is a `kit.Naming` (`blood/README.md` lists them).
- Uncaught errors: blender keeps Python's `Traceback (most recent call last):` heading for classes it doesn't know (`adapters/blender/NOTES.md`); ollama, obsidian and browser name every class (`Error: ...`, or its own name in JSON); drawio and openscreen say `Unexpected error: ...` or `unexpected` for classes they don't know (`blood/README.md`).
- `kit.pixels` clamps coordinates at ±10^15 pixels; the Python harnesses' `int()` doesn't (openscreen's `NOTES.md`).
- `net/` grew: streaming lines and downloads, cookies, redirects, multipart, auth, charset text, over `pkg/http`; `parity/net_parity.py` compares its scenarios with Python's `requests`.

## Before going on
- No binaries are published, signed or built in CI, and `cli-hub` doesn't know about these ports.
