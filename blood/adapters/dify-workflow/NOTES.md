# dify-workflow

## Different from Python on purpose

| Command | Python | Blood |
|---|---|---|
| upstream succeeds and writes on stderr | drops it | prints it on stderr after stdout, keeping the warning (terminal codes stripped when not a terminal) |
| upstream found as a Python module | asks the interpreter running the wrapper | asks `python3` (then `python`) on PATH whether `dify_workflow` is importable; otherwise the same install guidance |

## Defects kept for compatibility

- The wrapper never interprets forwarded arguments: every upstream failure becomes `Error: <message>` with exit code 1, and when upstream writes both streams on failure only stderr (or stdout if stderr is empty) is kept, trimmed.
- No timeout on the upstream command: if it never exits, both versions wait forever.
- Root `--version` with another argument the shared kit parser rejects (`--version --bad`, `--version nope`) exits 2 as that error, and `--version --help` prints help, instead of printing the version like Click's eager option; `--help=value` is treated as help instead of Click's `Option '--help' does not take a value.` That is the shared kit's parsing, not fixed here.

## Tried on the real thing

Upstream `dify-ai-workflow-tools` 0.1.1 cloned from https://github.com/Akabane71/dify-workflow-cli.git in a temporary venv with its own HOME: `list-node-types -j`, `guide -j`, `create -o w.yaml --template llm -j`, `validate -j`, `inspect` (plain and `-j`), `edit add-node`/`add-edge`/`remove-node`, `config set-model`/`add-variable`, `layout -j`, `export` (stdout JSON and `-o`), `import` to JSON, `diff` (matching and missing file) and `checklist`. Stdout, stderr and exit codes matched the Python wrapper, and the YAML/JSON files left by both were identical; upstream crashes and checklist failures went through both wrappers identically.
