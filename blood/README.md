# CLI-Anything in Blood (pilot)

Ports of the harnesses to [Blood](https://blood-lang.org), command by command compatible with the Python ones, which stay where they are. Blood is pre-alpha and its TLS is unaudited: don't use this with real credentials.

| Folder | What |
|---|---|
| `kit/` | Shared: Python-like values and JSON (`value`), Python's exceptions on them (`py`), the Click interpreter (`click`), the common startup and error envelopes of every `main` (`start`), Ctrl-C and watched output (`interrupt`), output (`emit`), ElementTree-like XML (`xml`) and the errors of broken documents (`xml_fault`), paths, files and programs (`files`), preview bundles (`bundle`), background programs that know their own process (`background`), locked live sessions replaced whole (`session`) |
| `net/` | HTTP as the Python harnesses use it: query parameters, headers, JSON, forms, multipart, auth, redirects, cookies, charset text, streaming lines and downloads, over `pkg/http` |
| `mcp/` | A client for MCP servers over stdio, one child process each; `tools/mcpcheck` tries it on any server |
| `store/` | SQLite (`bsqlite`), ZIP, YAML and TOML with Python's behavior; `store/fuzz_store.py` compares it with CPython |
| `adapters/NAME/` | One program each. `spec.blood` is generated from the Python CLI; `main.blood` and its siblings are written by hand |
| `parity/` | Runs the same commands through Python and Blood and compares stdout, stderr, exit codes and files; `net_parity.py` compares `net/` with `requests` against `fake_net.py`, request by request |
| `tools/` | `spec.sh NAME` regenerates a spec; `py.sh` runs any Python command of the comparison with the pinned packages and nothing else (see below); `fuzz_kit.py` compares the kit with CPython on random data, `check_sort.py` compares `kit.sorted_by` with `sorted` on every length 0..2000 and the merging shapes, `check_errors.py` compares the exception hierarchy and `Naming.label` with CPython, `fuzz_urls.py` the browser's URL check; `db_gc` trims the compiler stores (see below) |

`fuzz_kit.py` sends the same operations to CPython 3.12 and to `tools/kitcheck` (a small Blood program over `kit/`). For the operations of `kit/py.blood` it compares the answer or the exact `Class: message`; the values include texts, NaNs and infinities, `equal` compares as CPython's `json` decoder leaves them (one NaN object), `sorted` gets keys that are equal but of different types (0, False, 0.0), and `hash` is compared as what it accepts or refuses (`kit.hashable`), not as a hash value, which `kit` doesn't have. It counts every branch of its generator (each kind of number, text, bool, list, dict and each op) and fails if any never runs. `kit.pixels` is not compared: it clamps at ±10^15 where Python's `int()` doesn't, so that sums of coordinates can't overflow (openscreen's `NOTES.md`). `check_sort.py` compares `kit.sorted_by` with CPython's `sorted` on indices for every n from 0 to 2000 (distinct and reversed), two sorted runs of 32..79 keys with equal keys across ints and floats, equal keys that can be told apart, and incomparable types at every position. `check_errors.py` compares the exception hierarchy and `Naming.label` with CPython's `__mro__`. `io_test.py` checks on the built adapters that a failed write to stdout or stderr never exits 0; each adapter declares in `parity/cases/NAME.py` the commands, environment and own cases to run (`IO`; its format is in the header of `tools/io_test.py`, and a wrong declaration fails, saying why), so `io_test.py` doesn't name any adapter and new ports don't edit it. `tools/io_test_test.sh` proves the checks of a declaration and the refusal of wrong ones, `tools/parity_test.sh` proves `parity.py` fails when the two sides differ, `tools/verify_test.sh` proves which adapters `verify.sh` runs, and `tools/verify_runtime_test.sh` proves `verify.sh` stops its adapters and cuts a hung `io` check; `verify.sh` runs all four. `/dev/full` doesn't exist on macOS, so there it runs only the closed-pipe checks.

### Background processes and live sessions
`kit.process_state(record)` classifies the `poller` record of a live session in one place; `preview live status`,
`preview live start` and `preview live stop` read it:

| State | Record | `status` running | `live start` | `live stop` |
|---|---|---|---|---|
| `Ours` | `pid` alive and full command line ending `preview live monitor --session-dir <this folder>` (the folder resolved on both sides: links, `.`, `..`, trailing slash, relative against `/proc/<pid>/cwd`; exact text when either can't be resolved); without a folder given, its own marker (`process_start_pid` is that pid and `process_start` is its current start) | `true` | doesn't launch | signals it (checks command line again right before) |
| `Unmarked` | `pid` alive without an own marker whose command line can't be read or checked (on Linux it can't be read) and isn't a poller of this session | `false` | counts busy; doesn't launch | leaves it, `terminated:false` + `warning` |
| `Reused` | own marker for that pid, or on Linux a readable command line that doesn't name this folder (the pid number now belongs to another program), or the process at the pid isn't this folder's poller (another start, or its command line doesn't name this folder, as when a session folder is copied) | `false` | launches a new one | leaves it, no warning |
| `Dead` | `pid` not alive | `false` | launches a new one | nothing |

The marker is the pair `process_start` + `process_start_pid`; a poller heartbeat writes both together with `pid`.
The command-line check compares the options exactly and the session folder as a resolved folder, so a poller whose argv
went through a link (a `.cli-anything` or `<root-dir>/blender` link, for example) is still this session's poller, and a
valid marker copied with the session folder doesn't claim another session's poller.
On macOS `ps` joins the arguments with spaces and prints them through `strvis(VIS_TAB|VIS_NL|VIS_NOSLASH)`; it is asked for a UTF-8 locale, and the folder is compared with its raw text and its escaped forms (`M-C`, `\011`, `\012`, and the short `\t`/`\n`). A folder that begins or ends with a space, or whose escaped text is itself another existing folder that resolves elsewhere, can't be told apart and gets no signal.
`kit.append_trajectory` is a read-modify-write: a caller that needs serialization takes `kit.lock_folder(session_dir)`
around it; Blender's `publish` does, OpenScreen's `capture` doesn't. Files the tool owns (`session.json`, trajectories,
`manifest.json`, `summary.json`, `poller.log` and OpenScreen session records) are read with `kit.read_owned`: a final
link, in a chain or broken, counts as absent. On write they use `kit.write_owned`/`kit.open_owned`: a regular file is
replaced whole keeping its mode, a final link is replaced by an own file and its target is left untouched. The project
folder, `.cli-anything`, `previews`, `--root-dir` and a session folder may be links or lie behind one; when looking for
preview bundles, a subfolder that is a link is not entered. `kit.save_project` writes a project file the person names: it makes the parent folders and
follows a final link, writing through it. Both refuse a read-only regular file with `PermissionError`, a folder with
`IsADirectoryError`, leave the file untouched when they fail, and give new files mode 0666 narrowed by the umask; a
file with no read permission but write permission (0200) is replaced. When the folder won't take a new file (a writable
file in a read-only folder) or the target isn't a regular file, they write in place instead of replacing whole, which
is not atomic. `kit.write_new` holds the rules for a file the person names, including following a link chain to 40 hops
(`ELOOP`).
Replacing a file whole breaks its hard links, makes the new file belong to the current user and group, and keeps only the 0777 permission bits (the setgid bit is lost).
`kit.lock_folder` blocks with no deadline and, where folders can't be locked, proceeds as the Python harness does.
Stopping a background child signals that pid only, not the children it already launched: a render a poller started can
keep running until it finishes, as in Python and the base branch.
New files that Harnesses create whole (`session.json`, trajectories, manifests, summaries, poller logs) are born with mode 0666 narrowed by the umask
(0644/0664 as Python's `open`), and keep their mode when replaced; a SIGKILL during that whole-file replacement can
leave a hidden `.<name>.blood-tmp-*` sibling behind; the target stays complete and nothing cleans the temp automatically.

### Ctrl-C and output
`kit.start_watched` (used today only by `exa` and `adguardhome`) opens the run's one SIGINT watcher before parsing and
keeps it until the last byte is written, including `--help`, `--version` and usage errors. `kit.start` stays as in
`origin/blood`: it touches no signal and no SIGXFSZ, so an adapter that still runs its own watcher or launches
programs keeps working as before. Ctrl-C prints `\nAborted!\n` on stderr and leaves 1, like Click. In the body,
`inv.interrupted()` asks before each request; `inv.cancelable({ tok => ... })` runs an operation whose task-scope
token is cancelled on Ctrl-C; `inv.read_line()` reads stdin and `inv.read_text(path)` reads a file, both stopping on
Ctrl-C (also a FIFO with no writer yet). A body that finishes a save after `inv.interrupted()` is allowed to finish;
its outcome is replaced by the abort. When SIGINT was already ignored at start (read once with `sigaction`, without
changing its disposition), it stays ignored; a blocked SIGINT is not ignored and its pending signal is read. Output
is written in chunks only when poll says the descriptor is writable, so a full pipe or unread terminal never holds
Ctrl-C, without losing or repeating bytes; on a full terminal `\nAborted!\n` waits up to one second in total for
room, so a reader gets it and nobody reading never holds the exit; the exit codes for `/dev/full` and closed pipes
stay 120 and 1 as before.
An adapter switches to `kit.start_watched` when every wait is inside `inv.cancelable` (or `read_line`/`read_text`),
its own watcher is gone, and it launches no programs until #119 (a child inherits the ignored SIGXFSZ, and
`cancelable` does not cut a child's wait). `tools/ctrlc_test.py` (after building `dist/kitcheck`) checks the contract
with `KITCHECK_CTRLC_PROBE=1` (sending SIGINT only after a fact says the probe is in the wait, such as
`/proc/PID/wchan` showing it asleep), and runs the same checks against `tools/ctrlc_ignored.sh` (the same program
with SIGINT ignored), where every aborting check fails; `verify.sh` runs it and it takes under a minute.
`tools/ctrlc_mutations.sh` builds four broken versions of the piece (no cancellation while an operation runs,
`read_line` not watching Ctrl-C, `cancelable` without its check before or after the operation) and shows each
one fails. With stdout inherited non-blocking, the watched writer writes every byte (the origin branch exited 120).
The cancelable pipe is created `O_CLOEXEC` on Linux; macOS has no `pipe2`, so there it uses `pipe` and a child
started during the operation can inherit the descriptors. A SIGINT that arrives after the last byte is written and
before the process exits can still end it with -2 (the default action once the watcher closes); it is rare (about
1% with one signal timed at the end) and does not change the output already printed.

A failed write to stdout or stderr never exits 0. `kit.echo`, `kit.echo_err` and `kit.write_raw` write with the no-SIGPIPE calls, so a closed reader comes back as `IoError` instead of killing the process; `kit.start`, `kit.write_done`, `kit.leave` and `kit.report` return the write error's code instead of the command's, and so do the direct writes of ollama (live stream), openscreen and browser. The code follows the Python harnesses on Linux, plain and `--json`, with the real commands:

| where | Python | Blood |
|---|---|---|
| stdout on `/dev/full` (ENOSPC) | 120 | 120 |
| stderr on `/dev/full` on an error | 120 | 120 |
| stdout closed pipe (`EPIPE`) | 1 with `click.echo`; obsidian, drawio and openscreen plain print an error and give 120 | 1 |
| stderr closed pipe on a usage error | 120 | 120 |
| stderr on `/dev/full` or a closed pipe when nothing is written to it | 0 | 0 |
| ollama live stream on `/dev/full` / closed pipe | 120 / 1 | 120 / 1 |

(One difference: browser's missing-dependency message on a closed stderr pipe is 1 in Python and 120 here, like any other stderr write.)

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

The Python that compares against Blood is always `tools/py.sh python ...`: an isolated `uv run` with Python 3.12 and only the packages pinned by `tools/requirements.txt`, plus any requirements file passed with `--with FILE`. Neither the system's packages (Debian's `dist-packages`), nor a virtual environment active in the shell, nor a `.venv` in the folder reach the harness, even when uv falls back to the system's Python. The scripts that compare (`parity.py`, `net_parity.py`, `fuzz_kit.py`, `check_sort.py`, `check_errors.py`, `io_test.py`, `fuzz_urls.py`, `gen_spec.py`, `check_specs.py`, `blender_real.py`) call `tools/py_iso.py` first and re-run themselves through `tools/py.sh` if the Python that started them was not isolated. `tools/py_test.sh` proves it; `verify.sh` runs it.

```bash
tools/py.sh python parity/net_parity.py dist/netcheck              # Python 3.12 + tools/requirements.txt only
tools/py.sh --with PATH/requirements.txt python PATH/fuzz_thing.py  # also the packages of that requirements file
tools/py.sh --pythonpath "../NAME/agent-harness" python tools/gen_spec.py ...  # only what needs to import a harness
```

`--with FILE` can be repeated (a tool with its own `requirements.txt`, like `tools/spec.sh` does for an adapter's) and takes a path relative to the folder you run `py.sh` from. `--pythonpath DIR` sets `PYTHONPATH` to `DIR` and is the only way to add a folder besides `--with`; any `PYTHONPATH` inherited from the shell is dropped. `py_iso.ensure(*with_files, pythonpath=None)` takes the same extra requirements files so a script started by hand re-runs itself with them.

`parity/blender_real.py` renders with real Blender through both versions and compares pixels.

Pilot results: [PILOT.md](PILOT.md).

`tools/tmpdir.py` picks the folder for temporary files: `$TMPDIR` when set, else `/tmp` if it has room and isn't a tmpfs, else `~/.cache/cli-anything-blood/tmp`; `verify.sh` exports it as `TMPDIR`.

Not ported on purpose: the interactive mode. Behavior changed on purpose: [DIFFERENCES.md](DIFFERENCES.md) and each `adapters/NAME/NOTES.md`.

## Porting a harness
1. Add `adapters/NAME/package.blood` (copy `ollama`'s; drop `net` and `http` if it makes no requests) and run `tools/spec.sh NAME`. Parameters, help and usage errors now work.
2. Write `main.blood`: hand `SPEC` and a `kit.Naming` (the root flag that asks for JSON, and how this harness names each class of error) to `kit.start`, which parses the command line, answers `--help` and `--describe`, runs the body, prints what it returns and reports what failed. Order matters: Click runs the root callback before it reads the subcommand, so `inv.ready()` stays inside the body, after it.
3. Write `parity/cases/NAME.py` covering every command with and without `--json`, its errors, and files left behind, and declare its `IO` (commands, environment and own write-failure cases). Mask only what really changes between runs; ids that other places refer to go in `IDS`, which keeps them distinct. A case in `ACCEPTED` carries a check that the difference is the one meant; `parity/cases/_checks.py` has ready ones for the interactive mode that isn't ported and for `--describe`.
4. Then try it on the real application. Equal to Python is not the same as right: list what you fix in `adapters/NAME/NOTES.md`.

### A complete adapter
The `main.blood` of a small harness, `cli-anything-greet --json hello [-n NAME] [-c COUNT]` and `add NAME`, with its `SPEC` from `tools/spec.sh`; this exact file, with that spec and package, was built and run before it was written here:

```blood
/// cli-anything-greet: the smallest complete adapter: the spec, the naming, one command each.
namespace greet

/// What the commands do. `Fail` is an exception the harness reports; `kit.Exit` leaves with a code.
fn run(inv: kit.Invocation, js: bool) -> str fails { kit.Fail, kit.Exit } {
    match inv.path {
        "hello" => {
            let name = inv.text("name")
            let count = inv.int("count")
            if count < 1 { fail kit.value_error("--count must be positive") }
            if js { return kit.render(kit.dict([("greeting", kit.text("hello, $name")), ("count", kit.int(count))]), "", true) }
            let out = ""
            for _ in 0..count.to_u64() { out.push("hello, $name\n") }
            out
        },
        "add" => {
            let name = inv.text("name")
            if name.is_empty() { fail kit.runtime_error("no name to add") }
            kit.render(kit.dict([("added", kit.text(name))]), "Added: $name", js)
        },
        _ => fail kit.no_repl(inv.prog),
    }
}

/// How this harness names errors in JSON and on stderr (`handle_error` in its Python CLI).
fn naming() -> kit.Naming {
    kit.Naming { json_flag: "use_json", renames: [("RuntimeError", "runtime_error")], keep: ["ValueError", "IndexError"] }
}

/// The run inside the common startup: what to print, or the failure the harness reports.
fn serve(inv: kit.Invocation, js: bool) -> Result<kit.Outcome, kit.Fail> needs { std.sys.Stdio } {
    inv.ready() catch { e => return .Ok(kit.Outcome.Leave { exit: e }) }
    try { .Ok(kit.Outcome.Done { out: run(inv, js)? }) } catch {
        kit.Fail { kind, message } => .Err(kit.Fail { kind, message }),
        kit.Exit { code, out, err } => .Ok(kit.Outcome.Leave { exit: kit.Exit { code, out: out.clone(), err: err.clone() } }),
    }
}

pub fn main() -> u8 {
    provide { std.sys.Host } {
        kit.start(SPEC, naming(), { (inv: kit.Invocation, js: bool) -> Result<kit.Outcome, kit.Fail> => serve(inv, js) })
    }
}
```

In the Python harness of that example, `--json` is the root flag `use_json`, a `RuntimeError` is called
`runtime_error` in JSON, and a `ValueError` or `IndexError` (or a subclass such as `JSONDecodeError`) keeps its
own name; any other class would be `unexpected` with the line `Unexpected error: ...`. Each adapter's `NOTES.md`
says how it names errors on stderr and in JSON (its `kit.Naming`).

`kit.Naming.label` follows Python's `except` with subclasses: a class in `renames` or `keep` also covers its
subclasses (`JSONDecodeError` and `UnicodeDecodeError` under `ValueError`, `FileNotFoundError`, `PermissionError`
and the rest under `OSError`); a `keep` match reports the real class name, a `renames` match the renamed word. The
hierarchy (`kit.python_parent`) is CPython 3.12's for the builtins and the `json`, `subprocess`, `xml.etree`,
`defusedxml` and `requests` classes harnesses report (not `ExceptionGroup`, which has two bases);
`tools/check_errors.py`, run by `verify.sh`, compares the parent chain and 632 `Naming.label` answers with CPython.

The Python exceptions over values that came from a file (a member that isn't a dict, a string where a list was
expected, `a < b` over mismatched types, `int("x")`, division by zero...) are `kit.get`, `kit.member`, `kit.nth`,
`kit.size`, `kit.each`, `kit.less`, `kit.more`, `kit.equal`, `kit.to_int`, `kit.to_float`, `kit.divide` and the
rest of `kit/py.blood`: they fail with Python's class and words. `kit.str_repr` (and so every message that quotes a
value) calls `str.isprintable()` of Python 3.12's Unicode 15.0, from the table in `kit/printable.blood`; a scalar
the table doesn't know is escaped as unprintable, which is what CPython does for the unassigned code points of
that version. `kit.pixels`, used only for openscreen coordinates, stops at ±10^15 where `int()` doesn't (see its
`NOTES.md`).

### Blood notes learned here
- Print with `kit.echo` and `kit.echo_err`: Click drops the terminal codes that come with the data unless it writes to a terminal. Where Python uses `sys.stdout.write` instead of `click.echo` (ollama's streamed answer), return the text in `Outcome.Done.raw` or call `kit.write_raw`: the codes stay.
- A `linear` value in an `Option` field can't be overwritten: `std.mem.replace` it and close what comes out.
- `match` and `is` can't mutate what they look at. Edit nested values with `v.edit("key") { mut x => ... }`, `v.edit_item(i) { mut x => ... }`, or copy with `at`, change and `set` back (position is kept).
- `Value.at` and `items` return copies; a missing member is `Null`.
- `(try f()) is .Ok(x)` tests one failure; `let x: Option<T> = try f()` drops several. In a `catch`, `_ => ?` passes the rest on.
- A slice of a temporary escapes: name it first, and `.clone()` slices you keep.
- `std.sys.Fs.stat` doesn't follow links: use the kit's `is_file`, `is_dir`, `exists`.
- Project files edited by hand hold values of any type: `kit/py.blood` has `kit.get`, `kit.member`, `kit.size`, `kit.less`, `kit.sorted_by` and the rest with Python's exceptions.
- `blood guide TOPIC` explains the language; compiler messages say how to fix things.
- A closure type can only forward an open failure row (`fails E`): a callback that returns `Result<T, Fail>` and a generic `<E>` over the other failures in it is how `kit.start` lets a body fail with its own `kit.Fail` values. A named `fn` can't be passed where a closure is expected; write `{ x => f(x) }`.
- Testing `kit.start`: `provide { std.sys.MemFs, std.sys.Stdio.Capture, std.sys.Env.Test }`, set the arguments with `std.sys.Env.Test.push_arg("...")` and read `std.sys.Stdio.Capture.stdout_text()` / `stderr_text()`; `kit/start_tests.blood` does it.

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
