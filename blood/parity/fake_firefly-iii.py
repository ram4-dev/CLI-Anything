"""A deterministic stand-in for Firefly III's REST API, so both implementations see the same answers.
Control endpoints (not recorded): /_reset clears hits and mode, /_mode?k=v sets mode, /_hits returns hits."""
import http.server, json, socket, struct, sys, urllib.parse
HITS = []
MODE = {}

class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def out(self, code, body=None, kind="application/json"):
        b = b"" if body is None else (body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8"))
        self.send_response(code)
        if b: self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        try: self.wfile.write(b)
        except (BrokenPipeError, ConnectionResetError): pass
    def raw(self, code, text):
        self.send_response(code)
        self.send_header("Content-Type", "text/plain")
        b = text.encode()
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        try: self.wfile.write(b)
        except (BrokenPipeError, ConnectionResetError): pass
    def redirect(self, code, loc):
        self.send_response(code)
        self.send_header("Location", loc)
        self.send_header("Content-Length", "0")
        self.end_headers()
    def go(self):
        u = urllib.parse.urlsplit(self.path)
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n).decode("utf-8", "replace") if n else ""
        p = u.path
        if p == "/_reset":
            HITS.clear(); MODE.clear(); return self.out(200, {})
        if p == "/_mode":
            for k, v in urllib.parse.parse_qsl(u.query):
                if v == "": MODE.pop(k, None)
                else: MODE[k] = v
            return self.out(200, MODE)
        if p == "/_hits":
            return self.out(200, HITS)
        HITS.append({"method": self.command, "path": p, "raw_path": self.path, "query": u.query, "body": raw,
                     "auth": self.headers.get("Authorization"), "accept": self.headers.get("Accept"),
                     "content_type": self.headers.get("Content-Type")})
        if p.startswith("/keyecho"):
            return self.out(200, {"data": {"id": "1", "attributes": {
                "name": "key=" + str(self.headers.get("Authorization")),
                "request": {"method": self.command, "path": self.path, "query": u.query, "body": raw}}}})
        if p.startswith("/redir/"):
            rest = p[len("/redir"):]
            if u.query: rest += "?" + u.query
            return self.redirect(302, MODE.get("to", "/keyecho") + rest)
        if p.startswith("/same/"):
            rest = p[len("/same"):]
            if u.query: rest += "?" + u.query
            return self.redirect(307, rest)
        # A base URL with a path prefix chooses a fixed answer for every API call.
        prefix = ""
        for name in ("m401", "m500", "m422", "m204", "m200bad"):
            if p.startswith("/" + name + "/"): prefix = name; p = p[len(name) + 1:]; break
        if prefix == "m401": return self.out(401, {"message": "Unauthenticated"})
        if prefix == "m500": return self.raw(500, "boom ñ")
        if prefix == "m422": return self.out(422, {"message": "bad input"})
        if prefix == "m204": return self.out(204, None)
        if prefix == "m200bad": return self.raw(200, "not json")
        auth = self.headers.get("Authorization")
        if not auth or auth == "Bearer badtoken" or not auth.startswith("Bearer "):
            return self.out(401, {"message": "Unauthenticated"})
        if p == "/api/v1/about":
            rawmode = MODE.get("aboutraw", "")
            if rawmode == "close":
                self.close_connection = True
                try: self.connection.close()
                except OSError: pass
                return
            if rawmode == "reset":
                try:
                    self.connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
                    self.connection.close()
                except OSError: pass
                self.close_connection = True
                return
            if rawmode == "garbage":
                try:
                    self.wfile.write(b"NOT HTTP AT ALL\r\n\r\n"); self.wfile.flush()
                except OSError: pass
                self.close_connection = True
                return
            if rawmode == "cutbody":
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", "100")
                self.end_headers()
                try:
                    self.wfile.write(b'{"data":'); self.wfile.flush()
                except OSError: pass
                self.close_connection = True
                try: self.connection.close()
                except OSError: pass
                return
            return self.out(200, {"data": {"id": "0", "type": "about", "attributes": {"version": "6.0.0", "api_version": "3.0.0", "environment": "testing"}}})
        if p.startswith("/api/v1/tags/"):
            marker = urllib.parse.unquote(p[len("/api/v1/tags/"):])
            if marker == "204": return self.out(204, None)
            if marker == "empty": return self.raw(200, "")
            if marker == "badjson": return self.raw(200, "{bad")
            if marker == "nulljson": return self.raw(200, "null")
            if marker == "listjson": return self.raw(200, '[1, "a", {"id": "x", "attributes": {"name": "N"}}]')
            if marker == "strjson": return self.raw(200, '"hola"')
            if marker == "numjson": return self.raw(200, '42')
            if marker == "floatjson": return self.raw(200, '1.5')
            if marker == "booljson": return self.raw(200, 'true')
            if marker == "shapelist": return self.out(200, {"data": [
                {"id": "1", "attributes": {"name": "Uno"}}, {"id": "2", "attributes": {"other": "x"}},
                {"attributes": {"name": "Sin id"}}, {"id": 3, "attributes": {"name": 123}}]})
            if marker == "shapelistnoattrs": return self.out(200, {"data": [{"id": "1"}]})
            if marker == "shapelistbaditem": return self.out(200, {"data": [1]})
            if marker == "shapeempty": return self.out(200, {"data": []})
            if marker == "shapedict": return self.out(200, {"data": {"id": "1", "type": "x", "attributes": {
                "name": "N", "num": 1, "nested": {"a": 1}, "list": [1, 2], "null": None, "bool": True, "ñ": "á"}}})
            if marker == "shapedictnoattrs": return self.out(200, {"data": {"id": "1"}})
            if marker == "shapedictbad": return self.out(200, {"data": "str"})
            if marker == "shapemeta": return self.out(200, {"meta": {"pagination": {"total": 5}}})
            if marker == "shapemetaempty": return self.out(200, {"meta": {}})
            if marker == "shapemetabad": return self.out(200, {"meta": []})
            if marker == "shapedictplain": return self.out(200, {"a": 1, "b": "ñ"})
            if marker == "http401": return self.out(401, {"message": "nope"})
            if marker == "http404": return self.raw(404, "missing ñ")
            if marker == "http422": return self.out(422, {"message": "Invalid amount"})
            if marker == "http422nomsg": return self.out(422, {})
            if marker == "http422list": return self.out(422, ["x"])
            if marker == "http422bad": return self.raw(422, "notjson")
            if marker == "http500": return self.raw(500, "server exploded ñ")
            if marker == "close":
                self.close_connection = True
                try: self.connection.close()
                except OSError: pass
                return
            if marker == "reset":
                try:
                    self.connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
                    self.connection.close()
                except OSError: pass
                self.close_connection = True
                return
            if marker == "garbage":
                try:
                    self.wfile.write(b"NOT HTTP AT ALL\r\n\r\n"); self.wfile.flush()
                except OSError: pass
                self.close_connection = True
                return
            if marker == "cutbody":
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", "100")
                self.end_headers()
                try:
                    self.wfile.write(b'{"data":'); self.wfile.flush()
                except OSError: pass
                self.close_connection = True
                try: self.connection.close()
                except OSError: pass
                return
        if self.command == "DELETE":
            return self.out(204, None)
        body = None
        if raw:
            try: body = json.loads(raw)
            except Exception: body = raw
        if p == "/api/v1/accounts" and self.command == "GET":
            return self.out(200, {"data": [
                {"id": "1", "type": "accounts", "attributes": {"name": "Checking", "type": "asset"}},
                {"id": "2", "type": "accounts", "attributes": {"name": "Savings ñ", "type": "asset"}},
            ], "meta": {"pagination": {"total": 2}}})
        return self.out(200, {"data": {"id": "1", "type": "unknown", "attributes": {"name": "fake", "request": {
            "method": self.command, "path": self.path, "query": u.query, "body": body}}}})
    do_GET = go
    do_POST = go
    do_PUT = go
    do_DELETE = go

http.server.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
