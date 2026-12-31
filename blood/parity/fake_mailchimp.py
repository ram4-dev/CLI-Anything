"""Stand-in Mailchimp Marketing API v3.0 over plain HTTP for the parity cases.

The API base is replaced with this server's root, so requests arrive as /ping, /lists/<id>, ... The answer
echoes the method, path, raw query string, JSON body, Content-Type and User-Agent so both adapters' requests
can be compared. Special ids and bodies select errors, redirects, cuts and odd JSON answers.
"""
import base64, json, sys, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def out(self, code, body=None, ctype="application/json", raw=None):
        if raw is not None:
            data = raw
        elif body is None:
            data = b""
        elif isinstance(body, bytes):
            data = body
        else:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        if ctype and (data or code not in (204, 304)):
            self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if data:
            self.wfile.write(data)

    def auth_ok(self):
        h = self.headers.get("Authorization", "")
        if not h.startswith("Basic "):
            return False, None
        try:
            raw = base64.b64decode(h[6:]).decode("latin-1")
        except Exception:
            return False, None
        if ":" not in raw:
            return False, None
        user, password = raw.split(":", 1)
        if user != "anystring" or not password:
            return False, user
        if password.startswith("bad"):
            return False, user
        return True, user

    def read_body(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""
        if not raw:
            return None, False
        try:
            return json.loads(raw.decode("utf-8")), True
        except ValueError:
            return raw.decode("utf-8", "replace"), False

    def handle_one(self):
        u = urllib.parse.urlsplit(self.path)
        path = u.path
        segs = [urllib.parse.unquote(s) for s in path.split("/") if s]
        last = segs[-1] if segs else ""
        body, is_json = self.read_body()
        ok, user = self.auth_ok()
        if not ok:
            return self.out(401, {
                "type": "https://mailchimp.com/developer/marketing/docs/errors/",
                "title": "API Key Invalid",
                "status": 401,
                "detail": "Your API key may be invalid, or you've attempted to access the wrong datacenter.",
                "instance": "00000000-0000-0000-0000-000000000000",
            })

        method = self.command
        # Special behavior keyed by the last path segment (or the JSON body's "case").
        case = body.get("case") if isinstance(body, dict) else None
        marker = case if isinstance(case, str) else last

        if method == "GET" and path == "/ping":
            return self.out(200, {"health_status": "Everything's Chimpy!"})

        if marker == "close":
            self.close_connection = True
            return
        if marker == "garbage":
            self.wfile.write(b"garbage\r\n\r\n")
            self.wfile.flush()
            self.close_connection = True
            return
        if marker == "cutbody":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", "100")
            self.end_headers()
            self.wfile.write(b'{"a":')
            self.wfile.flush()
            self.close_connection = True
            return
        if marker == "slow":
            time.sleep(0.25)
            return self.out(200, {"slow": True})
        if marker == "redirect":
            self.send_response(302)
            self.send_header("Location", "/ping")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if marker == "redirectloop":
            self.send_response(302)
            self.send_header("Location", self.path)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if marker == "204":
            return self.out(204, None)
        if marker == "badjson":
            return self.out(200, raw=b"not json", ctype="application/json")
        if marker in ("404", "err404"):
            return self.out(404, {
                "type": "https://mailchimp.com/developer/marketing/docs/errors/",
                "title": "Resource Not Found",
                "status": 404,
                "detail": "The requested resource could not be found.",
                "instance": "11111111-1111-1111-1111-111111111111",
            })
        if marker == "404-nodetail":
            return self.out(404, {"title": "No detail here", "status": 404})
        if marker == "404-nontitle":
            return self.out(404, {"detail": "Un titulo ausente", "status": 404})
        if marker == "404-null":
            return self.out(404, {"title": None, "detail": None, "status": 404})
        if marker == "404-empty":
            return self.out(404, {})
        if marker == "404-list":
            return self.out(404, [1, 2, 3])
        if marker == "404-scalar":
            return self.out(404, "solo texto")
        if marker == "404-num":
            return self.out(404, 42)
        if marker == "404-text":
            return self.out(404, raw=("Error page ñ " * 30).encode("utf-8"), ctype="text/html; charset=utf-8")
        if marker == "400-plain":
            return self.out(400, raw=b"Bad Request Body", ctype="text/plain")
        if marker == "401body":
            return self.out(401, {"title": "API Key Invalid", "detail": "bad key", "status": 401})
        if marker == "datashapes":
            return self.out(200, {
                "name": "Campaña ñ 🚀",
                "count": 3,
                "active": True,
                "off": False,
                "none": None,
                "ratio": 1.5,
                "big": 123456789012345678901234567890,
                "nested": {"a": 1, "deep": {"x": "y"}, "empty": {}},
                "items": [1, "txt", {"k": "v"}, None, [1, 2], True],
                "empty_list": [],
                "empty_str": "",
            })
        if marker == "listanswer":
            return self.out(200, [{"id": "a", "n": 1}, {"id": "b", "n": {"z": 2}}, "txt", 3, None, [1, 2]])
        if marker == "scalarstr":
            return self.out(200, "hola ñ 🚀")
        if marker == "scalarint":
            return self.out(200, -7)
        if marker == "scalarbig":
            return self.out(200, 1234567890123456789012345678901234567890)
        if marker == "scalarnull":
            return self.out(200, None)
        if marker == "scalarfloat":
            return self.out(200, 1.25)
        if marker == "scalarfalse":
            return self.out(200, False)
        if marker == "floats":
            return self.out(200, raw=b'{"nan": NaN, "inf": Infinity, "ninf": -Infinity}', ctype="application/json")
        if marker == "htmlname":
            return self.out(200, {"a<b>": "x", "c": "y"})

        # Generic deterministic echo of the request.
        query = u.query
        ctype = self.headers.get("Content-Type")
        answer = {
            "method": method,
            "path": path,
            "query": query,
            "body": body if body is not None else None,
            "body_is_json": is_json,
            "content_type": ctype,
            "user_agent": self.headers.get("User-Agent"),
            "auth_user": user,
        }
        self.out(200, answer)

    do_GET = do_POST = do_PATCH = do_PUT = do_DELETE = handle_one


if __name__ == "__main__":
    port = int(sys.argv[1])
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
