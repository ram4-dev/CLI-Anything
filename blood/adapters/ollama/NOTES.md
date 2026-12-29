# ollama

## Different from Python on purpose

None known.

### Error names

- JSON flag: `use_json`.
- In JSON: `RuntimeError` as `runtime_error`; `ValueError`, `IndexError` and their subclasses as their own names
  (`JSONDecodeError`, `UnicodeDecodeError`...).
- Unknown class in Blood: its own name, `Error: ...` on stderr.
- In Python: `handle_error` has no `except Exception`: an unknown class is an uncaught traceback on stderr
  (`Error: ...` with its name is what Blood did before and still does).

## Defects kept for compatibility

- Python's `stream_to_stdout` ignores a `{"error"}` line during a streamed `generate text` and
  exits 0; Blood does the same for `generate text`. `generate chat` reports any `error` chunk as
  Python does, even when it also carries a `message`.

## Tried on the real thing

Real server 0.40.19 with `smollm:135m` and `all-minilm:22m`: every command. `pull` draws the
progress bar; streamed output and stream error chunks match the Python harness against
`parity/fake_ollama.py` (the first-line-early check used a local test script that delays each
chunk, not this server).
