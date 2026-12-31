# rms

Port of `cli-anything-rms` (Teltonika RMS REST API) to Blood. The stand-in server is `parity/fake_rms.py`; the
comparison is `parity/cases/rms.py`.

## Different from Python on purpose

| Situation | Python | Blood |
|---|---|---|
| a device or resource id in a path (`devices get`, `logs get`, `location history`, ...) | — | escaped as one path segment (`/`, `?`, `%`, `.` and `..` never change the target) |
| config file with broken JSON or unreadable | `config set` overwrites it with a new object | refuses with a clear error and leaves the file untouched |
| session file with broken JSON or unreadable | `devices get`/`session clear` overwrite it | refuses before the request or write, leaving the file untouched |
| `HOME` unset, empty or not UTF-8 | uses the account folder, the current folder or surrogates | refuses with `HOME is not set and no home directory is available` / `HOME is not valid UTF-8` |
| interactive mode | REPL | refused with `kit.no_repl` (exit 2) |
| `--describe` | does not exist | Blood's own description |

## Pending

Common pieces not in place yet: Ctrl-C handling and output (#117) and saving person's files (#118). No signal
watcher, temporary files or own save path is written here; `kit.save_project` and `kit.start` are used as they are
today.
