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

- Parameters accept `Null`, `Bool` (bound as 1/0), `Int`, `Float`, `Str` and `Big` within i64. Lists and dicts fail like CPython's binding error; `Big` outside i64 raises `OverflowError`.
- The transaction rules match CPython's legacy sqlite3: `INSERT`, `UPDATE`, `DELETE`, `REPLACE` start an implicit `BEGIN`; DDL and `PRAGMA` do not. `commit` and `rollback` are no-ops without a transaction.
- `PRAGMA integrity_check` works; WAL databases opened by another SQLite process are read (including uncheckpointed WAL frames), write locks from another process report `database is locked`, and shared WAL writers checkpoint cleanly.
- Errors are `Error { kind, message }` with CPython's class name and usual text: `OperationalError` (`no such table`, `no such column`, `near "...": syntax error`, `incomplete input`, `table t already exists`, `database is locked`, `attempt to write a readonly database`, `unable to open database file`), `IntegrityError` (`UNIQUE constraint failed: t.col`, `NOT NULL constraint failed: t.col`, `FOREIGN KEY constraint failed`, `CHECK constraint failed: expr`), `ProgrammingError` (binding count, unsupported binding type, multiple statements), `DatabaseError` (`file is not a database`), `OverflowError`.
- `bsqlite` does not implement `WITH RECURSIVE`, `RIGHT`/`FULL`/`NATURAL JOIN`, `REGEXP`, `ATTACH`/`DETACH`, `TEMP` objects, `ANALYZE`, `EXPLAIN` or `VACUUM INTO`. Running one fails with `OperationalError` and a clear message such as `WITH RECURSIVE is not supported by bsqlite`. BLOB values cannot be represented in `kit.Value` and fail with `NotImplementedError`.

## ZIP (`store.zip`)

`Archive` keeps entries in order; `put`/`put_text` replace in place or append, and `Stored`/`Deflated` are chosen per entry (put `mimetype` first as `Stored` for ODF, KRA and EPUB).

- Names are UTF-8 (accents and emoji round-trip with CPython).
- Timestamps are deterministic: every entry is written with DOS date 1980-01-01 00:00:00 (`FIXED_DATE`). Foreign timestamps are not preserved on rewrite.
- `extract` refuses the whole archive before writing anything if an entry is absolute, has a drive letter, contains a `..` component across `/` or `\`, or is a symlink (`ValueError`, `Unsafe ZIP entry rejected: name`).
- Errors are `Error { kind, message }`: `BadZipFile` (`File is not a zip file`, `Bad CRC-32 for file ...`), `KeyError`, `NotImplementedError` for unsupported compression, `LargeZipFile` for size/entry limits, and Python's file errors for missing files.

## YAML (`store.yaml`)

`load` parses a single document with `yaml` and resolves scalars with PyYAML's SafeLoader rules: YAML 1.1 booleans (`yes`, `on`, `off`...), integers (binary, hex, octal, underscores, sexagesimal), floats (`.inf`, `.nan`, sexagesimal), `null`, and timestamps. `dump` reproduces `yaml.safe_dump(..., default_flow_style=False)` for the default options: block style, sorted keys (`Dump { sort_keys: false }` keeps order), width 80, PyYAML quoting and line folding, and `allow_unicode` escaping.

- `Value` keeps `Date` and `DateTime` apart from `Str` (kit values have no date type). Date-times use Python's `isoformat(' ')` text (microseconds only when nonzero, `+00:00` UTC offsets). `Value.to_kit` maps dates to their ISO text; `Value.from_kit` builds the tagged tree from kit values.
- `!!str`, `!!int`, `!!float`, `!!bool`, `!!null` and `!!timestamp` tags work; anchors and aliases resolve; duplicate keys keep the last value in the first position.
- `!!binary` and merge keys (`<<`) are not supported and fail with `UnsupportedError`; unknown tags fail with `ConstructorError`. Syntax errors fail with `YAMLError`; invalid dates/times fail with `ValueError`.
- PyYAML 1.1 folds `\x85`, `\u2028` and `\u2029` inside quoted scalars as line breaks; the loader follows that for these characters.

## TOML (`store.toml`)

`parse` returns kit values (date-times stay source text). `set_value` changes an existing key, array item or inline-table entry by replacing only its value span, keeping comments, spacing and line endings; `set_string`, `set_int`, `set_bool` and `set_float` write typed values. `delete_path` removes an entry keeping other comments, and `format` canonicalizes keeping comments.

`set_value` takes a raw TOML literal, so `set_value(text, "title", "'ship'")` keeps a literal string's single quotes like tomlkit. `set_string` writes a basic string (double quotes); unlike tomlkit it does not reuse the old item's quote style.

## Verification

`store/*_tests.blood` covers each layer, including CPython interop, WAL with another process, locking and unsafe ZIP paths. `store/fuzz_store.py` is a differential fuzz against CPython's `sqlite3`, `zipfile`, PyYAML and tomlkit:

```sh
. blood/env.sh && "$BLOOD" --db "$BLOOD_DB_DIR" build store.fuzzcheck.main -o blood/dist/storecheck
uv run -q --no-project --python 3.12 --with-requirements blood/store/requirements.txt \
  python blood/store/fuzz_store.py blood/dist/storecheck 1 150
```

`blood/verify.sh` runs it when `store/`, `package.lock` or `workspace.blood` changed (`SEED` and `STORE_FUZZ_N` pick the seed and count).
