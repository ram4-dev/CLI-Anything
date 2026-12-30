# cc-switch

The 16 commands of the Python harness (`status`, `providers list/get/set-current`, `proxy status/config`,
`mcp list/enable`, `skills list/repos`, `usage stats/logs`, `settings list/get/set`, `sessions list`) over the
same SQLite database (`~/.cc-switch/cc-switch.db`, `CCSWITCH_HOME`, `--db`), with `--json` and the same human
tables. Python's own side is compared with `click==8.3.1`, `prompt-toolkit==3.0.52` and `tomlkit==0.15.3`
(`requirements.txt`, the versions of the harness's `install_requires`). The interactive mode does not exist in
this harness.

## Different from Python on purpose

| Command | Python | Blood |
|---|---|---|
| `providers set-current`, live config targets | — | writes the file whole with mode 0600 (atomic replace, following a symbolic link to its target); two-file apps prepare both temporaries before replacing either |
| `providers set-current` over an existing read-only live config | — | refuses with `PermissionError`, leaves the file untouched and rolls the database back |
| `providers set-current` replacing hand-written content (openclaw, hermes, gemini `settings.json`, codex `auth.json`, opencode `config` text, and a non-object JSON or `env`/`provider` replaced like Python) | replaces it without keeping a copy | copies the old bytes first to the first free `ARCHIVO.bak`, `ARCHIVO.bak.1`, ... beside it with mode 0600, created exclusively without following links, and prints `Backed up existing live config to: <path>` on stderr; stdout and `--json` are unchanged |
| `providers set-current` when that copy cannot be made | fails creating its temporary file | fails with `PermissionError` naming the `.bak` path, touching neither the live file nor the database |
| `providers set-current` over merge targets (claude `settings.json` `env`, codex `config.toml`, gemini `.env`, opencode `settingsConfig`) | merges or rewrites | merges keeping the rest; no backup is needed because nothing else is lost |
| `providers set-current` when a two-file app (gemini, codex) fails | the first file may already be written | both files are prepared first; a failure before replacing leaves both files and the database as they were, and a partial replace names the file already changed |
| `providers set-current` over a self-referential link | — | fails with `OSError: [Errno 40] Too many levels of symbolic links` before touching it |
| `providers set-current` over a dangling link | — | keeps the link and creates its target |
| `providers set-current` with an existing `.env` (gemini) | — | keeps comments, blank lines, unknown lines and key order; overrides keys in place and appends new keys sorted |
| `providers set-current` over an existing JSON file whose content is not an object, or an `env`/`provider` that is not an object | drops the value and writes the merged result | the same replacement, with a `.bak` copy of what was dropped |
| `providers set-current` in a folder that accepts no new files | — | writes an existing writable file in place; a new file fails with `PermissionError` naming the target path |
| `HOME` empty | — | refuses with a clear `RuntimeError` instead of using `/` or the current folder; a non-UTF-8 `HOME` or `CCSWITCH_HOME` is refused |
| `--describe` | no such option: exit 2 with Click's usage error | prints Blood's own command description as JSON, exit 0 (checked in `ACCEPTED`) |
| a broken `config.toml` | `Error: Invalid Codex config.toml: ...`, exit 1 | the same prefix and exit code, with the shared `store` TOML parser's wording |
| `--db` pointing to `/dev/null` or a directory | — | fails with `sqlite3.OperationalError: attempt to write a readonly database` / `unable to open database file` |
| a `providers get` human line whose `settings_config` is not an object | prints the heading and then fails | the same heading on stdout and the same traceback last line on stderr |

### Error names

- JSON flag: `json_mode` (`--json` before the command; after a command it is an unknown option, as in Python).
- A backup made by `providers set-current` prints one stderr line after stdout: `Backed up existing live config to: <path>`. It never includes file contents, tokens or keys, and `--json` output is unchanged.
- In JSON: there is no error envelope. Commands print their JSON arrays/objects (no trailing newline, like
  `json.dump`); failures are uncaught exceptions printed as Python tracebacks on stderr, exit 1. The harness's
  own `click` errors print `Error: ...` on stderr with exit 2 (`Invalid value: Invalid app: ...`, usage lines) or
  exit 1 (`Invalid Codex config.toml: ...`).
- Unknown class in Blood: `Traceback (most recent call last):` plus the class and message line; Python prints its
  frames and the same last line. `sqlite3` classes keep the `sqlite3.` prefix, JSON parse errors print
  `json.decoder.JSONDecodeError: ...`, and builtin errors (`OverflowError`, `PermissionError`, `ValueError`,
  `AttributeError`, `TypeError`) keep their names.
- `Integer` options over 4300 digits (including leading zeros) fail with Click's invalid-integer usage error and
  exit 2, as Python's `int()` limit does.

## Defects kept for compatibility

- Sensitive-looking values are shortened to `first8...last4` by the same key rule as Python; short values become
  `***`. Key detection matches Python's normalization (including Unicode alphanumerics).
- `providers list --app` JSON excludes `app_type` (the filtered SELECT); `providers get` JSON includes all
  `SELECT *` columns; tables print trailing spaces exactly like `_table`, and rows are sorted by SQL only.
- `proxy config` prints JSON with a trailing newline in human mode and ignores `--json` after the command.
- `settings set` echoes the masked value and stores the real value in SQLite.
- `gemini` `set-current` still lists `.gemini/.env` before `settings.json` in its stdout, but both files are
  prepared before either is replaced, and a refusal leaves both untouched and rolls the database transaction back.
- `usage logs` formats NULL token counts as `None`, `usage stats` turns NULL sums into `0`, and negative or zero
  limits/days are passed to SQLite unchanged.
- Codex config merging replaces an existing `[model_providers.<id>]` block with the provider's keys and keeps the
  rest of the file, other sections and comments. A provider config with nested subtables under
  `[model_providers.<id>]` only carries its flat keys; nested subtable syntax is not serialized.

## Shared limits from `store` / `kit`

- SQLite is `store.sqlite` over `bsqlite`: a database file that is not SQLite fails at open with
  `DatabaseError: file is not a database`; BLOB values cannot be represented in `kit.Value`; expression indexes,
  `auto_vacuum` and FTS3/FTS4/R*Tree databases are refused when writing; some SQLite error texts and lock waits
  differ from CPython (listed in `blood/store/README.md`).
- Broken TOML wording comes from `store.toml`/`toml` rather than `tomlkit` (same prefix and exit code); an
  inserted table/root key follows the line layout implemented in this adapter, which matched the cases in
  `parity/cases/cc-switch.py`.
- Arguments or environment values that are not UTF-8: `CCSWITCH_HOME`/`HOME` are read as bytes and refused with a
  clear error; other arguments are decoded by the shared kit with U+FFFD in place of invalid bytes.
- A `--db` that is a FIFO or another special file fails fast with `attempt to write a readonly database` instead
  of blocking in `sqlite3.connect`.
- A deeply nested JSON document (about 10 000 levels) can overflow the shared `kit.loads`; a lone surrogate
  becomes U+FFFD in shared values.

## Tried on the real thing

Not tried on the packaged CC Switch application: it is not installed here and was not launched or downloaded.
What was exercised, in a temporary `HOME` with `CCSWITCH_HOME` and `--db`, is a SQLite database with the schema
the harness queries (`providers`, `proxy_config`, `mcp_servers`, `skills`, `skill_repos`,
`proxy_request_logs`, `settings`, `session_log_sync`, plus old schemas missing `enabled_*`, `category` and
`live_takeover_active` columns) and the six live config files written by `providers set-current`
(`.claude/settings.json`, `.codex/config.toml` and `auth.json`, `.gemini/.env` and `settings.json`,
`.config/opencode/opencode.json`, `.openclaw/openclaw.json`, `.hermes/config.yaml`), checking their contents and
0600 modes. No real accounts, keys, profiles or data were used.

## Tests

Tested at commit `461ed89`: `heavy-turn --mem 2G -- blood/verify.sh cc-switch` ended `ALL GREEN` (check, the
shared suites, store fuzz, `parity/cases/cc-switch.py` with 38 cases and 320 commands, and `io_test.py
cc-switch` with 10 checks). The parity cases cover help, usage errors, empty/odd/old databases, masking,
numbers and the 4300-digit limit, database paths including `#?%`, symlinks, `:memory:`, `/dev/null`,
environment variants non-UTF-8 included, merged Codex TOML variants, live config files, damaged
JSON/TOML/UTF-8, read-only files/folders, links, empty HOME, `set-current` A -> B -> A for all six apps with
snapshots compared with Python after every step, hand-written replacements keeping `.bak` copies (first free
name, 0600, no overwrite or following of links, stderr warning, unchanged `--json`, no secrets in stderr),
backup failure leaving the file and database untouched, unreadable live configs, two-file read-only failures
leaving both gemini and codex files and the database unchanged, and two concurrent `set-current` processes plus
SIGKILL during a temp write (whole target and 0600 temporary files). The commit after `461ed89` only updates
these notes.
