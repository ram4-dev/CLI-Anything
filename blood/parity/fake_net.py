"""Stand-in HTTP server for parity/net_parity.py: deterministic answers for every net feature.
  fake_net.py http PORT | https PORT CERT KEY | tls12 PORT CERT KEY
Answers /echo... with what the request had; other paths exercise redirects, cookies, text, errors."""
import base64, gzip, http.server, json, socket, ssl, sys, time

NOISE = {"host", "user-agent", "accept", "connection"}
BIG = bytes((i * 31 + 7) % 256 for i in range(4 * 1024 * 1024))

class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def reply(self, code, body=b"", headers=()):
        if isinstance(body, str): body = body.encode()
        self.send_response(code)
        for k, v in headers: self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body: self.wfile.write(body)
    def read_body(self):
        n = int(self.headers.get("Content-Length", 0) or 0)
        if n: return self.rfile.read(n)
        if self.headers.get("Transfer-Encoding", "").lower() == "chunked":
            out = b""
            while True:
                size = int(self.rfile.readline().strip().split(b";")[0], 16)
                if size == 0: self.rfile.readline(); break
                out += self.rfile.read(size); self.rfile.readline()
            return out
        return b""
    def echo(self, body):
        path = self.path
        hs = {k.lower(): v for k, v in self.headers.items() if k.lower() not in NOISE}
        out = json.dumps({"method": self.command, "path": path, "headers": hs,
                          "body_b64": base64.b64encode(body).decode()}, ensure_ascii=False, sort_keys=True)
        self.reply(200, out, [("Content-Type", "application/json")])
    def handle_any(self):
        body = self.read_body()
        path = self.path
        route = path.split("?")[0]
        if route.startswith("/fuzz"):
            # The fuzz sends what content-type and body it wants back in headers; both sides send
            # the same ones, so the request headers stay comparable.
            import base64 as _b64
            ct = self.headers.get("X-Fuzz-CT", "")
            raw = self.headers.get("X-Fuzz-Body", "")
            data = _b64.b64decode(raw) if raw else b""
            return self.reply(200, data, [("Content-Type", ct)] if ct else [])
        if route.endswith("/echo"):
            return self.echo(body)
        if route == "/gzip":
            data = gzip.compress(json.dumps({"gzip": "ñandú 🗺"}, ensure_ascii=False).encode())
            return self.reply(200, data, [("Content-Type", "application/json"), ("Content-Encoding", "gzip")])
        if route.startswith("/status/"):
            code = int(route.rsplit("/", 1)[1])
            return self.reply(code, "" if code == 204 else f"status {code}", [("Content-Type", "text/plain")])
        if route.startswith("/phrase/"):
            parts = route.split("/")
            code = int(parts[2]); phrase = parts[3] if len(parts) > 3 else None
            self.send_response(code, phrase); self.send_header("Content-Length", "0"); self.end_headers(); return
        texts = {
            "/text/latin1": (b"caf\xe9 \xf1", "text/plain; charset=ISO-8859-1"),
            "/text/latin1-none": (b"caf\xe9 \xf1", "text/plain"),
            "/text/latin1-alias": (b"caf\xe9 \xf1", "text/plain; charset=latin_1"),
            "/text/latin1-alias2": (b"caf\xe9 \xf1", "text/plain; charset=ISO_8859_1"),
            "/text/utf8": ("ñandú 🗺".encode(), "text/plain; charset=utf-8"),
            "/text/utf16": ("hola ñ".encode("utf-16"), "text/plain; charset=utf-16"),
            "/text/utf16be": (b"\x00h\x00\xf1", "text/plain; charset=utf-16-be"),
            "/text/utf32": ("hola ñ".encode("utf-32"), "text/plain; charset=utf-32"),
            "/text/utf32le": ("hola ñ".encode("utf-32-le"), "text/plain; charset=utf-32-le"),
            "/text/utf32be": ("hola ñ".encode("utf-32-be"), "text/plain; charset=utf-32-be"),
            "/text/utf16le-bom": (b"\xff\xfe" + "hola ñ".encode("utf-16-le"), "text/plain; charset=utf-16-le"),
            "/text/utf16be-bom": (b"\xfe\xff" + "hola ñ".encode("utf-16-be"), "text/plain; charset=utf-16-be"),
            "/text/utf16le-bebom": (b"\xfe\xff" + "hi".encode("utf-16-be"), "text/plain; charset=utf-16-le"),
            "/text/utf16be-lebom": (b"\xff\xfe" + "hi".encode("utf-16-le"), "text/plain; charset=utf-16-be"),
            "/text/utf32le-bom": (b"\xff\xfe\x00\x00" + "hola ñ".encode("utf-32-le"), "text/plain; charset=utf-32-le"),
            "/text/utf32be-bom": (b"\x00\x00\xfe\xff" + "hola ñ".encode("utf-32-be"), "text/plain; charset=utf-32-be"),
            "/text/utf32le-bebom": (b"\x00\x00\xfe\xff" + "hi".encode("utf-32-be"), "text/plain; charset=utf-32-le"),
            "/text/utf32be-lebom": (b"\xff\xfe\x00\x00" + "hi".encode("utf-32-le"), "text/plain; charset=utf-32-be"),
            "/text/utf16-hi-stray": (b"\x00\xd8\x41", "text/plain; charset=utf-16"),
            "/text/utf16le-hi-stray": (b"\x00\xd8\x41", "text/plain; charset=utf-16-le"),
            "/text/utf16be-hi-stray": (b"\xd8\x00\x41", "text/plain; charset=utf-16-be"),
            "/text/utf16le-hihi-stray": (b"\x41\x00\x00\xd8\x00\xd8\x41", "text/plain; charset=utf-16-le"),
            "/text/utf16le-lo-stray": (b"\x00\xdc\x41", "text/plain; charset=utf-16-le"),
            "/text/cp1252": (b"\x80\x93hi\x94", "text/plain; charset=windows-1252"),
            "/text/cp1251": (b"\xcf\xf0\xe8\xe2\xe5\xf2", "text/plain; charset=windows-1251"),
            "/text/koi8": (b"\xf0\xd2\xc9\xd7\xc5\xd4", "text/plain; charset=KOI8-R"),
            "/text/latin15": (b"\xa4 caf\xe9", "text/plain; charset=iso-8859-15"),
            "/text/dup-charset": ("caf\u00e9".encode("utf-8"), "text/plain; charset=iso-8859-1; charset=utf-8"),
            "/text/bogus": (b"\xffabc", "text/plain; charset=bogus"),
            "/text/bom": (b"\xef\xbb\xbfhola", "text/plain; charset=utf-8"),
            "/text/replace": (b"a\xffb", "text/plain; charset=utf-8"),
            "/text/json": (json.dumps({"a": "ñ"}, ensure_ascii=False).encode(), "application/json"),
            "/text/json-charset": (json.dumps({"a": "ñ"}, ensure_ascii=True).encode(), "application/json; charset=ISO-8859-1"),
            "/text/plusjson": (json.dumps({"a": "ñ"}, ensure_ascii=False).encode(), "application/vnd.api+json"),
            "/text/upper": ("ñandú 🗺".encode(), "Text/Plain"),
            "/text/empty-charset": (b"\xf1and\xfa", "text/plain; charset="),
            "/text/empty-charset-json": (b"\xf1and\xfa", "application/json; charset="),
            "/text/json-upper": (json.dumps({"a": "ñ"}, ensure_ascii=False).encode(), "Application/JSON"),
        }
        if route == "/text/dup-content-type":
            return self.reply(200, b"caf\xe9", [("Content-Type", "text/plain; charset=ISO-8859-1"),
                                                 ("Content-Type", "text/plain; charset=utf-8")])
        if route == "/text/dup-content-type2":
            return self.reply(200, b"caf\xe9", [("Content-Type", "text/plain; charset=utf-8"),
                                                 ("Content-Type", "text/plain; charset=ISO-8859-1")])
        if route in texts:
            b, ct = texts[route]
            return self.reply(200, b, [("Content-Type", ct)])
        redirs = {"/redirect/301": 301, "/redirect/302": 302, "/redirect/303": 303, "/redirect/307": 307, "/redirect/308": 308}
        if route in redirs:
            code = redirs[route]
            return self.reply(code, "", [("Location", f"/echo?from={code}"), ("Content-Type", "text/plain")])
        if route == "/redirect/loop":
            return self.reply(302, "", [("Location", "/redirect/loop")])
        if route == "/redirect/rel":
            return self.reply(302, "", [("Location", "../echo?relative=1")])
        if route == "/redirect/noloc":
            return self.reply(302, "noloc", [("Content-Type", "text/plain")])
        if route == "/redirect/cross":
            return self.reply(302, "", [("Location", f"http://localhost:{self.server.server_port}/echo?cross=1")])
        if route == "/redirect/userinfo":
            return self.reply(302, "", [("Location", f"http://u:pw@127.0.0.1:{self.server.server_port}/echo?after=userinfo")])
        if route == "/redirect/404":
            return self.reply(302, "", [("Location", "/status/404")])
        if route == "/redirect/setcookie":
            return self.reply(302, "", [("Location", "/echo?after=cookie"), ("Set-Cookie", "hop=1; Path=/")])
        if route == "/headers/repeated":
            return self.reply(200, "ok", [("Content-Type", "text/plain"), ("X-A", "1"), ("X-A", "2"),
                                          ("Set-Cookie", "h1=1; Path=/"), ("Set-Cookie", "h2=2; Path=/")])
        if route == "/cookie/many":
            return self.reply(200, "ok", [("Set-Cookie", f"c{i}=1; Path=/") for i in range(60)])
        if route == "/cookie/set":
            return self.reply(200, "ok", [("Set-Cookie", "sid=abc; Path=/"), ("Set-Cookie", "only=1; Path=/only"),
                                           ("Set-Cookie", "secure=1; Path=/; Secure"), ("Set-Cookie", "dead=1; Path=/; Max-Age=0")])
        if route == "/cookie/change":
            return self.reply(200, "ok", [("Set-Cookie", "sid=new; Path=/")])
        if route == "/cookie/clear":
            return self.reply(200, "ok", [("Set-Cookie", "sid=; Path=/; Max-Age=0")])
        if route == "/stream/breaks":
            b = "a\x0cb\u2028c\x85d\x1ee\x1cf\x1dg\rh\r\ni\x0bj\n".encode()
            return self.reply(200, b, [("Content-Type", "text/plain; charset=utf-8")])
        if route == "/stream/ndjson-breaks":
            # Go writes U+0085 and U+2028 raw inside JSON strings; iter_lines() must not split there.
            return self.reply(200, b"{\"t\": \"a\xc2\x85b\"}\n{\"t\": \"c\xe2\x80\xa8d\"}\n", [("Content-Type", "application/x-ndjson")])
        if route == "/stream/latin1":
            return self.reply(200, b"caf\xe9\n\xf1\n", [("Content-Type", "text/plain; charset=ISO-8859-1")])
        if route == "/stream/lines":
            parts = ["uno\n".encode(), "ñandú\n".encode(), b"\n", b"tres"]
            total = sum(len(p) for p in parts)
            self.send_response(200); self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(total)); self.end_headers()
            for p in parts:
                self.wfile.write(p); self.wfile.flush(); time.sleep(0.08)
            return
        if route == "/stream/slow":
            self.send_response(200); self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", "13"); self.end_headers()
            self.wfile.write(b"first\n"); self.wfile.flush(); time.sleep(0.8)
            self.wfile.write(b"second\n"); self.wfile.flush(); return
        if route == "/download/huge":
            # 270 MiB, past the 256 MiB a buffered reply allows: a download has no such limit.
            n = 270 * 1024 * 1024
            self.send_response(200); self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(n)); self.end_headers()
            chunk = bytes((i * 31 + 7) % 256 for i in range(65536))
            sent = 0
            while sent < n:
                take = min(n - sent, len(chunk)); self.wfile.write(chunk[:take]); sent += take
            return
        if route == "/download/big":
            self.send_response(200); self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(BIG))); self.end_headers()
            for i in range(0, len(BIG), 65536): self.wfile.write(BIG[i:i + 65536])
            return
        if route == "/error/download-cut":
            self.send_response(200); self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", "100"); self.end_headers()
            self.wfile.write(b"hello"); self.wfile.flush()
            self.close_connection = True; return
        if route == "/error/cut":
            self.send_response(200); self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", "100"); self.end_headers()
            self.wfile.write(b"hello"); self.wfile.flush()
            self.close_connection = True; return
        if route == "/error/slow-headers":
            time.sleep(0.8); return self.reply(200, "late", [("Content-Type", "text/plain")])
        if route == "/error/slow-body":
            self.send_response(200); self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", "10"); self.end_headers()
            try:
                self.wfile.write(b"hi"); self.wfile.flush(); time.sleep(0.8); self.wfile.write(b"12345678")
            except OSError: pass
            return
        if route == "/error/stream-cut":
            self.send_response(200); self.send_header("Content-Type", "text/plain")
            self.send_header("Transfer-Encoding", "chunked"); self.end_headers()
            self.wfile.write(b"5\r\nuno\n\r\n"); self.wfile.flush()
            self.close_connection = True; return
        if route == "/error/garbage":
            try:
                self.wfile.write(b"NOT HTTP AT ALL\r\n\r\n"); self.wfile.flush()
            except OSError: pass
            self.close_connection = True; return
        self.reply(404, "not found", [("Content-Type", "text/plain")])
    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = do_OPTIONS = handle_any

class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    def handle_error(self, request, client_address): pass

def main():
    mode, port = sys.argv[1], int(sys.argv[2])
    srv = Server(("127.0.0.1", port), H)
    if mode in ("https", "tls12"):
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(sys.argv[3], sys.argv[4])
        if mode == "tls12":
            ctx.maximum_version = ssl.TLSVersion.TLSv1_2
        srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    srv.serve_forever()

if __name__ == "__main__":
    main()
