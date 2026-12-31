"""A deterministic stand-in for Firefly III's REST API, so both implementations see the same answers.
Control endpoints (not recorded): /_reset clears hits, /_hits returns what was received."""
import http.server, json, sys, urllib.parse
HITS = []

class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def out(self, code, body=None):
        b = b"" if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        if b: self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        try: self.wfile.write(b)
        except (BrokenPipeError, ConnectionResetError): pass
    def go(self):
        u = urllib.parse.urlsplit(self.path)
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n).decode("utf-8", "replace") if n else ""
        if u.path == "/_reset":
            HITS.clear(); return self.out(200, {})
        if u.path == "/_hits":
            return self.out(200, HITS)
        HITS.append({"method": self.command, "path": u.path, "raw_path": self.path, "query": u.query, "body": raw,
                     "auth": self.headers.get("Authorization"), "accept": self.headers.get("Accept"),
                     "content_type": self.headers.get("Content-Type")})
        auth = self.headers.get("Authorization")
        if not auth or auth == "Bearer badtoken" or not auth.startswith("Bearer "):
            return self.out(401, {"message": "Unauthenticated"})
        if u.path == "/api/v1/about":
            return self.out(200, {"data": {"id": "0", "type": "about", "attributes": {"version": "6.0.0", "api_version": "3.0.0", "environment": "testing"}}})
        if self.command == "DELETE":
            return self.out(204)
        body = None
        if raw:
            try: body = json.loads(raw)
            except Exception: body = raw
        if u.path == "/api/v1/accounts":
            if self.command == "GET":
                return self.out(200, {"data": [
                    {"id": "1", "type": "accounts", "attributes": {"name": "Checking", "type": "asset"}},
                    {"id": "2", "type": "accounts", "attributes": {"name": "Savings ñ", "type": "asset"}},
                ], "meta": {"pagination": {"total": 2}}})
            return self.out(200, {"data": {"id": "99", "type": "accounts", "attributes": {"name": (body or {}).get("name", "") if isinstance(body, dict) else "", "request": {"method": self.command, "path": self.path, "body": body}}}})
        return self.out(200, {"data": {"id": "1", "type": "unknown", "attributes": {"name": "fake", "request": {"method": self.command, "path": self.path, "query": u.query, "body": body}}}})
    do_GET = go
    do_POST = go
    do_PUT = go
    do_DELETE = go

http.server.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
