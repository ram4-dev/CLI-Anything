# intelwatch

## Different from Python on purpose

| Command | Python | Blood |
|---|---|---|
| `--describe` as the only argument | forwards it to `npx intelwatch` | answers Blood's own description, like every adapter; `--describe` with anything else is forwarded |
| `npx` present but not runnable (not executable, or a folder) | uncaught `PermissionError` with a Python traceback | same exit code and last line, with `Traceback (most recent call last):` and the class, without Python's stack frames |

`--json` is not this harness's flag: it is forwarded to `npx intelwatch` like every other argument. The red color
of the missing-`npx` message follows `click.secho`: kept on a terminal, dropped when stderr isn't one.

### Error names

- JSON flag: none (`--json` goes to npx).
- In JSON: none (it only forwards).
- Unknown class in Blood: `Traceback (most recent call last):` and the class on stderr.
- In Python: the same.

## Defects kept for compatibility

- When `npx` is on PATH but can't be run (not executable, or a folder), Python crashes with a traceback instead
  of showing the friendly missing-`npx` message; Blood copies that.

## Tried on the real thing

Node.js 24.23.0 and npx 11.21.3, with a local `node_modules/.bin/intelwatch` script in a temporary folder
(`npm_config_offline=true`, nothing fetched): the same arguments, stdin, output and exit code 7 as Python. The npm
package `intelwatch` itself was not tried; `parity/fake_intelwatch.py` covers what is forwarded.
