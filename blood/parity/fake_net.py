"""Stand-in HTTP server for parity/net_parity.py: deterministic answers for every net feature.
  fake_net.py http PORT | https PORT CERT KEY | tls12 PORT CERT KEY
Answers /echo... with what the request had; other paths exercise redirects, cookies, text, errors."""
import base64, gzip, http.server, json, socket, ssl, sys, time

NOISE = {"host", "user-agent", "accept", "accept-encoding", "connection", "content-length"}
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
        if route.endswith("/echo"):
            return self.echo(body)
        if route == "/gzip":
            data = gzip.compress(json.dumps({"gzip": "ñandú 🗺"}, ensure_ascii=False).encode())
            return self.reply(200, data, [("Content-Type", "application/json"), ("Content-Encoding", "gzip")])
        if route.startswith("/status/"):
            code = int(route.rsplit("/", 1)[1])
            return self.reply(code, "" if code == 204 else f"status {code}", [("Content-Type", "text/plain")])
        texts = {
            "/text/latin1": (b"caf\xe9 \xf1", "text/plain; charset=ISO-8859-1"),
            "/text/latin1-none": (b"caf\xe9 \xf1", "text/plain"),
            "/text/utf8": ("ñandú 🗺".encode(), "text/plain; charset=utf-8"),
            "/text/utf16": ("hola ñ".encode("utf-16"), "text/plain; charset=utf-16"),
            "/text/cp1252": (b"\x80\x93hi\x94", "text/plain; charset=windows-1252"),
            "/text/bogus": (b"\xffabc", "text/plain; charset=bogus"),
            "/text/bom": (b"\xef\xbb\xbfhola", "text/plain; charset=utf-8"),
            "/text/replace": (b"a\xffb", "text/plain; charset=utf-8"),
            "/text/json": (json.dumps({"a": "ñ"}, ensure_ascii=False).encode(), "application/json"),
        }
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
        if route == "/redirect/setcookie":
            return self.reply(302, "", [("Location", "/echo?after=cookie"), ("Set-Cookie", "hop=1; Path=/")])
        if route == "/cookie/set":
            return self.reply(200, "ok", [("Set-Cookie", "sid=abc; Path=/"), ("Set-Cookie", "only=1; Path=/only"),
                                           ("Set-Cookie", "secure=1; Path=/; Secure"), ("Set-Cookie", "dead=1; Path=/; Max-Age=0")])
        if route == "/cookie/change":
            return self.reply(200, "ok", [("Set-Cookie", "sid=new; Path=/")])
        if route == "/cookie/clear":
            return self.reply(200, "ok", [("Set-Cookie", "sid=; Path=/; Max-Age=0")])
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
        if route == "/download/big":
            self.send_response(200); self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(BIG))); self.end_headers()
            for i in range(0, len(BIG), 65536): self.wfile.write(BIG[i:i + 65536])
            return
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
