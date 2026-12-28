# Pilot: six harnesses (updated after the kit and net merges)

Lines are without blanks, comments, the interactive skin, tests and the generated spec. "ms" is the mean per command over the parity cases, process start included; they move a little from run to run.

| Harness | Python | Blood | Cases / commands | ms, Python → Blood | Tried on the real thing |
|---|---|---|---|---|---|
| ollama | 732 | 208 | 13 / 93 | 131 → 2 | yes, with a small model; not embeddings, which that model lacks |
| obsidian | 676 | 168 | 11 / 85 | 127 → 1 | yes, on a test vault, also behind an MCP runtime |
| drawio | 1830 | 590 | 38 / 672 | 62 → 1 | files read and written by both; the app isn't installed, so no real export |
| openscreen | 2175 | 671 | 45 / 1429 | 143 → 71 | yes: ffmpeg renders, byte-identical |
| browser | 1627 | 517 | 53 / 1103 | 1150 → 79 | **no**: only a stand-in for DOMShell |
| blender | 4066 | 1810 | 59 / 2195 | 90 → 1 | yes: Blender 5.3.1, same pixels |

Shared code: 2,915 lines in `kit`, 1,810 in `net` and 183 in `mcp` (blank lines and comments left out, tests included; the counts move with each change).

## What it taught
- The generated spec is what makes this scale: no parameter, help text or usage error was written by hand.
- Real applications found what stand-ins could not: Obsidian creates an empty note when asked to open one with `#` in its name.
- A faithful port keeps defects. Each `NOTES.md` lists the ones fixed and the ones kept; the most limiting are below.

## Defects kept, worth fixing next
- drawio: compressed pages, which the app often writes, can't be read. Removing an unknown shape still deletes its connectors.
- browser: each one-shot command uses its own tab group, so `page open` then `fs ls` see different tabs. Page text reaches the agent unfiltered. Private networks are allowed by default, and the option that blocks them has gaps.
- openscreen: annotations, quality, gradients, blur and corners are ignored when rendering; GIF export fails.
- blender: `preview live stop` signals a saved process id without checking whose it is. Material keyframes never reach the script.
- drawio, openscreen, blender: undo and redo do nothing between commands.

## Done since the first pilot
- Python's exceptions over values from files live in `kit/py.blood`; `adapters/openscreen/py.blood` and `adapters/blender/py.blood` are gone.
- Every `main` shares `kit.start` (`kit/start.blood`): parsing, `--help`, `--describe`, the error envelope and the exit code. What each harness calls its errors is a `kit.Naming` (`blood/README.md` lists the six).
- Uncaught errors: blender keeps Python's `Traceback (most recent call last):` heading for classes it doesn't know (`adapters/blender/NOTES.md`); ollama, obsidian and browser name every class (`Error: ...`, or its own name in JSON); drawio and openscreen say `Unexpected error: ...` or `unexpected` for classes they don't know (`blood/README.md`).
- `kit.pixels` clamps coordinates at ±10^15 pixels; the Python harnesses' `int()` doesn't (openscreen's `NOTES.md`).
- `net/` grew: streaming lines and downloads, cookies, redirects, multipart, auth, charset text, over `pkg/http`; `parity/net_parity.py` compares 29 scenarios with Python's `requests`.

## Before going on
- No binaries are published, signed or built in CI, and `cli-hub` doesn't know about these ports.
