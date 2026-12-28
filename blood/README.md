# CLI-Anything in Blood (pilot)

Ports of the harnesses to [Blood](https://blood-lang.org), command by command compatible with the Python ones, which stay where they are. Blood is pre-alpha and its TLS is unaudited: don't use this with real credentials.

| Folder | What |
|---|---|
| `kit/` | Shared: Python-like values and JSON (`value`), the Click interpreter (`click`), output and errors (`emit`), ElementTree-like XML (`xml`) and the errors of broken documents (`xml_fault`), paths, files and programs (`files`), preview bundles (`bundle`) |
| `net/` | HTTP as the Python harnesses use it: query parameters, headers, JSON, forms, multipart, auth, redirects, cookies, charset text, streaming lines and downloads, over `pkg/http` |
| `mcp/` | A client for MCP servers over stdio, one child process each; `tools/mcpcheck` tries it on any server |
| `adapters/NAME/` | One program each. `spec.blood` is generated from the Python CLI; `main.blood` and its siblings are written by hand |
| `parity/` | Runs the same commands through Python and Blood and compares stdout, stderr, exit codes and files; `net_parity.py` compares `net/` with `requests` against `fake_net.py`, request by request |
| `tools/` | `spec.sh NAME` regenerates a spec; `py.sh` runs any Python command of the comparison with the pinned packages and nothing else (see below); `fuzz_kit.py` compares the kit with CPython on random data, `fuzz_urls.py` the browser's URL check; `db_gc` trims the compiler stores (see below) |

```bash
. blood/env.sh          # downloads the pinned compiler once, checks it, sets its caches and trims the old ones
blood/build.sh NAME     # dist/cli-anything-NAME
blood/parity/run.sh NAME [-k TEXT] [-v] [-j N]
blood/verify.sh [NAME...]   # everything a change must pass; without names, what changed since origin/blood
```
Each checkout gets its own compiler store in `~/.cache/cli-anything-blood/db/<number>`. A store remembers the checkout
it belongs to (`.checkout`) and when it was last used (`.used`), and how recently it was used is the newest of `.used`,
the store folder and its direct entries, so a store a build is writing to is never taken for old, even when it comes
from before this change or its shell loaded `env.sh` days ago. Sourcing `blood/env.sh` records both for its own store
and starts `tools/db_gc`, a bash program of its own with an empty environment (only `BLOOD_DB_TTL_H` and
`BLOOD_DB_MAX_GB` pass), so no option, variable or function of the calling shell reaches it. `db_gc` runs at most once
an hour per cache (a `.db_gc.stamp` in the cache folder), under a `.db_gc.lock`, so the loads in between only record
their store and return. When it runs it removes the stores of checkouts that are gone, the ones unused for more than
`BLOOD_DB_TTL_H` hours (24 by default), and the oldest ones while the total passes `BLOOD_DB_MAX_GB` gigabytes (4 by
default, decimals allowed). It never removes the store of the shell loading it, nor one a running `blood` holds:
before each store goes it reads the process list again (a `blood --db` with an absolute or relative path, a link or
`//`), and the store's date and checkout again, so a store just used stays; then the store is renamed to
`db/.trash.<pid>.<time>` and removed, so a build that starts at that moment does not find it, and a leftover `.trash`
of a run that is gone is removed on the next trim. A date that cannot be read or does not look real (before 2001,
ahead of the clock, or longer than 12 digits) is not trusted: the store stays, and when in doubt nothing goes. A `db/`
that is a link is left alone. Without `ps` and `/proc` (a very small container) it removes nothing and says so on
stderr. The limits compare wall-clock times, so a clock that jumps forward by more than the limit makes fresh stores
look old. `tools/db_gc_test.sh` proves all this in bash and zsh; `verify.sh` runs it.

Needs `uv` and Clang 16+. Agents: read [AGENTS.md](AGENTS.md).

The Python that compares against Blood is always `tools/py.sh python ...`: an isolated `uv run` with Python 3.12 and only the packages pinned by `tools/requirements.txt`, plus any requirements file passed with `--with FILE`. Neither the system's packages (Debian's `dist-packages`), nor a virtual environment active in the shell, nor a `.venv` in the folder reach the harness, even when uv falls back to the system's Python. The scripts that compare (`parity.py`, `net_parity.py`, `fuzz_kit.py`, `fuzz_urls.py`, `gen_spec.py`, `check_specs.py`, `blender_real.py`) call `tools/py_iso.py` first and re-run themselves through `tools/py.sh` if the Python that started them was not isolated. `tools/py_test.sh` proves it; `verify.sh` runs it.

```bash
tools/py.sh python parity/net_parity.py dist/netcheck              # Python 3.12 + tools/requirements.txt only
tools/py.sh --with PATH/requirements.txt python PATH/fuzz_thing.py  # also the packages of that requirements file
tools/py.sh --pythonpath "../NAME/agent-harness" python tools/gen_spec.py ...  # only what needs to import a harness
```

`--with FILE` can be repeated (a tool with its own `requirements.txt`, like `tools/spec.sh` does for an adapter's) and takes a path relative to the folder you run `py.sh` from. `--pythonpath DIR` sets `PYTHONPATH` to `DIR` and is the only way to add a folder besides `--with`; any `PYTHONPATH` inherited from the shell is dropped. `py_iso.ensure(*with_files, pythonpath=None)` takes the same extra requirements files so a script started by hand re-runs itself with them.

`parity/blender_real.py` renders with real Blender through both versions and compares pixels.

Results of the first six: [PILOT.md](PILOT.md).

Not ported on purpose: the interactive mode. Behavior changed on purpose: [DIFFERENCES.md](DIFFERENCES.md) and each `adapters/NAME/NOTES.md`.

## Porting a harness
1. Add `adapters/NAME/package.blood` (copy `ollama`'s; drop `net` and `http` if it makes no requests) and run `tools/spec.sh NAME`. Parameters, help and usage errors now work.
2. Write `main.blood`: `kit.parse(SPEC, argv)`, the root callback's work, `inv.ready()?`, then `match inv.path`. Order matters: Click runs the root callback before it reads the subcommand.
3. Write `parity/cases/NAME.py` covering every command with and without `--json`, its errors, and files left behind. Mask only what really changes between runs; ids that other places refer to go in `IDS`, which keeps them distinct. A case in `ACCEPTED` can carry a check that the difference is the one meant.
4. Then try it on the real application. Equal to Python is not the same as right: list what you fix in `adapters/NAME/NOTES.md`.

### Blood notes learned here
- Print with `kit.echo` and `kit.echo_err`: Click drops the terminal codes that come with the data unless it writes to a terminal.
- A `linear` value in an `Option` field can't be overwritten: `std.mem.replace` it and close what comes out.
- `match` and `is` can't mutate what they look at. Edit nested values with `v.edit("key") { mut x => ... }`, `v.edit_item(i) { mut x => ... }`, or copy with `at`, change and `set` back (position is kept).
- `Value.at` and `items` return copies; a missing member is `Null`.
- `(try f()) is .Ok(x)` tests one failure; `let x: Option<T> = try f()` drops several. In a `catch`, `_ => ?` passes the rest on.
- A slice of a temporary escapes: name it first, and `.clone()` slices you keep.
- `std.sys.Fs.stat` doesn't follow links: use the kit's `is_file`, `is_dir`, `exists`.
- Project files edited by hand hold values of any type: `adapters/openscreen/py.blood` has `get`, `[]`, `len`, `<` and `sorted` with Python's exceptions.
- `blood guide TOPIC` explains the language; compiler messages say how to fix things.

## Compiled programs

`.github/workflows/blood-build.yml` runs on demand (Actions "Run workflow", or `gh workflow run blood-build.yml -R ram4-dev/CLI-Anything --ref blood`) and compiles every adapter on macOS arm64, Linux x86-64 and Linux arm64. Each platform is a workflow artifact named `cli-anything-blood-<platform>` holding `cli-anything-blood-<platform>.tar.gz` and its `.sha256`. They are not releases or packages, and GitHub deletes workflow artifacts after 90 days.

The programs are not signed or notarized. macOS shows a warning the first time one downloaded from the internet is run; signing and publishing releases is a separate decision.

### Download

```sh
gh run list -R ram4-dev/CLI-Anything --workflow blood-build.yml --status success
gh run download -R ram4-dev/CLI-Anything <run-id>
cd cli-anything-blood-linux-x86_64
sha256sum -c cli-anything-blood-linux-x86_64.tar.gz.sha256   # shasum -a 256 -c on macOS
tar xzf cli-anything-blood-linux-x86_64.tar.gz
./cli-anything-blood-linux-x86_64/cli-anything-ollama --help
./cli-anything-blood-linux-x86_64/cli-anything-ollama --describe
```

Each archive holds every `cli-anything-<name>` program, `SHA256SUMS` (checksums of the archive's files), `LICENSE` (this repository, Apache-2.0), `LICENSE-BLOOD` and `THIRD-PARTY-NOTICES.md` (Blood, MIT, and what it includes), `UNICODE-LICENSE.txt` and `COMMIT` (the source commit).

They are built with `BLOOD_CPU=generic` and `BLOOD_NO_RELR=1`. Linux x86-64 programs need any x86-64 CPU (baseline x86-64, SSE2; no AVX2), and Linux arm64 programs need any ARMv8-A CPU (no LSE or dot product). macOS arm64 programs need macOS 15 or newer on Apple Silicon. Linux programs are built on Ubuntu 24.04 and need glibc 2.34 or newer.
