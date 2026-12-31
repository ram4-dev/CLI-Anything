# net

The HTTP client the adapters share, built over `pkg/http`. It follows `requests` 2.32 where the
Python harnesses need it.

- `Request`: `method`, `url`, `headers`, `params` (a dict, a list of pairs, or a string), `json`,
  `data` (form fields), `files` (multipart), `body`, `auth` (`Basic`, `Bearer`, `Token` or an
  `Authorization` header), `timeout_ms` (`0`, the default, is no timeout as in requests),
  `allow_redirects`, `max_bytes` (`0`, the default, is no limit as in requests), `own_headers`
  (header names that go only to the requested server, see below). `params`, `json` and `data`
  take `kit.Value`.
- `net.send(r)` buffers a reply (`Reply.status`, `headers`, `content_type`, `text`, `body`, `url`,
  `ok()`, `header()`, `json()`, `raise_for_status()`). `text` is decoded by the response charset;
  without one, ASCII is ASCII, valid UTF-8 is UTF-8, BOM-marked UTF-16 is UTF-16, and the rest is
  ISO-8859-1.
- `net.stream_lines(r, on_line)` calls `on_line` with each line as it arrives (no line ending)
  without buffering the whole answer. Non-2xx answers are buffered for the error message.
- `net.download(r, path)` streams a successful body to a file and never keeps it in memory, with no
  size limit. Bytes go to `<path>.part` and are renamed onto `path` when the body ends, so a cut or
  timeout leaves no half file (requests leaves the partial file).
- `net.Session.new()` keeps headers, default auth and cookies across the requests of one command;
  `Session.send`, `.stream_lines` and `.download` take the same `Request`.
- `net.try_send(r)`, `net.try_stream_lines(r, on_line)` and `net.try_download(r, path)` (and the
  `Session.try_*` forms) return `Result<Reply, Failure>` instead of failing with `Error`.

## Failure phases

`Failure` says whether the request may have reached a server and where it failed:

```blood
match net.try_send(req) {
    .Ok(reply) => reply,
    .Err(f) => if f.maybe_sent {
        fail kit.runtime_error("the request may have reached the server: ${f.detail}")
    } else {
        fail kit.runtime_error("the request could not be sent: ${f.detail}")
    },
}
```

`maybe_sent` is false only when no byte of the request could have reached any server on any hop;
it is true for anything after the first hop, for a TLS error after the handshake, for a
cancellation, for a download that could not create its local file, and for a redirect loop.
`true` means `may have been sent`, not that it was: it is also true when no byte
reached a server, as after a reset during the TLS handshake, for a `POST`, `PUT` or `DELETE` on
a pooled connection the server had already closed, or when the scope was cancelled before
connecting. An adapter chooses its message or retries from `maybe_sent` alone. With `Client.Reactor`, `pkg/http`
retries a `GET` or `HEAD` whose pooled keep-alive connection drops before any reply byte on a
fresh connection, and does not say that it retried; a `Resolve` or `Connect` failure (including a
connect timeout) for those methods may belong to that retry, after the first request was already
received, so `net` reports `maybe_sent=true`. Repeating a `GET` or `HEAD` is safe. `phase` says where in that hop the
request failed (`Prepare` while building a hop, `Resolve` host name,
`Connect` TCP, `Tls` handshake, `Send` writing the request, `Response` waiting for the status line
and headers or planning a redirect after reading them, `Body` reading or decoding the body,
`Cancelled` when the scope was cancelled); it
does not promise whether the request arrived. A TLS error after the handshake (`at: Phase.Connected`)
is `Response` or `Body`, and cancellation is `Cancelled`, never `Prepare`.

- `hop`: the number of redirects followed before the request this failure is about; `0` is the
  first request, `1` the second hop. A redirect loop that exceeds 30 redirects fails on hop `30`.
- `timed_out`: true when a timeout ended that phase (`timeout_ms`); `detail` says the phase and
  what timed out.
- `bytes_read` and `expected_bytes`: for a body cut by `Content-Length`, the bytes read and the
  declared length, and `detail` has Python's `IncompleteRead(...)` counts. They are filled only
  with `http.Client.Reactor`; `ClientFetch` buffers the whole body inside `Client.open`, so a cut
  body arrives as `Phase.Response` with no counts (and so does a TLS failure after the headers).
  `maybe_sent` is still true in both.
- `url`: the server of the hop that failed (after redirects it is the redirect target, never the
  first URL), without credentials. For a failure before the first hop it is the requested URL,
  also without credentials, or empty when the address cannot be parsed. It keeps the query
  string, so a `?token=` stays in `url`; whoever displays `url` decides whether to strip the
  query.
- `Failure.as_error()` maps back to the old `Error` (`Connect` for resolve/connect/TLS, `Timeout`
  when timed out, `Other` otherwise), keeping its exact old details. The old `send`,
  `stream_lines`, `download` and `Session` methods keep their signatures and output.

`Request.own_headers` names the headers that go only to the requested server, such as `["x-api-key"]`.
Names match ASCII case-insensitively. On a redirect that changes host, scheme or port (the same rule
that drops `Authorization`), each named header is removed, and it stays removed on later hops even if
one comes back to the original server. With the list empty (the default) every header follows the
redirects as before. It applies to `send`, `stream_lines` and `download`, and to the `Session`
methods. It is an addition of `net`, a difference on purpose: in `requests`, a caller with an
`x-api-key` header has to strip it on redirects itself.

## What matches requests

- Query strings (including a text `params=` with a lone `%` sent as `%25`), JSON bodies, form
  bodies, `json` losing to `data` when both are given, multipart with WHATWG escaping of `"`, CR
  and LF in `name` and `filename`, empty `data={}` sending nothing.
- Basic, bearer and token auth, including userinfo in the URL (removed from the URL that is sent
  and from `Reply.url`).
- Redirects: at most 30, `303` and `302` rewrite every non-HEAD method to GET, `301` rewrites POST
  to GET, `307`/`308` keep method and body, `Authorization` and `Proxy-Authorization` are dropped on
  a change of host, scheme or port, cookies follow the jar.
- Session cookies (RFC 6265), decoded text by charset with Python's codec aliases (the single-byte
  codecs iso-8859-2..16, windows-1250..1258, cp437..874, koi8-r/u, mac-roman; UTF-8/16/32 variants;
  ASCII and Latin-1), and `raise_for_status()` with Python's `HTTPStatus` phrases. Explicit
  `utf-16-le/be` and `utf-32-le/be` keep their byte order and a leading BOM as U+FEFF, as Python's
  codecs do; only `utf-16` and `utf-32` read and strip the BOM. Repeated `Content-Type` headers
  are joined with `", "` for both `Reply.content_type` and text decoding, and the last `charset`
  parameter wins, as in `requests`' `get_encoding_from_headers`.
- Repeated response headers are joined with `", "` in `Reply.header()`, as in `requests`' headers,
  and every `Set-Cookie` header is stored in the cookie jar.
- Errors: `Error.Connect { detail }`, `Error.Timeout` and `Error.Other { detail }`, and `Failure`
  for the `try_*` calls. Details never carry the URL's userinfo, auth headers or cookie values.
  A host that only speaks TLS 1.2 fails here because Blood's TLS is 1.3 only and unaudited.

## Known differences

From `pkg/http`:

- Header text is serialized as UTF-8, where `requests` sends latin-1; ASCII headers match.
- `User-Agent` is `blood` (the default of `pkg/http`), where `requests` sends
  `python-requests/2.32.5`: net tells servers what it is instead of pretending to be requests.
  `parity/fake_net.py` leaves `user-agent` out of echoes for the same reason; a caller that needs
  another agent sets the header.
- A raw `body` (or `data` string) with no `Content-Type` gets `pkg/http`'s default
  (`application/octet-stream` for bytes); `requests` sends no Content-Type.
- `DELETE` and `OPTIONS` without a body send no `Content-Length`; `requests` sends `Content-Length: 0`.
- `data={"a": None}` sends `Content-Length: 0`; `requests` sends a chunked, empty body.
- `pkg/http` v0.0.24 does not expose the reason phrase the server sent, so `Reply.reason` and
  `raise_for_status()` use Python's `HTTPStatus` table: a server's custom phrase (or a non-standard
  code such as 599) reads differently from `requests`. It also reports a malformed response head
  only as a byte offset (`bad reply at byte N`) and an in-flight reset or timeout without saying
  whether the request body was still being sent, so `Failure.detail` names the offset (no raw
  status line) and `Failure.phase` treats a transport reset on a body of 16 KiB or more as `Send`,
  otherwise `Response`; a timeout on an upload the server never reads may arrive as `Response`, and
  pkg/http reports a TCP connect timeout and a TLS handshake timeout alike, so both are `Connect`.
  A transport drop during the TLS handshake is `Tls` when pkg/http labels it
  (`socket error during TLS handshake`); with either `Client.Reactor` or `ClientFetch` such a
  drop can also be reported as `Response`.
- `IncompleteRead` counts differ from `requests` in two cases: a cut chunked body reports
  `net`'s total decoded bytes read (where `http.client` reports the bytes of the unfinished chunk
  and how many more it expected, for example `3 bytes read, 13 more expected`), and a cut gzip
  body with `Content-Length` reports the decompressed bytes read (`requests` reports the compressed
  wire bytes against the declared length). `pkg/http`'s body handle hides chunk framing and wire
  bytes, so `net` reports total decoded bytes and leaves `expected_bytes` at 0 for a
  content-encoded body.

From this wrapper:

- Userinfo in a URL becomes Basic auth and is removed from `Reply.url`, so neither `.url` nor an
  error message carries the password. `requests` keeps it in `Response.url`.
- Basic auth credentials are encoded as latin-1; anything wider fails the request with
  `Error.Other` (`basic auth username or password is not latin-1`), where `requests` raises
  `UnicodeEncodeError`. The error never repeats the credential.
- Only the single-byte and UTF codecs listed above are supported. When a response names a multibyte
  Asian codec (Shift-JIS, EUC-JP, GBK, Big5 and so on), `requests` decodes it, because Python has
  those codecs, and `net` falls back to UTF-8 with U+FFFD. When no charset is sent, `requests` also
  guesses with charset_normalizer (or Debian's `chardet`) and can pick those codecs, while here it
  is ASCII, then valid UTF-8, then BOM-marked UTF-16, then ISO-8859-1; that guess is also what
  happens with no JSON/text type (for example `application/vnd.api+json`, octet-stream). None of
  the harnesses still to port receives those Asian codecs:
  the adapters that use `net` (adguardhome, exa, mermaid, minimax, novita, obsidian, ollama,
  seaclip, wiremock) talk JSON APIs in UTF-8, including the Chinese ones (minimax, novita).
- Cookies follow RFC 6265 rather than Python's `cookielib`: a cookie without `=`, a `Max-Age` that
  is not a number, and `Domain=localhost` are kept or dropped differently (`requests` keeps `c` and
  drops `b=1; Max-Age=abc`, and accepts `a=1; Domain=localhost` on localhost where `pkg/http`
  drops it). `pkg/http` caps 3000 cookies per domain (raised from its default 50); `requests` has
  no per-domain limit, so past 3000 cookies on one host the oldest are dropped here.
- A host with a trailing dot (`localhost.`): `Host` is sent without the dot and `Reply.url` keeps
  it, as `requests` does. When dialing, net also strips the trailing dot, so `127.0.0.1.` connects
  here; `requests` leaves it to the resolver, which resolves `localhost.` through hosts but fails
  for `127.0.0.1.`.
- `Location` with userinfo keeps no credentials; `requests` keeps them in `Response.url` too.
- Media types without a charset are matched case-sensitively like `requests`: `Text/Plain` is not
  `text`, so the bytes are guessed (ASCII, valid UTF-8, BOM UTF-16, ISO-8859-1) instead of
  ISO-8859-1. When no charset, `text` or `application/json` applies and the body is not ASCII,
  `requests` runs charset_normalizer (or Debian's `chardet`); here it is the documented fallback.
- `stream_lines(r, on_line)` splits lines on LF, CR and CRLF only, like `iter_lines()` with no
  arguments, and decodes each line as UTF-8 with replacement, as the harnesses do with the bytes
  (`minimax`/`novita` `.decode("utf-8")`, `ollama` `json.loads(line)`); a declared non-UTF-8
  charset is not applied to streamed lines.
- Cookie order can differ when `Domain=` is used: `cookielib` can send a host-only cookie before a
  domain cookie, RFC 6265's jar sends the longer-path or earlier-created one first.
