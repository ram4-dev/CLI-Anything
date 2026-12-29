# pm2

## Different from Python on purpose

| Command | Python | Blood |
|---|---|---|
| no subcommand (`--json` alone too) | opens the interactive REPL and exits 0 | refuses with `kit.no_repl`: one line on stderr, nothing on stdout, exit 2 |
| `--describe` | does not exist: exit 2, `No such option: --describe` | prints commands and parameters as JSON, exit 0 |
| `logs flush ""` | `if name:` reads it as no name: flushes every process' logs, silently | refused with exit 1 and a line on stderr asking for a name or no argument; nothing is flushed. `logs flush` without a name still flushes all |
| pm2 lookup with an empty `PATH` entry (an empty `PATH`, or one ending in `:`) | `shutil.which` reads an empty entry as the current folder; `_augmented_path` always leaves a trailing `:`, so a `pm2` in the folder the harness was called from runs | `find_pm2` skips empty entries: only a `pm2` in a named folder of `PATH` (or one of the added install folders) runs; otherwise "pm2 not found" |

## Defects kept for compatibility

- `run_pm2` parses stdout as JSON only when `capture_json` is true and the exit code is 0; when the whole stdout
  isn't JSON it looks for the first `[`/`{` and the last `]`/`}` — a pm2 banner with brackets in the wrong order
  makes `jlist` answer an empty list instead of failing.
- `process describe` matches by `name` or `str(pm_id)`, so `describe 0` finds the process whose id is 0.
- `logs view --lines` is an Int with no range: a negative count goes to pm2 as it is, and a number past 64 bits is
  passed on whole (`99999999999999999999`, not clipped).
- `lifecycle start --name ""` is the same as no name (`if name:` in Python).
- `process describe` with a closed stderr pipe leaves 1 (its `sys.exit(1)` after `click.echo`), where a usage error
  leaves 120.
- An uncaught exception (pm2 missing, output that isn't UTF-8, a broken binary, pm2 too slow) prints Python's
  traceback on stderr and exits 1, also with `--json`: the harness has no `except`.

## Tried on the real thing

`pm2` 7.1.4 installed with `npm install --prefix` in a temporary folder, with its own `PM2_HOME` there and a
`srv.js` that sleeps. `lifecycle start`, `process list`, `process describe`, `process metrics`, `logs view --lines`,
`logs flush`, `system save`, `system version`, `lifecycle restart`, `lifecycle stop` and `lifecycle delete` ran
through Blood and Python on the same daemon and printed the same lines (memory and cpu percentages differ between
any two runs); `pm2 kill` at the end left no process behind. `system startup` was not run on the real pm2. The temporary install
in `/tmp/pm2-real` was removed after checking no process of it was left.

## Not tested

- Ctrl-C: Python's `subprocess.run` lets the child run on and exits with KeyboardInterrupt; Blood's `run_bytes` does
  not forward SIGINT either, but no case drives a terminal.
- A pm2 that takes longer than the 30-second timeout: parity can't wait a minute per case, and the timeout result
  ("Command timed out after 30s: ...") is the one Python builds.
- A `pm2` whose owner may not execute it (mode 0610): Blood asks `/bin/sh`'s `test -x` so it skips it like Python's
  `os.access`; parity covers it, but only a shell with the same owner rules answers the same.
