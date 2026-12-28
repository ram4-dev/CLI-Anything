# pm2

## Different from Python on purpose

| Command | Python | Blood |
|---|---|---|
| no subcommand, `repl` | interactive mode | refuses with exit 2 (`kit.no_repl`) |
| `--describe` | does not exist | prints commands and parameters as JSON |

## Defects kept for compatibility

- `run_pm2` parses stdout as JSON only when `capture_json` is true and the exit code is 0; when the whole stdout
  isn't JSON it looks for the first `[`/`{` and the last `]`/`}` — a pm2 banner with brackets in the wrong order
  makes `jlist` answer an empty list instead of failing.
- `process describe` matches by `name` or `str(pm_id)`, so `describe 0` finds the process whose id is 0.
- `logs view --lines` is an Int with no range: a negative count goes to pm2 as it is.
- `lifecycle start --name ""` is the same as no name (`if name:` in Python).
- An uncaught exception (pm2 missing, output that isn't UTF-8, a broken binary, pm2 too slow) prints Python's
  traceback on stderr and exits 1, also with `--json`: the harness has no `except`.

## Tried on the real thing

`pm2` 7.1.4 installed with `npm install --prefix` in a temporary folder, with its own `PM2_HOME` there and a
`srv.js` that sleeps. `lifecycle start`, `process list`, `process describe`, `process metrics`, `logs view --lines`,
`logs flush`, `system save`, `system version`, `lifecycle restart`, `lifecycle stop` and `lifecycle delete` ran
through Blood and Python on the same daemon and printed the same lines (memory and cpu percentages differ between
any two runs); `pm2 kill` at the end left no process behind. `system startup` was not run on the real pm2.

## Not tested

- Ctrl-C: Python's `subprocess.run` lets the child run on and exits with KeyboardInterrupt; Blood's `run_bytes` does
  not forward SIGINT either, but no case drives a terminal.
- A pm2 that takes longer than the 30-second timeout: parity can't wait a minute per case, and the timeout result
  ("Command timed out after 30s: ...") is the one Python builds.
