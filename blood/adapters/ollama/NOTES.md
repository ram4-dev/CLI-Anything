# ollama

## Different from Python on purpose

None known.

## Defects kept for compatibility

- Python's `stream_to_stdout` ignores a `{"error"}` line during a streamed `generate text` and
  exits 0; Blood does the same for `generate text`, while `generate chat` reports the error as
  Python does.

## Tried on the real thing

Real server 0.40.19 with `smollm:135m` and `all-minilm:22m`: every command. Streaming now prints
as the server writes (checked against a local server that delays each chunk).
