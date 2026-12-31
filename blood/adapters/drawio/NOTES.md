# drawio

## Different from Python on purpose

| Command | Python | Blood |
|---|---|---|
| `--project` with a missing or broken file | traceback, nothing on stdout with `--json` | the harness's own error, also as JSON |
| `session list` | one damaged record makes it fail | skips that record |
| `export render` without the app | replaces any `.drawio` with the output's name, even another diagram | refuses without `--overwrite` |
| `export render`, app file without `#!` that isn't a binary | `Exec format error` | on macOS, `OSError` `Exec format error` before running it, as Python; on Linux the system hands it to `sh`: it may run, or fail with other words |
| files in encodings other than UTF-8, UTF-16, ASCII, Latin-1 | opens other single-byte ones | refuses them as unknown |
| order of words inside `<!ELEMENT>`, `<!ATTLIST>`, `<!NOTATION>` | checked | not checked |
| plain output with stdout on a closed pipe | prints `Unexpected error: [Errno 32] Broken pipe` and exits 120 | exits 1 (Click's EPIPE code), writing nothing |

### Error names

- JSON flag: `json_mode`.
- In JSON: `file_not_found`, `file_exists`, `ValueError` (also `EntitiesForbidden`, `JSONDecodeError`...),
  `IndexError`, `RuntimeError`.
- Unknown class in Blood: `unexpected`.
- In Python: `Unexpected error: ...`.

## Defects kept for compatibility

- Compressed pages, which the app often writes, can't be read or edited.
- Removing a shape that isn't there fails, but still deletes the connectors that name it and saves.
- `session undo` and `redo` do nothing between commands: the history is only in memory.

## Tried on the real thing

Files only, read and written by both versions. The desktop app was not installed, so no real export.

On macOS arm64, `blood/verify.sh drawio` passed at commit `5409100b32cfba477fa98d77ee0b24ce2941b3ac` with two tests of the shared `kit/background_tests.blood` that fail on macOS skipped by hand in the working copy (not committed; tracked in [#95](https://github.com/ram4-dev/CLI-Anything/issues/95)): 39 cases, 674
commands, io checks and the fake app files, including a `#!/bin/sh` wrapper that exits 126 saying `cannot
execute binary file`, which matches Python's export failure instead of becoming `Exec format error`.

On macOS only, by reading the code and not tested: a Mach-O executable without read permission, or a `MAC_APP` that is not executable, gives Blood `Exec format error` where Python gives another error.
