# obsidian

## Different from Python on purpose

| Command | Python | Blood |
|---|---|---|
| `note open` | overwrites the active note with the path | opens the note; fails when it doesn't exist or has `#` in its name, because Obsidian would create another one |
| paths with `#`, `?`, `%` | truncated: different notes can become one file | encoded |
| paths with `..` | reach other API routes, such as deleting the active note | refused |
| certificate | never checked | checked against `OBSIDIAN_CA_FILE` when set, else the system's store |
| plain output with stdout on a closed pipe | prints `Error: [Errno 32] Broken pipe` (its `except Exception`) and exits 120 | exits 1 (Click's EPIPE code), writing nothing |

### Error names

- JSON flag: `use_json`.
- In JSON: `RuntimeError` as `runtime_error`, the rest as they are.
- Unknown class in Blood: its own name, `Error: ...` on stderr.
- In Python: `except Exception` names every class (`type(e).__name__`), `Error: ...` on stderr.

## Defects kept for compatibility

- `note active` gives the content of the active note, not its path.

## Tried on the real thing

Obsidian 1.13.4 with the Local REST API plugin 5.5.2, on a test vault: every command.
