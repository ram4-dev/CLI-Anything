# store

Small layer over Blood's `bsqlite`, `zip`, `yaml` and `toml` packages, with the behavior the Python harnesses expect.

```blood
// SQLite: rows as kit dicts, sqlite3's errors and implicit transaction on DML
let db = store.sqlite.open_rw(path)?
let rows = db.query("SELECT id, name FROM items WHERE id = ?", [kit.int(1)])?
let made = db.execute("INSERT INTO items(name) VALUES(?)", [kit.text("x")])?
db.commit()?
db.close()

// ZIP: ordered entries, Stored/Deflated, CPython-compatible names, safe extract
let a = store.zip.new()
a.put_text("mimetype", "application/x-kra", .Stored)?
a.put("content.xml", xml_bytes, .Deflated)?
a.write(path)?
let b = store.zip.read(path)?
b.extract(dest)?

// YAML: PyYAML SafeLoader values, including dates and datetimes
let v = store.yaml.load(text)?
let text2 = store.yaml.dump(v, store.yaml.Dump { allow_unicode: true })?

// TOML: comment-preserving edits
let edited = store.toml.set_string(text, "server.host", "localhost")?
let same = store.toml.set_value(text, "title", "'ship'")?
```

## SQLite (`store.sqlite`)

`open` is read-only; `open_rw` creates or opens read-write (also `:memory:`). `Db` is linear: close it; closing rolls back an open transaction. `execute` returns rows as `Vec<kit.Dict>`, `changes` like `cursor.rowcount` (-1 when not DML) and `last_insert_rowid`. `query` and `query_one` are shortcuts.

- Parameters accept `Null`, `Bool` (bound as 1/0), `Int`, `Float`, `Str` and `Big` within i64. Lists and dicts fail with CPython's binding error; `Big` outside i64 raises `OverflowError`.
- A sequence of values only binds `?` and `?N` placeholders, as in CPython; `:x`, `$a` and `@b` names fail with CPython's "is a named parameter, but you supplied a sequence" `ProgrammingError`. The binding count is checked first, as CPython does.
- `DEFAULT CURRENT_TIMESTAMP`, `datetime('now')` and `date('now')` read the real clock: the connection's clock is stamped from `std.sys.Clock` (UTC, with the local offset for `'localtime'`) before every statement. `bsqlite`'s stopped 2026-12-15 clock is never used.
- The transaction rules match CPython's legacy sqlite3: `INSERT`, `UPDATE`, `DELETE`, `REPLACE` start an implicit `BEGIN`; DDL and `PRAGMA` do not. `commit` and `rollback` are no-ops without a transaction. `VACUUM` inside a transaction fails with `cannot VACUUM from within a transaction`.
- A busy database is waited for up to 5 seconds (`DEFAULT_TIMEOUT_MS`, CPython's default; `Db.set_busy_timeout` changes it), then fails with `database is locked`. n8n asks for 10 s and zotero for 30 s in Python; pass that value to `set_busy_timeout`.
- `PRAGMA integrity_check` works; WAL databases opened by another SQLite process are read (including uncheckpointed WAL frames), write locks from another process report `database is locked`, and shared WAL writers checkpoint cleanly.
- `SELECT 1 AS a, 2 AS a` keeps the first column named `a`, as CPython's row factory does. `SELECT 1;;` is more than one statement (`only execute one statement at a time`), while `;` and blank text do nothing.
- Errors are `Error { kind, message }` with CPython's class name and usual text: `OperationalError` (`no such table`, `no such column`, `near "...": syntax error`, `incomplete input`, `table t already exists`, `database is locked`, `attempt to write a readonly database`, `unable to open database file`, `integer overflow`), `IntegrityError` (`UNIQUE constraint failed: t.col`, `NOT NULL constraint failed: t.col`, `FOREIGN KEY constraint failed`, `CHECK constraint failed: expr`), `ProgrammingError` (binding count, unsupported binding type, named parameters with a sequence, multiple statements), `DatabaseError` (`file is not a database`), `OverflowError` (a Python `int` too large to bind).

### What `bsqlite` does not support

Everything below fails; the ones store can recognise from the SQL or the database name what is missing:

- Unsupported SQL gets `OperationalError` with a message naming the feature. Recognised here: `WITH RECURSIVE`; `RIGHT JOIN`, `FULL JOIN`, `NATURAL JOIN`; `REGEXP`; `MATCH` outside FTS5; custom collations (anything other than BINARY/NOCASE/RTRIM); `ATTACH`/`DETACH`; `TEMP`/`TEMPORARY` objects; `ANALYZE`; `EXPLAIN`; `VACUUM INTO`; `json_group_array`, `json_group_object`, `json_pretty`, `jsonb_*`; `ORDER BY` inside a function (`group_concat(... ORDER BY ...)`); a subquery inside `VALUES (...)`; a correlated subquery in `IN`/`EXISTS`, and one with `LIMIT` or `ORDER BY` in particular; an index on an expression. Other unsupported SQL gets the same class with the generic `unsupported SQLite feature` message.
- From `bsqlite`'s own limits: `WITH RECURSIVE`; `RIGHT`/`FULL`/`NATURAL` joins; `REGEXP`; `ATTACH`/`DETACH`; `TEMP` objects; `ANALYZE`; `EXPLAIN` (including `EXPLAIN QUERY PLAN`); `VACUUM INTO`/`VACUUM <other>`; `ORDER BY` inside aggregates; `json_group_array`, `json_group_object`, `json_pretty`, `jsonb_*`; general correlated subqueries beyond plain per-row `SELECT` projections; custom collations; UTF-16 databases; virtual tables other than FTS5, `json_each` and `json_tree`; expression indexes; `auto_vacuum` databases. `bsqlite` also refuses some `VALUES` subqueries and correlated `IN`/`EXISTS` with `LIMIT`/`ORDER BY`.
- Opening an existing database for writing that has an expression index, `auto_vacuum`, FTS3/FTS4, R*Tree or another non-FTS5 virtual table fails with `DatabaseError` naming what was found (for example `an index on an expression is not supported by bsqlite`, `auto_vacuum databases are not supported by bsqlite`, `FTS3/FTS4 virtual tables are not supported by bsqlite (only FTS5)`). Read-only opening still works for those except FTS3/FTS4/R*Tree tables, whose queries fail. In all of these cases the file is not touched.
- BLOB values cannot be represented in `kit.Value` and fail with `NotImplementedError`.

## ZIP (`store.zip`)

`Archive` keeps entries in order; `put`/`put_text` replace in place or append, and `Stored`/`Deflated` are chosen per entry (put `mimetype` first as `Stored` for ODF, KRA and EPUB).

- Names are UTF-8 (accents and emoji round-trip with CPython). CP437 names (the legacy encoding CPython decodes) are refused: `BadZipFile`, "ZIP entry names must be UTF-8; CP437 names are not supported by pkg/zip".
- Timestamps are deterministic: every entry is written with DOS date 1980-01-01 00:00:00 (`FIXED_DATE`). Foreign timestamps are not preserved on rewrite.
- **Rewriting loses metadata.** `to_bytes`/`write` keep names, order, methods, CRC-32, compressed payloads, `version_made_by` and `external_attrs`, but drop the archive comment, each entry's comment, extra fields and data-descriptor records. CPython's `zipfile` keeps them on append/rewrite; this layer does not, so do not use it to edit an archive whose comments or extra fields matter.
- Limits (`Limits`, `Limits.default()`, use `read_with`/`from_bytes_with` to change them): up to 100,000 entries, 512 MiB archive file, 512 MiB per entry declared or inflated, 1 GiB of declared output in total. Over a limit fails with `LargeZipFile` and the numbers in the message. The underlying `zip` package's own defaults (16,384 entries, 64 MiB per entry, 128 MiB in total) are raised here so a big Krita or FreeCAD archive is read; a single entry over 512 MiB still fails.
- Also refused, unlike CPython which reads them: duplicate entry names, bzip2 and lzma compression, encrypted entries, ZIP flags this implementation does not know, split archives, and data prepended to an archive (self-extracting stubs). Each has its own message; compression and encryption fail with `NotImplementedError`, the rest with `BadZipFile`.
- `extract` refuses the whole archive before writing anything if an entry is absolute, has a drive letter, contains a `..` component across `/` or `\`, or is a symlink (`ValueError`, `Unsafe ZIP entry rejected: name`).
- Errors are `Error { kind, message }`: `BadZipFile`, `KeyError`, `NotImplementedError`, `LargeZipFile`, and Python's file errors for missing files.

## YAML (`store.yaml`)

`load` parses a single document with `yaml` and resolves scalars with PyYAML's SafeLoader rules: YAML 1.1 booleans (`yes`, `on`, `off`...), integers (binary, hex, octal, underscores, sexagesimal), floats (`.inf`, `.nan`, sexagesimal), `null`, and timestamps. `dump` reproduces `yaml.safe_dump(..., default_flow_style=False)` for the default options: block style, sorted keys (`Dump { sort_keys: false }` keeps order), width 80, PyYAML quoting and line folding, and `allow_unicode` escaping.

- `Value` keeps `Date` and `DateTime` apart from `Str` (kit values have no date type). Date-times use Python's `isoformat(' ')` text (microseconds only when nonzero, `+00:00` UTC offsets). `Value.to_kit` maps dates to their ISO text; `Value.from_kit` builds the tagged tree from kit values.
- `!!str`, `!!int`, `!!float`, `!!bool`, `!!null` and `!!timestamp` tags work; anchors and aliases resolve; duplicate keys keep the last value in the first position.
- `!!binary` and merge keys (`<<`) are not supported and fail with `UnsupportedError`; unknown tags fail with `ConstructorError`. Syntax errors fail with `YAMLError`; invalid dates/times fail with `ValueError`.
- Raw breaks are folded on the source text, as PyYAML's scanner does, never on the decoded text: `\x85` (NEL) behaves like a newline everywhere; `\u2028`/`\u2029` stay themselves and only fold when written raw (spaces around them disappear in plain and block scalars; in quoted scalars they fold, with the continuation line's indentation stripped). Escapes like `\N` or `\L` are never folded afterwards.
- Floats follow PyYAML's resolver, which does not accept a signed number that starts with a dot (`-.5`, `+.5`, `-.5e+3` load as text), while `.5` and `-1.5` are floats. Explicit `!!float` tags accept what Python's `float()` does (`!!float 1`, `!!float 1_0`, `!!float .inf`).

## TOML (`store.toml`)

`parse` returns kit values (date-times stay source text). `set_value` changes an existing key, array item or inline-table entry by replacing only its value span, keeping comments, spacing and line endings; `set_string`, `set_int`, `set_bool` and `set_float` write typed values. `delete_path` removes an entry keeping other comments, and `format` canonicalizes keeping comments.

`set_value` takes a raw TOML literal, so `set_value(text, "title", "'ship'")` keeps a literal string's single quotes like tomlkit. `set_string` writes a string the way tomlkit does: an item that was single-quoted stays literal when the value allows it (no apostrophe, no control characters other than a tab), otherwise a basic string with tomlkit's escapes (`\b \t \n \f \r \" \\`, lower-case `\u00xx` for control characters).

## Verification

`store/*_tests.blood` covers each layer, including CPython interop, the real clock, WAL with another process, locking, busy waiting and unsafe ZIP paths. `store/fuzz_store.py` is a differential fuzz against CPython's `sqlite3`, `zipfile`, PyYAML and tomlkit; it also reopens every database Blood wrote with CPython and compares schema, rows and `PRAGMA integrity_check`, and compares TOML string edits through `set_string` for both quote styles:

```sh
. blood/env.sh && "$BLOOD" --db "$BLOOD_DB_DIR" build store.fuzzcheck.main -o blood/dist/storecheck
uv run -q --no-project --python 3.12 --with-requirements blood/store/requirements.txt \
  python blood/store/fuzz_store.py blood/dist/storecheck 1 400
```

`blood/verify.sh` runs it for seeds 1 and 27 with 400 cases each when `store/`, `package.lock` or `workspace.blood` changed (`SEED` adds a seed, `STORE_FUZZ_N` sets the count).
