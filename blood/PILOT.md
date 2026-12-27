# Pilot: six harnesses (26-12-2026)

Lines are without blanks, comments, the interactive skin, tests and the generated spec. "ms" is the mean per command over the parity cases, process start included.

| Harness | Python | Blood | Cases / commands | ms, Python → Blood | Tried on the real thing |
|---|---|---|---|---|---|
| ollama | 732 | 170 | 11 / 71 | 80 → 7 | yes, with a small model; not embeddings, which that model lacks |
| obsidian | 676 | 167 | 11 / 85 | 71 → 6 | yes, on a test vault, also behind an MCP runtime |
| drawio | 1830 | 590 | 38 / 672 | 40 → 3 | files read and written by both; the app isn't installed, so no real export |
| openscreen | 2175 | 788 | 42 / 1385 | 69 → 24 | yes: ffmpeg renders, byte-identical |
| browser | 1627 | 522 | 53 / 1103 | 677 → 116, four at a time | **no**: only a stand-in for DOMShell |
| blender | 4066 | 1917 | 59 / 2195 | 38 → 3 | yes: Blender 5.3.1, same pixels |

Shared code: 2,222 lines in `kit`, 316 in `net` and `mcp`.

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

## Before going on
- `kit`: move the Python-like exceptions there (`adapters/openscreen/py.blood` and `adapters/blender/py.blood` overlap) and the error block every `main` repeats.
- Decide how uncaught errors look: blender keeps Python's "Traceback" heading, drawio and openscreen report clean errors.
- No binaries are published, signed or built in CI, and `cli-hub` doesn't know about these ports.
