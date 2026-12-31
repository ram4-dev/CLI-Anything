# obs-studio

## Different from Python on purpose

| Command | Python | Blood |
|---|---|---|
| `project new -o` at an existing regular file or a link to one | overwrites it | refuses with `FileExistsError: Output already exists: <path>` and leaves it untouched |
| `project save <path>` at an existing regular file that is not the project's own file (another path or a link to one) | overwrites it | refuses with `FileExistsError: Output already exists: <path>` and leaves it untouched; saving the project's own file, directly or through another path or link, still works |
| no subcommand or `repl` | interactive mode | refuses with `kit.no_repl` (exit 2) |
| `--describe` | Click has no such option (exit 2) | answers its own description on stdout |
| a command that changes the project with `--project`, when writing the command's output to stdout fails (for example stdout on `/dev/full`) | prints first, exits 120 and leaves the project unsaved | saves first and then prints, so the edit is kept; a failed save is warned about on stderr after the output (probed by hand on commit `31cffd6d0327398909e00337ffd758bd648912bf`) |
| `project new -o /dev/stdout` | writes the project JSON to stdout | cannot write `/dev/stdout` yet through `kit.save_project` (Pending #118); reports `FileNotFoundError: [Errno 2] No such file or directory: '/dev/stdout'` |
| an argument whose bytes aren't UTF-8 | decodes it with `surrogateescape` and can save `\udcXX` into the project | refuses with `UnicodeDecodeError: Argument is not valid UTF-8` (JSON: `{"error": ..., "type": "UnicodeDecodeError"}`) and exit 1, before opening or changing anything (parity case `non-UTF-8 arguments`) |

The overwrite refusals are checked by parity case `read-only and overwrite`, the interactive mode by `interactive`,
`--describe` by `--describe`, and the `/dev/stdout` gap by `dev stdout target` (commits `3feb985e73509b609b3e262ad6f6fe1f44259b17`
and `31cffd6d0327398909e00337ffd758bd648912bf`). Saving the project's own file through another spelling (`./p.json`
or a symlink) works, and `/dev/null`, `/dev/full` and a FIFO follow Python's behavior for `project new -o` and
`project save` (parity case `paths and devices`, commit `31cffd6d0327398909e00337ffd758bd648912bf`). The literal
path is walked as given: a missing folder before `..` fails with the path as typed, and `~` is not expanded
(parity case `paths and devices`, commit `31cffd6d0327398909e00337ffd758bd648912bf`).

Values from a project or from options that are broken (wrong types, non-finite numbers, strings where numbers are
expected, empty scenes/transitions/audio lists, wrong `active_scene`, broken `metadata`) fail or answer as Python does
(parity cases `broken files`, `broken project members A/B`, `broken project mutations A/B` over every broken project,
`autosave failures warn`, commits `3feb985e73509b609b3e262ad6f6fe1f44259b17` and `31cffd6d0327398909e00337ffd758bd648912bf`). Integers past
64 bits stay exact in options, JSON and files; more than 4300 digits fail as Python's `int()` and JSON decoder do
(parity cases `large numbers` and `json huge int`, commit `31cffd6d0327398909e00337ffd758bd648912bf`).

### Error names

- JSON flag: `use_json`.
- In JSON: `file_not_found`, `file_exists`, `ValueError` (also `JSONDecodeError`, `UnicodeDecodeError`...),
  `IndexError`, `RuntimeError`, `UnsupportedOperation`.
- Unknown class in Blood: `Traceback (most recent call last):` and the class on stderr, also with `--json`.
- In Python: the same.

## Defects kept for compatibility

- `session undo`, `session redo` and `session history` do nothing between commands: each command is a fresh process,
  so `undo`/`redo` always answer `Nothing to undo.`/`Nothing to redo.` and `history` is empty (parity case
  `session dry run autosave`, commit `31cffd6d0327398909e00337ffd758bd648912bf`).
- `--dry-run` does not stop `project new -o` or `project save` from writing the file they were asked to write.
- Broken project files are never written back: a failed open (syntax, UTF-8 or invalid project) or a failed auto-save
  leaves the file as it was.

## Pending

- Shared saving pieces (#118) are not in yet: saving goes through `kit.save_project` as today. `kit.save_project`
  cannot write `/dev/stdout` yet (`dev stdout target`, commit `31cffd6d0327398909e00337ffd758bd648912bf`). Its atomic
  replace also breaks hard links and changes the inode: saving one name of a hard link leaves the other with the old
  content (probed by hand on commit `31cffd6d0327398909e00337ffd758bd648912bf`). A save cut short (Ctrl-C or a size
  limit) can leave a `.p.json.blood-tmp-<pid>-<n>` next to the project; the project itself stays whole (#118, #133).
- Shared `kit` JSON handling (#121) is not in yet: a lone surrogate read from a project (`"\ud800"`) becomes U+FFFD,
  so any save rewrites it that way in untouched fields where Python keeps the escape; a JSON nested 100,000 levels
  crashes Blood with SIGSEGV where Python exits 1; a project nested 2,000 levels makes a mutating command fail in
  Python (`RecursionError: maximum recursion depth exceeded`, nothing saved) while Blood saves it (probed by hand on
  commit `bf2464f7592b39b464cc97422cf5cf747dddce56`).
- Ctrl-C (#133) and output handling (#117) are not hand-written and not tested here; there is no signal watcher of its own.
  A failed write to stdout or stderr never exits 0, checked by `tools/io_test.py` (generic `plain`/`json`/`bad`, commit
  `3feb985e73509b609b3e262ad6f6fe1f44259b17`).
- This harness launches no program and makes no request, so #119 does not apply and there is no fake program.

## Tried on the real thing

The real OBS Studio application was not available on this machine; only the JSON scene collections were tried.
Parity covers every command with and without `--json`, with 31 cases and 2,887 commands green on commit
`31b8be1acd28c987e2332c48526985f96ce5a57b`; `blood/verify.sh obs-studio` was run with `heavy-turn --mem 2G` on
the final HEAD reported in the PR.
