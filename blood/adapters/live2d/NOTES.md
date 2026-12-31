# live2d

## Pending

- `watch` Ctrl-C: the shared signal watchdog (#117) is not in kit yet. Without it Ctrl-C ends the process by the
  signal instead of printing `\n  Stopped watching.\n` and exiting 0. Detection and validation were tested by
  sending SIGTERM from the test after a change was seen (parity case `watch`, commit `1aab0cb`); Ctrl-C was not
  tested, as asked.
- Binary writes (the `pack` zip, the `init` moc3 template, flattened binary copies, and backup/restore copies) use
  `std.sys.Fs.write`/`copy_file_with` until the shared bytes saver of #118 lands. Text saves use `kit.save_project`
  or `kit.write_new`; no adapter makes its own temporary file.
- #119 (launching programs) does not apply: live2d launches no program and talks to no service.

## Different from Python on purpose

| Command | Python | Blood |
|---|---|---|
| `export`, `snapshot`, `gen-motion`, `gen-expr`, `manifest`, `pack`, `flatten`, `init` writing over an existing regular file | overwrites it | refuses with `FileExistsError: Output file already exists: <path>...` and leaves the file as it was (special targets such as `/dev/null`, `/dev/stdout` and FIFOs are still written) |
| an output path that is the input model, directly, through `..` or through a symlink | overwrites the model | refuses with `FileExistsError: Output file is the same as the input file: <path>...` and leaves the model and the link as they were |
| saving a model whose path is a symlink | replaces the link with a new regular file, leaving its target unchanged | writes through the link and keeps it, updating the target (`kit.save_project`) |
| saving a read-only model | replaces it (temporary file + rename in a writable folder) | refuses with `PermissionError` and leaves it untouched (`kit.save_project`) |
| `undo --backup` / `restore-file --backup` | — | only accepts a plain file name inside `.live2d-backups/<stem>/`; anything with `/`, `.` or `..` is `ValueError: Backup name must be a file name in the backup folder: <name>` |
| `snapshot` HTML text and attributes | — | escapes model names, paths and texts for text and attribute contexts (`&`, `<`, `>`, `"`, `'`); a `javascript:` image URL is left empty |
| `--version` followed by an invalid command or an invalid/missing argument | Click's eager version prints the version and exits 0 | the shared kit parser reports that command-line error first (exit 2); valid `--version` and `--json --version` work as in Python |
| backups and restored copies | `shutil.copy2` copies content, mode and timestamps | content and mode are kept; timestamps are not copied |

The output-refusal changes are parity cases `outputs refuse existing files` and `outputs refuse the input file`;
the symlink and read-only model changes are `model symlink` and `read-only files`, all in commit `1aab0cb` with
checks that assert the exact logs and the sentinel files left by both versions. The backup-name restriction is
`restore backup path` (same commit); the snapshot HTML escaping is `snapshot escapes model text` (`c092066`). The
`--version` row is a shared-kit parsing limit, like dify-workflow's note; it is not in the parity cases (valid
`--version` is in `help`).

### Error names

- JSON flag: `use_json`.
- In JSON: `FileNotFoundError` is `file_not_found`; `ValueError` and `IndexError` (and subclasses such as
  `JSONDecodeError`, `UnicodeDecodeError`) are caught by `handle_error` and keep their class name.
- Unknown class in Blood: uncaught, printed as Python's traceback (`traceback: true`), because `handle_error` only
  catches those three classes.
- Click usage errors, `--help` and `--version` come from the shared spec and parser.

## Defects kept for compatibility

- `export`, `atlas`, `snapshot`, `batch`, `migrate`, `gen-motion`, `gen-expr`, the edit commands, `undo`,
  `restore-file` and `watch` ignore `--json` and print their plain output, as Python does.
- `scan` and `batch` walk into `.live2d-backups`, so backups inside the scanned folder are found as models and a
  later batch backs them up again (nested backups).
- Editing commands call `auto_backup` before validating the edit, so a failed edit leaves a backup; edits that
  find nothing to change also create a backup first unless the newest backup already matches.
- `param-edit` rewrites the expression file without making a backup.
- `batch --dry-run` says `would change` even when nothing would change; `batch` checks expression names with exact
  equality; `flatten` exits 1 on basename collisions before printing its header, and `flatten --dry-run --json`
  prints the dry-run text.
- `watch` compares modification times only (floating-point seconds), prints one `Changed` line per changed referenced
  file with local `HH:MM:SS`, and stops only by signal.
- ZIP entries are written by the shared `store.zip` writer (fixed 1980 timestamp), while Python's `zipfile` keeps the
  source files' timestamps. Entry names, order, method and content match, checked by decompressing every archive in
  the `export, manifest, snapshot and pack` case (`1aab0cb`).
- Missing or invalid int options of more than 4300 digits are refused by the adapter with Click's usage message; the
  shared kit parser itself accepts bigger integers. Exact integers beyond 64 bits are passed through to `validate
  --min-moc3-size`, `edit-motion`/`rm-motion`/`edit-texture --index`, `atlas --max-size`, `migrate --target-version`
  and `backup-clean --keep` (case `big integers`, `1aab0cb`).

## Tried on the real thing

There is no external application: the data files are the real thing. The parity cases generate and compare
byte-for-byte PNG, JPEG and WebP headers, `.moc3` headers, motion3/exp3/physics3 JSON, templates from `init`,
generated motion/expression files, flattened folders, manifests (SHA-256), snapshots (plain and embedded HTML) and
ZIP contents (via a helper that decompresses and hashes every entry). Confirmations were exercised through a pty
(`confirmations in a pty`, `1aab0cb`); special outputs (`/dev/null`, `/dev/stdout`, a FIFO) are in `special outputs`;
`watch` detection was exercised with a helper that touches the model after the header and terminates by PID. Clean
read/inspect commands are covered from `d7f4476` and `4f1cf34`, analyses from `5ef173c`, edits and outputs from
`d4c8c78`, and the safety differences and edge inputs from `1aab0cb`.

Not tested: a real Live2D Cubism model or Cubism editor/runtime, very large models, and macOS. Python is compared
with `click` only (the harness's `install_requires`, already pinned in `blood/tools/requirements.txt`).
