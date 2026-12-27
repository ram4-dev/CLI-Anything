# net

The HTTP client the adapters share, built over `pkg/http`. It follows `requests` 2.32 for what the
Python harnesses use:

- `Request`: `method`, `url`, `headers`, `params`, `json`, `data` (forms), `files` (multipart),
  `body`, `auth` (`Basic`, `Bearer`, `Token` or an `Authorization` header), `timeout_ms`,
  `allow_redirects`, `max_bytes`. `params`, `json`, `data` take `kit.Value`, so adapter code passes
  the same values it already uses.
- `net.send(r)` buffers a reply (`Reply.status`, `headers`, `content_type`, `text`, `body`, `url`,
  `ok()`, `header()`, `json()`, `raise_for_status()`). `text` is decoded by the response charset
  (charset wins, text defaults to ISO-8859-1, JSON to UTF-8, invalid bytes to U+FFFD).
- `net.stream_lines(r, on_line)` calls `on_line` with each line as it arrives (no line ending)
  without buffering the whole answer. Non-2xx answers are buffered for the error message.
- `net.download(r, path)` streams a successful body to a file and never keeps it in memory.
- `net.Session.new()` keeps headers, default auth and cookies across the requests of one command;
  `Session.send`, `.stream_lines` and `.download` take the same `Request`.

Redirects match `requests`: at most 30, `303` and `302` rewrite every non-HEAD method to GET,
`301` rewrites POST to GET, `307`/`308` keep method and body, `Authorization` is dropped on a
change of host/scheme/port, and cookies from the session follow RFC 6265.

Errors are `Error.Connect { detail }`, `Error.Timeout` or `Error.Other { detail }`; details never
carry the URL's userinfo, auth headers or cookie values. A host that only speaks TLS 1.2 fails
here because Blood's TLS is TLS 1.3 only and unaudited.

Known differences, from `pkg/http` and from keeping credentials out of replies:

- `pkg/http` serializes header text as UTF-8, while `requests` sends header values as latin-1;
  non-ASCII header values therefore reach a server differently. ASCII headers match.
- A raw `body` (or `data` string) with no `Content-Type` gets `pkg/http`'s default
  (`application/octet-stream` for bytes); `requests` sends no Content-Type.
- Userinfo in a URL becomes Basic auth and is removed from `Reply.url`, so neither `.url` nor an
  error message carries the password. `requests` keeps it in `Response.url`.
