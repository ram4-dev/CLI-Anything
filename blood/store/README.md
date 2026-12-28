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
- A sequence of values only binds `?` and `?N` placeholders. CPython 3.12 accepts `:x`, `$a` and `@b` names with a sequence and only prints a `DeprecationWarning` saying Python 3.14 will raise; this layer raises CPython 3.14's `ProgrammingError` ("is a named parameter, but you supplied a sequence which requires nameless (qmark) placeholders") straight away. The binding count is checked first, as CPython does.
- `?N` and `?` share slots by CPython's numbering: `SELECT ?` takes the next slot, a later `?1` reuses slot 1, and result columns keep the names `pkg/bsqlite` gives them (`?1`, `?2`), so `SELECT ?, ?1` yields one column named `?1` where CPython names two (`?`, `?1`).
- `DEFAULT CURRENT_TIMESTAMP`, `datetime('now')` and `date('now')` read the real clock: the connection's clock is stamped from `std.sys.Clock` (UTC, with the local offset for `'localtime'`) before every statement. `bsqlite`'s stopped 2026-12-15 clock is never used.
- The transaction rules match CPython's legacy sqlite3: `INSERT`, `UPDATE`, `DELETE`, `REPLACE` start an implicit `BEGIN`; DDL and `PRAGMA` do not. `commit` and `rollback` are no-ops without a transaction. `VACUUM` inside a transaction fails with `cannot VACUUM from within a transaction`.
- A busy database is waited for up to 5 seconds (`DEFAULT_TIMEOUT_MS`, CPython's default), then fails with `database is locked`. The wait applies to opening (`open`, `open_rw`, retried while another process holds a write transaction) and to writes on an implicit transaction. While waiting, the layer keeps `bsqlite`'s own wait at zero and retries with a short jittered sleep after a `ROLLBACK`, so a waiting writer holds no lock another writer needs: in rollback-journal mode `bsqlite`'s `BEGIN` takes a shared whole-file lock and the first write upgrades it, and a writer that waits inside the engine keeps that shared lock and blocks every other writer. An explicit transaction opened with `begin` is not retried, so a statement of the caller is never applied twice. With two explicit writers in WAL, the second one's first write waits up to the timeout for the first to commit and then fails with `database is locked` (CPython does the same); after that it stays failed until a `rollback`, because `bsqlite` reports the statement's lock as still held inside the transaction. In rollback-journal mode a Blood writer excludes every other writer and every CPython reader until it commits (bsqlite's design: its write transaction holds a whole-file lock): a Blood write transaction held for 1.5 s leaves CPython readers with no successful read while it lasts, and they resume as soon as it ends; in WAL readers keep reading while a Blood writer holds its transaction. A CPython writer in rollback-journal mode lets CPython readers read during its transaction. n8n asks for 10 s and zotero for 30 s in Python: use `open_with_timeout`/`open_rw_with_timeout` before opening, or `Db.set_busy_timeout` once open, with that value.
- `PRAGMA integrity_check` works; WAL databases opened by another SQLite process are read (including uncheckpointed WAL frames), write locks from another process report `database is locked`, and shared WAL writers checkpoint cleanly.
- `SELECT 1 AS a, 2 AS a` keeps the first column named `a`, as CPython's row factory does. `SELECT 1;;` is more than one statement (`only execute one statement at a time`), while `;` and blank text do nothing.
- Errors are `Error { kind, message }` with CPython's class name. The usual ones carry CPython's text: `OperationalError` (`no such table: t`, `no such column: c`, `near "X": syntax error`, `incomplete input`, `table t already exists`, `database is locked`, `attempt to write a readonly database`, `unable to open database file`, `integer overflow`, `cannot VACUUM from within a transaction`, `ambiguous column name: a`), `IntegrityError` (`UNIQUE constraint failed: t.col`, `NOT NULL constraint failed: t.col`, `FOREIGN KEY constraint failed`, `CHECK constraint failed: expr`), `ProgrammingError` (binding count, unsupported binding type, named parameters with a sequence, multiple statements), `DatabaseError` (`file is not a database`), `OverflowError` (a Python `int` too large to bind).
- Where `pkg/bsqlite` gives no text of its own, the message stays generic and does not match CPython word for word: `no such function: f` (store says `unsupported SQLite feature`), `near "X": syntax error` for an unrecognised token mid-statement (`unrecognized token`), `table t has N columns but M values were supplied` / `N values for M columns` on a `VALUES` arity mismatch, `duplicate column name: a` (bsqlite reports a syntax error at the column), `table "t" has more than one primary key`, `ambiguous column name: main.t.a` (store names the column without the table), `cannot store TEXT value in INT column t.a` for STRICT type mismatches, and a named `CONSTRAINT ck CHECK (...)` reports the constraint name `ck` instead of the expression. Also unlike CPython: `ALTER TABLE nope RENAME TO x` fails with `no such column: nope` (CPython: `no such table: nope`); a duplicate `ALTER TABLE t ADD COLUMN a` says `incomplete input` (CPython: `duplicate column name: a`); `abs()` with the wrong number of arguments and a malformed JSON argument (`json('{bad')`, `json_extract`) fail as a syntax error at `(` or `SELECT` (CPython: `wrong number of arguments to function abs()` / `malformed JSON`); `CREATE VIRTUAL TABLE ... USING fts4` fails with the generic `unsupported SQLite feature` (bsqlite cannot create FTS3/FTS4 tables; CPython can); `WITH ... INSERT ...` fails with `unsupported SQLite feature` (bsqlite accepts `WITH` only before `SELECT`); and an unknown `PRAGMA` name (with or without `= value`) fails with `unsupported SQLite feature` where CPython ignores it. `PRAGMA table_info`, `user_version`, `foreign_keys = ON` and `integrity_check` work.

### What `bsqlite` does not support

Everything below fails; the ones store can recognise from the SQL or the database name what is missing:

- Unsupported SQL gets `OperationalError` with a message naming the feature. Recognised here: `WITH RECURSIVE`; `RIGHT JOIN`, `FULL JOIN`, `NATURAL JOIN`; `REGEXP`; `MATCH` outside FTS5; custom collations (anything other than BINARY/NOCASE/RTRIM); `ATTACH`/`DETACH`; `TEMP`/`TEMPORARY` objects; `ANALYZE`; `EXPLAIN`; `VACUUM INTO`; `json_group_array`, `json_group_object`, `json_pretty`, `jsonb_*`; `ORDER BY` inside a function (`group_concat(... ORDER BY ...)`); a subquery inside `VALUES (...)`; a correlated subquery in `IN`/`EXISTS`, and one with `LIMIT` or `ORDER BY` in particular; an index on an expression. Other unsupported SQL gets the same class with the generic `unsupported SQLite feature` message.
- From `bsqlite`'s own limits: `WITH RECURSIVE`; `RIGHT`/`FULL`/`NATURAL` joins; `REGEXP`; `ATTACH`/`DETACH`; `TEMP` objects; `ANALYZE`; `EXPLAIN` (including `EXPLAIN QUERY PLAN`); `VACUUM INTO`/`VACUUM <other>`; `ORDER BY` inside aggregates; `json_group_array`, `json_group_object`, `json_pretty`, `jsonb_*`; general correlated subqueries beyond plain per-row `SELECT` projections; custom collations; UTF-16 databases; virtual tables other than FTS5, `json_each` and `json_tree`; expression indexes; `auto_vacuum` databases. `bsqlite` also refuses some `VALUES` subqueries and correlated `IN`/`EXISTS` with `LIMIT`/`ORDER BY`. A UTF-16 database (a normal `SQLite format 3` header whose encoding at byte 56 is `00000002` or `00000003`) is reported as `DatabaseError: UTF-16 SQLite databases are not supported by bsqlite`, not as a damaged file, both when opening it to read and to write.
- Opening an existing database for writing that has an expression index (with or without parentheses, `lower(a)` or `a + b`), `auto_vacuum`, FTS3/FTS4, R*Tree or another non-FTS5 virtual table fails with `DatabaseError` naming what was found (for example `an index on an expression is not supported by bsqlite`, `auto_vacuum databases are not supported by bsqlite`, `FTS3/FTS4 virtual tables are not supported by bsqlite (only FTS5)`). The same expression index is also named when creating it. Read-only opening still works for those except FTS3/FTS4/R*Tree tables, whose queries fail. In all of these cases the file is not touched.
- BLOB values cannot be represented in `kit.Value` and fail with `NotImplementedError`.

## ZIP (`store.zip`)

`Archive` keeps entries in order; `put`/`put_text` replace in place or append, and `Stored`/`Deflated` are chosen per entry (put `mimetype` first as `Stored` for ODF, KRA and EPUB).

- Names are UTF-8 (accents and emoji round-trip with CPython). CP437 names (the legacy encoding CPython decodes) are refused: `BadZipFile`, "ZIP entry names must be UTF-8; CP437 names are not supported by pkg/zip".
- Timestamps are deterministic: every entry is written with DOS date 1980-01-01 00:00:00 (`FIXED_DATE`). Foreign timestamps are not preserved on rewrite.
- **Rewriting loses metadata.** `to_bytes`/`write` keep names, order, methods, CRC-32, compressed payloads, `version_made_by` and `external_attrs`, but drop the archive comment, each entry's comment, extra fields and data-descriptor records. CPython's `zipfile` keeps them on append/rewrite; this layer does not, so do not use it to edit an archive whose comments or extra fields matter.
- Limits (`Limits`, `Limits.default()`, use `read_with`/`from_bytes_with` to change them): up to 100,000 entries, 512 MiB archive file, 512 MiB per entry declared or inflated, 1 GiB of declared output in total. Over a limit fails with `LargeZipFile` and the numbers in the message. The underlying `zip` package's own defaults (16,384 entries, 64 MiB per entry, 128 MiB in total) are raised here so a big Krita or FreeCAD archive is read; a single entry over 512 MiB still fails.
- Also refused, unlike CPython which reads them: duplicate entry names, bzip2 and lzma compression, encrypted entries, ZIP flags this implementation does not know, split archives, and data prepended to an archive (self-extracting stubs). Each has its own message; compression and encryption fail with `NotImplementedError`, the rest with `BadZipFile`. A bad entry name reports `File is not a zip file`, the same as a corrupt archive.
- Written headers use `create_system` 0 (MS-DOS) and `external_attr` 0 for every entry; CPython's `writestr` marks them Unix with mode `0o600`. CPython reads them either way.
- `extract` refuses the whole archive before writing anything if an entry is absolute, has a drive letter, contains a `..` component across `/` or `\`, or is a symlink (`ValueError`, `Unsafe ZIP entry rejected: name`). It also refuses an entry whose real path, after resolving links that already exist in the destination folder, falls outside it (a pre-existing `link -> ../outside` with an entry `link/x` fails the same way), and never writes through a link already in place: an entry whose path has a symlink as an existing folder on the way (`rel_link/x.txt` where `dest/rel_link` is a link, even one that stays inside the folder) or as the entry itself (`flink` where `dest/flink` is a link) is refused the same way. `extract`, `bytes` and `bytes_at` use the `Limits` the archive was read with (`read_with`/`from_bytes_with`).
- Errors are `Error { kind, message }`: `BadZipFile`, `KeyError`, `NotImplementedError`, `LargeZipFile`, and Python's file errors for missing files.

## YAML (`store.yaml`)

`load` parses a single document with `yaml` and resolves scalars with PyYAML's SafeLoader rules: YAML 1.1 booleans (`yes`, `on`, `off`...), integers (binary, hex, octal, underscores, sexagesimal), floats (`.inf`, `.nan`, sexagesimal), `null`, and timestamps. `dump` reproduces `yaml.safe_dump(..., default_flow_style=False)` for the default options: block style, sorted keys (`Dump { sort_keys: false }` keeps order), width 80, PyYAML quoting and line folding, and `allow_unicode` escaping. A mapping whose keys have types that can't be compared (a string with an int, bool, None or date) keeps insertion order even with `sort_keys`, as PyYAML does when its `sorted()` raises `TypeError`.

- `Value` keeps `Date` and `DateTime` apart from `Str` (kit values have no date type). Date-times use Python's `isoformat(' ')` text (microseconds only when nonzero, `+00:00` UTC offsets). `Value.to_kit` maps dates to their ISO text; `Value.from_kit` builds the tagged tree from kit values.
- `!!str`, `!!int`, `!!float`, `!!bool`, `!!null` and `!!timestamp` tags work; anchors and aliases resolve; duplicate keys keep the last value in the first position.
- `!!binary`, merge keys (`<<`), `!!set`, `!!omap` and `!!pairs` are not supported and fail with `UnsupportedError`/`ConstructorError`; unknown tags fail with `ConstructorError`, and a bare `=` (PyYAML's `value` tag) fails with `ConstructorError` as it does in PyYAML when it is a value (or an item); as a mapping key PyYAML's `flatten_mapping` re-tags it as a string, so `=: 1` loads as `{'=': 1}`. A repeated anchor (`&x` twice in one document) fails with `ComposerError` (`found duplicate anchor 'x'`) like PyYAML; anchors resolve and aliases work. Syntax errors fail with `YAMLError`; invalid dates/times fail with `ValueError`.
- A tab at the start of a continuation line (`a: 1\n\t\n`) is accepted as an empty line where PyYAML's scanner refuses it.
- Raw breaks are folded on the source text, as PyYAML's scanner does, never on the decoded text: `\x85` (NEL) behaves like a newline everywhere; `\u2028`/`\u2029` stay themselves and only fold when written raw (spaces around them disappear in plain and block scalars; in quoted scalars they fold, with the continuation line's indentation stripped). Escapes like `\N` or `\L` are never folded afterwards.
- Floats follow PyYAML's resolver, which does not accept a signed number that starts with a dot (`-.5`, `+.5`, `-.5e+3` load as text), while `.5` and `-1.5` are floats. Explicit `!!float` tags accept what Python's `float()` does (`!!float 1`, `!!float 1_0`, `!!float .inf`).

## TOML (`store.toml`)

`parse` returns kit values (date-times stay source text). `set_value` changes an existing key, array item or inline-table entry by replacing only its value span, keeping comments, spacing and line endings; if the path is missing it inserts the key like `toml.set_value`: a root key goes after the existing root keys (before the first `[table]`), a dotted key inside an existing table, and a new `[table]` at the end. Unlike tomlkit, an insertion does not add a blank separator line between the inserted key and an existing `[table]` that follows it (tomlkit writes `z = "x"\n\n[t]`), and a path under a table that doesn't exist (like `u.z` with no `u` table) inserts that table at the end where CPython's tomlkit raises `NonExistentKey`. `set_string`, `set_int`, `set_bool` and `set_float` write typed values and insert the same way when the path is missing. `delete_path` removes an entry keeping other comments (a missing path fails with `NotFound`), and `format` canonicalizes keeping comments.

`set_value` takes a raw TOML literal, so `set_value(text, "title", "'ship'")` keeps a literal string's single quotes like tomlkit. `set_string` writes a string the way tomlkit does: a key is matched case-sensitively (TOML's rule), an item that was a single-line single-quoted literal stays literal when the value allows it (no apostrophe, no control characters other than a tab), otherwise (including a triple-quoted multiline literal) a basic string with tomlkit's escapes (`\b \t \n \f \r \" \\`, lower-case `\u00xx` for control characters).

## Verification

`store/*_tests.blood` covers each layer, including CPython interop, the real clock, WAL with another process, locking, busy waiting and unsafe ZIP paths. `store/fuzz_store.py` is a differential fuzz against CPython's `sqlite3`, `zipfile`, PyYAML and tomlkit; it also reopens every database Blood wrote with CPython and compares schema, rows and `PRAGMA integrity_check`, and compares TOML string edits through `set_string` for both quote styles:

```sh
. blood/env.sh && "$BLOOD" --db "$BLOOD_DB_DIR" build store.fuzzcheck.main -o blood/dist/storecheck
blood/tools/py.sh --with blood/store/requirements.txt python blood/store/fuzz_store.py blood/dist/storecheck 1 400
```

Run through `blood/tools/py.sh` the Python that compares is isolated: Python 3.12 with only the pinned packages plus `store/requirements.txt` (PyYAML and tomlkit). Run directly with any Python, `store/fuzz_store.py` calls `py_iso.ensure()` and re-runs itself through `tools/py.sh --with store/requirements.txt`.

`blood/verify.sh` runs it for seeds 1 and 27 with 400 cases each when `store/`, `package.lock` or `workspace.blood` changed (`SEED` adds a seed, `STORE_FUZZ_N` sets the count).
