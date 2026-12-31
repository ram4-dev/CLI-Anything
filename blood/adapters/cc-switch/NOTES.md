# cc-switch

The 16 commands (`status`, `providers list/get/set-current`, `proxy status/config`,
`mcp list/enable`, `skills list/repos`, `usage stats/logs`, `settings list/get/set`,
`sessions list`) over the same SQLite database (`~/.cc-switch/cc-switch.db`, `CCSWITCH_HOME`, `--db`), with `--json`
and the same human tables. The comparison side is set up with `click==8.3.1`, `prompt-toolkit==3.0.52` and
`tomlkit==0.15.3` (`requirements.txt`). The interactive mode does not exist in this harness.

## Different from Python on purpose

| Command | Python | Blood |
|---|---|---|
| `providers set-current`, live config targets | — | writes the file whole with mode 0600 (atomic replace, following a symbolic link to its target); two-file apps prepare both temporaries before replacing either |
| `providers set-current` over an existing read-only live config | — | refuses with `PermissionError`, leaves the file untouched and rolls the database back |
| `providers set-current` copies | — | keeps the SHA-256 of the last content written to each live file in `~/.cc-switch/live-config-sha256.json` (mode 0600; JSON with `version` 1 and a `files` map from path to hash). Before changing or deleting a live file, if its bytes do not match that hash, or the registry is missing, unreadable, damaged or from another version, copies the old raw bytes to the first free `ARCHIVO.bak`, `ARCHIVO.bak.1`, ... beside the file with mode 0600, never following or overwriting links, and prints `Backed up existing live config to: <path>` on stderr. If the content matches the remembered hash, or nothing changes, no copy is made. The hash is recorded after writing; an interruption can only leave an extra copy. A failed copy leaves the live file and database untouched. Nothing else decides a copy: saved providers, strict types and repeated names are not compared |
| `providers set-current` switching provider, claude `env` | — | removes keys the departing provider set and the new provider does not define when the live value equals the departing provider's saved value with common equality (`1` and `true` are equal); hand-changed and hand-added keys stay; repeated keys in the live file or saved provider do not block removal, and the `.bak` copy above protects a hand-edited file |
| `providers set-current` switching provider, gemini `.env` | — | removes keys the departing provider set and the new provider does not define when the live value equals the departing provider's saved value with common equality; hand-changed and hand-added keys stay; `KEY=value` and `KEY: value` lines and quoted or backquoted values are read as assignments, and every line of an overridden key is rewritten as one `KEY=value` line; an emptied `.env` is left as an empty file, never deleted; a symlink is written through to its target; a read-only `.env` is refused with `PermissionError` before changing anything; an unreadable `.env` that the new provider does not write is kept with `Kept existing live config: <path>` on stderr while the switch continues; a new provider writing nothing prints Python's note and creates no `.env` |
| `providers set-current` switching provider, codex `auth.json` | — | deletes `auth.json` when it is a regular file whose parsed content equals the departing provider's saved `auth` with common equality and the new provider defines no `auth`; there are no permission prechecks: if the file cannot be removed (for example its folder is not writable), one line `Kept existing live config: <path>` goes to stderr and the switch continues complete. A symlink, unreadable file or non-matching content stays with the same warning; the `.bak` copy above is made before a delete when the content differs from the remembered hash |
| `providers set-current` replacing hand-written content (openclaw, hermes, gemini `settings.json`, codex `auth.json`, opencode `config` text, and a non-object JSON or `env`/`provider` replaced) | — | uses the same SHA-256 registry and `.bak` copies; stdout and `--json` are unchanged |
| `providers set-current` over a non-UTF-8 whole live file (openclaw, hermes, gemini `settings.json`, codex `auth.json`, opencode `config` text) | — | replaces it and keeps the old raw bytes in the 0600 `.bak` copy instead of refusing with a decode error |
| `providers set-current` when a copy cannot be made | — | fails with `PermissionError` naming the `.bak` path, touching neither the live file nor the database |
| `providers set-current` when a two-file app (gemini, codex) fails | — | both files are prepared first; a failure before replacing leaves both files and the database as they were, and a partial replace names the file already changed. A codex `auth.json` delete failure at execution keeps the file with its warning and still completes the switch |
| `providers set-current` over a self-referential link | — | fails with `OSError: [Errno 40] Too many levels of symbolic links` before touching it |
| `providers set-current` over a dangling link | — | keeps the link and creates its target |
| `providers set-current` with an existing `.env` (gemini) | — | keeps comments, blank lines, unknown lines and key order; reads `export`, quotes, backticks, spaces around `=` and trailing comments; replaces every line of an override key with one line and appends new keys sorted; removes every line of a departing key whose value equals the departing provider's saved value; any hand-edited `.env` is copied by the registry rule before changing |
| `providers set-current` in a folder that accepts no new files | — | writes an existing writable file in place when no copy is needed; when the registry requires a copy, fails with `PermissionError` naming the `.bak` path; a new file fails with `PermissionError` naming the target path |
| `providers set-current` on a codex provider with neither `config` nor `auth` | — | prints Python's `(Note: ...)` even when the departing provider's `auth.json` is removed; the `Written live config to:` line names only what the new provider wrote |
| `HOME` empty | — | refuses with a clear `RuntimeError` instead of using `/` or the current folder; a non-UTF-8 `HOME` or `CCSWITCH_HOME` is refused |
| `--describe` | no such option: exit 2 with Click's usage error | prints Blood's own command description as JSON, exit 0 (checked in `ACCEPTED`) |
| a broken `config.toml` | — | `Error: Invalid Codex config.toml: ...`, exit 1, with the shared `store` TOML parser's wording |
| `--db` pointing to `/dev/null` or a directory | — | fails with `sqlite3.OperationalError: attempt to write a readonly database` / `unable to open database file` |
| a `providers get` human line whose `settings_config` is not an object | prints the heading and then fails | the same heading on stdout and the same traceback last line on stderr |
| any output with a text value (`providers get`, `settings list/get/set`) | — | a text that looks like configuration becomes `***` whether or not it has a key name: any line break, `=`, `{`, `[`, or `:` followed by space, quote or end. A one-line text with none of those stays unless one of its words, alone or together with the next, is a key name by the field rule. In a list, the item after an option whose name is a key name (`--api-key`) also becomes `***`. A single-line `http(s)://` URL is left alone, as are model names (`llama3:8b`, `org/modelo:beta`) and paths |
| `providers get --json`, `meta` and `notes` | — | a stored `meta` that is real JSON is masked field by field like `settings_config`, each text inside through the rule above; non-JSON `meta` is treated as text. `notes`, written by the person, is left as it is |

### Error names

- JSON flag: `json_mode` (`--json` before the command; after a command it is an unknown option, as in Python).
- A backup made by `providers set-current` prints one stderr line after stdout: `Backed up existing live config to: <path>`. It never includes file contents, tokens or keys, and `--json` output is unchanged.
- A codex `auth.json` or gemini `.env` that is left in place during a provider switch prints one stderr line: `Kept existing live config: <path>`, without contents, tokens or keys; stdout, `--json` and the database switch are unchanged.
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

- Sensitive-looking values are shortened to `first8...last4`; short values become `***`. Key detection uses
  Unicode 15.0 `str.lower()` and `str.isalnum()` tables (generated as code point ranges in `alnum.blood`): one
  character per Unicode 15 block is compared in parity, and a separate sweep outside parity over non-surrogate
  code points in planes 0–3 and 14 (651,264 names) had 0 mismatches.
- `providers list --app` JSON excludes `app_type` (the filtered SELECT); `providers get` JSON includes all
  `SELECT *` columns; tables print trailing spaces exactly like `_table`, and rows are sorted by SQL only.
- `proxy config` prints JSON with a trailing newline in human mode and ignores `--json` after the command.
- `settings set` echoes the masked value and stores the real value in SQLite.
- `gemini` `set-current` lists only the files the new provider writes, in Python's order (`.gemini/.env` before
  `settings.json`), and prints Python's `(Note: ...)` when it writes nothing; it still removes departing `.env`
  keys in that case and leaves the resulting empty `.env` file. Both files are prepared before either is replaced,
  and a refusal leaves both untouched and rolls the database transaction back.
- `usage logs` formats NULL token counts as `None`, `usage stats` turns NULL sums into `0`, and negative or zero
  limits/days are passed to SQLite unchanged.
- `usage stats` formats float token counts with Python's `f"{x:,}"` rules, including scientific notation
  (`1e+300`) and `0.0`.
- Codex config merging uses comment-preserving TOML edits: root `model`, `model_provider` and `base_url` and
  provider entries replace existing values; an old `[model_providers.<id>]` table and its subtables are removed
  with the replacement; provider subtables such as `http_headers` and `query_params`, inline tables, dotted keys
  and comments are kept. Before writing, the assembled text is parsed again and compared with the expected merged
  data; a mismatch fails without touching the files. Formatting can differ from the reference: newly inserted
  nested tables get an extra blank line, a new `[model_providers]` table can appear after unrelated tables, an
  inline `model_providers` rebuilt on a conflict uses basic double-quoted strings, and replacing values can move
  or reorder dotted/table entries. The 12 x 7 matrix case compares `tomllib` data and comment lines; another case
  covers dotted `model_providers` keys with inline, scalar and dotted providers. With dotted `model_providers`
  keys combined with provider tables, the port keeps each dotted key at the root and writes valid TOML; those
  combinations are not in the equality matrix.

## Known differences and small limits left as they are

- Masking a stored text is all or nothing: when a text looks like configuration or a key-name word appears
  anywhere, also inside a comment or a damaged part, the whole text becomes `***` instead of keeping surrounding
  text. A one-line `http(s)://` URL without spaces, including a key inside its query, is left as is. A word that
  merely contains a credential word (for example a secret value with `secret` in a hyphenated segment) also makes
  the whole text `***`.
- A hand-written JSON file with repeated object keys keeps only the last value when parsed and rewritten, and a
  laxly parsed `.env` may drop a line that looks like an assignment inside a quoted multi-line value; the registry
  copies the original file to `.bak` first, so the old bytes are kept.
- An empty `.claude/settings.json` is read as an empty object and written.
- When stdout is `/dev/full`, the command exits 120 and the backup stderr line can be lost.
- `--app` with `İ` reports a differently worded invalid-app error.
- `HOME=./rel/` is printed differently.
- A SIGKILL or Ctrl-C between replacing the live files and committing the database can leave the new files with
  the previous database; `commit` runs directly after the file writes, and no case drives a kill into that exact
  window. The registry hash is written after each file, so a kill before it only causes an extra copy next time.
- Two concurrent `set-current` processes serialize on a lock of the registry file; a killed process releases it.

## Shared limits from `store` / `kit`

- SQLite is `store.sqlite` over `bsqlite`: a database file that is not SQLite fails at open with
  `DatabaseError: file is not a database`; BLOB values cannot be represented in `kit.Value`; expression indexes,
  `auto_vacuum` and FTS3/FTS4/R*Tree databases are refused when writing; some SQLite error texts and lock waits
  differ from CPython (listed in `blood/store/README.md`).
- Broken TOML wording comes from `store.toml`/`toml` rather than `tomlkit` (same prefix and exit code); an
  inserted table/root key follows the shared TOML editor's layout.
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
0600 modes, plus the 0600 registry file in `.cc-switch`. No real accounts, keys, profiles or data were used.

## Tests

Tested at commit `cf89300` (code and cases; the commit after it only updates these notes): `heavy-turn --mem 2G -- blood/verify.sh cc-switch` ended `ALL GREEN` (check, the shared suites, `parity/cases/cc-switch.py` with 81 cases and 637 commands, and `io_test.py cc-switch` with 10 checks). The parity cases cover help, usage errors, empty/odd/old databases, masking of fields (one character per Unicode 15 block), the configuration-text rule (multi-word names with colon, `=` or JSON, escaped names, broken lines, texts without `=`/`:`, JSON lists with key-name options, model names, paths, one-line URLs, size over 4096 bytes, and a 1 MB escaped text finishing fast), stored `meta` JSON masked field by field while `notes` stays as written, numbers and the 4300-digit limit, scientific float sums, database paths including `#?%`, symlinks, `:memory:`, `/dev/null`, environment variants non-UTF-8 included, Codex TOML merging (a 12 x 7 matrix comparing `tomllib` data and comment lines, dotted keys, multi-line strings and arrays, dotted inline `model_providers` entries, and comments above replaced or deleted tables), a deliberately broken merge to prove the TOML verification net fires, live config files, damaged JSON/TOML/UTF-8, non-UTF-8 whole live files replaced with raw-byte `.bak` copies, read-only files/folders including protected folders whose merge needs a copy, links, empty HOME, `set-current` A -> B -> A for all six apps, the SHA-256 registry with missing, damaged, unreadable and other-version files, two switches without hand edits leaving no copy, a hand edit in the middle leaving one `.bak` (including different key order, repeated object keys, true vs saved 1 and lax `.env` lines), switching provider removing departing Claude/Gemini env keys and Codex `auth.json` by common equality while keeping hand changes, a read-only, unreadable or symlinked `auth.json`, a codex folder in 0570 where removing `auth.json` fails but the switch completes with a warning, `.env` key overrides replacing every line (with `export`, quotes, backticks, `KEY: value` lines, spaces around `=` and trailing comments), Gemini messages naming only what the new provider writes, a provider writing nothing printing Python's note without creating an `.env`, an emptied `.env` left empty, a symlinked `.env` written empty through to its target, a read-only `.env` refused before changing anything, an unreadable `.env` kept with the warning while the switch continues, a codex provider without config or auth printing the note, opencode alternating saved `config` text and `settingsConfig` providers without extra copies, hand-written replacements keeping `.bak` copies (first free name, 0600, no overwrite or following of links, stderr warning, unchanged `--json`, no secrets in stderr), backup failure leaving the file and database untouched, unreadable live configs, two-file read-only failures leaving both gemini and codex files and the database unchanged, two concurrent `set-current` processes plus SIGKILL during a temp write (whole target and 0600 temporary files), checks refusing a non-empty `PYTHONPATH` instead of skipping, and a scaling check for `settings list --json` (16,000 rows in about 0.07 s here, 4,000/16,000 ratio under the threshold). Every case builds its environment from zero, with no inherited `HOME` or `CCSWITCH_HOME`.

An out-of-parity matrix of 884 fixed pairs (26 existing shapes x 34 provider shapes, including multi-line and
dotted/inline forms) and 1,000 random combinations compared `tomllib` data of the merged config: 820 of the 884
fixed pairs and 637 of the 1,000 random pairs ran in Python, and every one produced equal data in Blood with no
Blood failure; every other pair failed in both. The documented dotted-root `model_providers` combination is not
in the matrix, as noted above.
