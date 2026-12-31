"""A deterministic stand-in for Teltonika RMS's REST API.

The base URL picks a mode: `http://127.0.0.1:PORT` answers with a realistic device listing that echoes the
request (method, path, raw query, parsed body, auth scheme and hashes of the secrets, never the secrets).
`http://127.0.0.1:PORT/m/<mode>` picks an answer shape (error status, broken body, cut connection...).
"""
import hashlib, http.server, json, re, socket, struct, sys, time, urllib.parse

SECRET_KEYS = ("password", "api_token", "token", "secret")

def digest(s):
    return hashlib.sha256(s.encode("utf-8", "surrogatepass")).hexdigest()[:16]

def redact(v):
    if isinstance(v, dict):
        out = {}
        for k, val in v.items():
            if k in SECRET_KEYS and isinstance(val, str):
                out[k] = "<sha256 " + digest(val) + ">"
            else:
                out[k] = redact(val)
        return out
    if isinstance(v, list):
        return [redact(x) for x in v]
    return v

def multipart(ctype, raw):
    m = re.search(r'boundary=([^;]+)', ctype)
    if not m:
        return {"error": "no boundary"}
    boundary = m.group(1).strip('"').encode()
    parts = []
    for chunk in raw.split(b"--" + boundary)[1:]:
        if chunk.startswith(b"--"):
            break
        if chunk.startswith(b"\r\n"):
            chunk = chunk[2:]
        head, sep, body = chunk.partition(b"\r\n\r\n")
        if not sep:
            continue
        if body.endswith(b"\r\n"):
            body = body[:-2]
        headers = {}
        for line in head.decode("utf-8", "replace").split("\r\n"):
            if ":" in line:
                k, v = line.split(":", 1)
                headers[k.strip().lower()] = v.strip()
        cd = headers.get("content-disposition", "")
        field = re.search(r'name="([^"]*)"', cd)
        filename = re.search(r'filename="([^"]*)"', cd)
        entry = {"field": field.group(1) if field else None,
                 "filename": filename.group(1) if filename else None,
                 "content_type": headers.get("content-type"),
                 "size": len(body), "sha256": hashlib.sha256(body).hexdigest()[:16]}
        try:
            entry["text"] = body.decode("utf-8")
        except UnicodeDecodeError:
            entry["text"] = None
        parts.append(entry)
    return {"parts": parts}

def body_info(headers, raw):
    if not raw:
        return None
    ctype = headers.get("content-type", "")
    if ctype.startswith("multipart/form-data"):
        return multipart(ctype, raw)
    if "json" in ctype:
        try:
            return redact(json.loads(raw))
        except Exception:
            pass
    return {"raw": raw.decode("utf-8", "replace")}

def echo_info(method, path, query, headers, raw):
    auth = headers.get("authorization")
    ctype = headers.get("content-type")
    if ctype and ctype.startswith("multipart/form-data"):
        ctype = re.sub(r"boundary=[^;]+", "boundary=<boundary>", ctype)
    info = {
        "method": method, "path": path, "query": query,
        "content_type": ctype,
        "body": body_info(headers, raw),
        "auth_scheme": auth.split(" ", 1)[0] if auth else None,
        "auth_sha256": digest(auth) if auth else None,
    }
    return info

def answer(mode, method, path, query, headers, raw, handler):
    info = echo_info(method, path, query, headers, raw)
    if mode == "auth_ok1": return handler.reply(200, {"success": 1})
    if mode == "auth_okstr": return handler.reply(200, {"success": "yes"})
    if mode == "auth_false": return handler.reply(200, {"success": False, "errors": ["bad"]})
    if mode == "auth_missing": return handler.reply(200, {"data": []})
    if mode == "auth_errint": return handler.reply(200, {"success": 0, "errors": 5})
    if mode == "auth_errstr": return handler.reply(200, {"success": 0, "errors": "boom"})
    if mode == "auth_errnone": return handler.reply(200, {"success": None, "errors": None})
    if mode == "hugeint":
        return handler.reply(200, b'{"success": true, "data": ' + b"9" * 4301 + b"}", "application/json")
    if mode == "hugeint_error":
        return handler.reply(400, b'{"errors": [{"message": "x"}], "big": ' + b"9" * 4301 + b"}") 
    if mode == "bomjson":
        return handler.reply(200, b"\xef\xbb\xbf" + b'{"success": true, "data": "ok"}', "application/json")
    if mode == "latinjson":
        return handler.reply(200, '{"success": true, "data": "a\u00f1b"}'.encode("latin-1"), "application/json; charset=iso-8859-1")
    if mode == "utf8json":
        return handler.reply(200, '{"success": true, "data": "ñandú 🗺"}'.encode("utf-8"), "application/json")
    if mode.startswith("redirto-"):
        target_port = mode[len("redirto-"):]
        endpoint = path[len("/m/") + len(mode):]
        handler.send_response(302)
        handler.send_header("Location", f"http://127.0.0.1:{target_port}/m/ok{endpoint}")
        handler.send_header("Content-Length", "0")
        handler.end_headers()
        return
    if mode == "r429":
        return handler.reply(429, {"error": "slow down"})
    if mode == "r429ra":
        return handler.reply(429, {"error": "slow down"}, extra=[("Retry-After", "120")])
    if mode == "r429empty":
        return handler.reply(429, {"error": "slow down"}, extra=[("Retry-After", "")])
    if mode == "e400": return handler.reply(400, {"errors": [{"message": "Bad thing"}, {"message": "Other"}]})
    if mode == "e500": return handler.reply(500, {"errors": [{"message": "Server broke"}]})
    if mode == "e422nomsg": return handler.reply(422, {"errors": [{"code": 1}, {"message": "two"}]})
    if mode == "e400strings": return handler.reply(400, {"errors": ["plain", 2, None, True, 1.5, ["a"], {"code": 2}]})
    if mode == "e400badmsg": return handler.reply(400, {"errors": [{"message": 5}]})
    if mode == "e400dictmsg": return handler.reply(400, {"errors": [{"message": None, "x": 1}]})
    if mode == "e400notiter": return handler.reply(400, {"errors": 5})
    if mode == "e400empty": return handler.reply(400, {"errors": []})
    if mode == "e400nokey": return handler.reply(400, {"success": False})
    if mode == "e400dict": return handler.reply(400, {"errors": {"a": {"message": "x"}, "b": "y"}})
    if mode == "e400str": return handler.reply(400, {"errors": "ab"})
    if mode == "e400none": return handler.reply(400, {"errors": None})
    if mode == "e400zero": return handler.reply(400, {"errors": 0})
    if mode == "e400emptydict": return handler.reply(400, {"errors": {}})
    if mode == "e400listtop": return handler.reply(400, [1, 2])
    if mode == "e400nulltop": return handler.reply(400, None)
    if mode == "e400inttop": return handler.reply(400, 5)
    if mode == "e400strtop": return handler.reply(400, "oops")
    if mode == "e400badjson": return handler.reply(400, b"not json", "text/plain")
    if mode == "e400long": return handler.reply(400, b"x" * 600, "text/plain")
    if mode == "e400emptybody": return handler.reply(400, b"", "application/json")
    if mode == "e400unicode": return handler.reply(400, {"errors": [{"message": "ñandú 🗺"}]})
    if mode == "e400itemptr": return handler.reply(400, {"errors": [[1, 2]]})
    if mode == "e600": return handler.reply(600, {"success": True, "data": "six hundred"})
    if mode == "s204": return handler.reply(204, b"")
    if mode == "jsonnull": return handler.reply(200, b"null", "application/json")
    if mode == "jsonlist": return handler.reply(200, b'[1, {"a": 2}, [3], null]', "application/json")
    if mode == "jsonstr": return handler.reply(200, b'"hola"', "application/json")
    if mode == "jsonint": return handler.reply(200, b"42", "application/json")
    if mode == "jsonbool": return handler.reply(200, b"true", "application/json")
    if mode == "jsonfloat": return handler.reply(200, b"1.0", "application/json")
    if mode == "jsonbig": return handler.reply(200, b'{"success": true, "data": 123456789012345678901234567890}', "application/json")
    if mode == "jsonnan": return handler.reply(200, b'{"success": true, "data": NaN}', "application/json")
    if mode == "text": return handler.reply(200, "hola ñ\n".encode(), "text/plain; charset=utf-8")
    if mode == "textlatin": return handler.reply(200, "hola ñ\n".encode("latin-1"), "text/plain; charset=iso-8859-1")
    if mode == "empty": return handler.reply(200, b"", "application/json")
    if mode == "badjson": return handler.reply(200, b'{"a": ', "application/json")
    if mode == "unicode": return handler.reply(200, json.dumps({"success": True, "data": {"name": "ñandú 🗺", "html": "<&>", "q": '"'}}, ensure_ascii=False).encode(), "application/json")
    if mode == "escaped": return handler.reply(200, json.dumps({"success": True, "data": {"name": "ñandú 🗺"}}, ensure_ascii=True).encode("ascii"), "application/json")
    if mode == "htmlspace": return handler.reply(200, b'{"success": true, "data": {"msg": "a\\u00a0b"}}', "application/json")
    if mode == "redir":
        handler.send_response(302)
        handler.send_header("Location", "/m/ok" + path[path.find("/", 4):] if path.startswith("/m/redir") else "/")
        handler.send_header("Content-Length", "0")
        handler.end_headers()
        return
    if mode == "redirloop":
        handler.send_response(302)
        handler.send_header("Location", handler.path)
        handler.send_header("Content-Length", "0")
        handler.end_headers()
        return
    if mode == "cutclose":
        handler.close_connection = True
        try: handler.connection.close()
        except OSError: pass
        return
    if mode == "cutgarbage":
        try:
            handler.wfile.write(b"NOT HTTP AT ALL\r\n\r\n")
            handler.wfile.flush()
        except OSError: pass
        handler.close_connection = True
        return
    if mode == "reset":
        try:
            handler.connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
            handler.connection.close()
        except OSError: pass
        handler.close_connection = True
        return
    if mode == "cuthalf":
        handler.send_response(200)
        handler.send_header("Content-Type", "application/json")
        handler.send_header("Content-Length", "100")
        handler.end_headers()
        try:
            handler.wfile.write(b'{"success": true, "da')
            handler.wfile.flush()
        except OSError: pass
        handler.close_connection = True
        try: handler.connection.close()
        except OSError: pass
        return
    payload = {
        "success": True,
        "data": [
            {"id": "dev-1", "name": "Router ñ 🗺", "online": True, "tags": ["a", "b"], "note": None, "score": 1.5},
            {"id": "dev-2", "name": "", "extra": {"deep": [1, {"x": []}]}},
        ],
        "meta": {"total": 2, "request": info},
    }
    return handler.reply(200, payload)

class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def reply(self, code, raw, kind="application/json", extra=None):
        if isinstance(raw, bytes):
            b = raw
        else:
            try:
                b = json.dumps(raw, ensure_ascii=False).encode("utf-8")
            except UnicodeEncodeError:
                b = json.dumps(raw, ensure_ascii=True).encode("ascii")
        self.send_response(code)
        if b:
            self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(b)))
        for k, v in (extra or []):
            self.send_header(k, v)
        self.end_headers()
        if b:
            try: self.wfile.write(b)
            except (BrokenPipeError, ConnectionResetError): pass
    def go(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""
        headers = {k.lower(): v for k, v in self.headers.items()}
        u = urllib.parse.urlsplit(self.path)
        path = u.path
        mode = "ok"
        if path.startswith("/m/"):
            rest = path[3:]
            if "/" in rest:
                mode, endpoint = rest.split("/", 1)
                endpoint = "/" + endpoint
            else:
                mode, endpoint = rest, "/"
        else:
            endpoint = path
        try:
            answer(mode, self.command, path, u.query, headers, raw, self)
        except (BrokenPipeError, ConnectionResetError):
            pass
    do_GET = go
    do_POST = go
    do_PUT = go
    do_DELETE = go

def main():
    port = int(sys.argv[1])
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), H)
    server.daemon_threads = True
    server.serve_forever()

if __name__ == "__main__":
    main()
