# obs-studio

## Different from Python on purpose

| Command | Python | Blood |
|---|---|---|
| `project new -o` at an existing regular file or a link to one | overwrites it | refuses with `FileExistsError: Output already exists: <path>` and leaves it untouched |
| `project save <path>` at an existing regular file that is not the project's own file (another path or a link to one) | overwrites it | refuses with `FileExistsError: Output already exists: <path>` and leaves it untouched; saving the project's own file, directly or through another path or link, still works |
| no subcommand or `repl` | interactive mode | refuses with `kit.no_repl` (exit 2) |
| plain output with stdout on a closed pipe, or saving and printing with the write failing | Click's exit code | kit's write-error code |

The overwrite refusals are checked by parity case `read-only and overwrite`; the interactive mode by `interactive`.

### Error names

- JSON flag: `use_json`.
- In JSON: `file_not_found`, `file_exists`, `ValueError` (also `JSONDecodeError`, `UnicodeDecodeError`...), `IndexError`, `RuntimeError`.
- Unknown class in Blood: `Traceback (most recent call last):` and the class on stderr, also with `--json`.
- In Python: the same.

## Pending

- The shared saving pieces (#118) are not in yet: saving goes through `kit.save_project` as today.
- Ctrl-C and output handling (#117) are not hand-written and not tested here; no signal watcher of its own.
- This harness launches no program and makes no request, so #119 does not apply.

## Tried on the real thing

The real OBS Studio application was not available on this machine; only the JSON scene collections were tried.
