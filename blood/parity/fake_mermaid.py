"""A deterministic stand-in for mermaid.ink and mermaid.live over plain HTTP, so both implementations see the same
answers. It answers like the real renderer: /svg/<pako:...> and /img/<pako:...>?type=png return the decoded state's
code length and a body; /live/<mode> is not fetched by either (share only builds the URL).

  fake_mermaid.py PORT
"""
import base64, gzip, http.server, json, sys, time, urllib.parse, zlib
active = 0
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, code, body=b"", kind="text/plain", extra=None):
        b = body if isinstance(body, bytes) else body.encode(); self.send_response(code)
        for name, value in (extra or {}).items(): self.send_header(name, value)
        self.send_header("Content-Type", kind); self.send_header("Content-Length", str(len(b))); self.end_headers()
        try: self.wfile.write(b)
        except (BrokenPipeError, ConnectionResetError): pass
    def redirect(self, code, location):
        self.send_response(code); self.send_header("Location", location); self.send_header("Content-Length", "0"); self.end_headers()
    def decode(self, token):
        if not token.startswith("pako:"): return None
        s = token[5:]
        raw = base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
        return json.loads(zlib.decompress(raw))
    def do_GET(self):
        global active
        u = urllib.parse.urlsplit(self.path); p = u.path
        if p == "/": return self.send(200, b"mermaid fake")
        if p == "/busy": return self.send(200, b"1" if active else b"0")
        if p.startswith("/chain/"):
            n, _, tail = p[len("/chain/"):].partition("/")
            try: k = int(n)
            except ValueError: return self.send(400, b"bad chain")
            if k > 0: return self.redirect(302, f"/chain/{k - 1}/{tail}")
            return self.send(200, b"<svg>chain</svg>", "image/svg+xml")
        if p.startswith("/loop/"):
            return self.redirect(302, p)
        if p.startswith("/userredir/"):
            port = self.server.server_address[1]
            return self.redirect(302, f"http://alice:s3cret@127.0.0.1:{port}/final/{p[len('/userredir/'):]}")
        if p.startswith("/file-redir/"):
            return self.redirect(302, "file:///etc/hostname")
        if p.startswith("/gzipfake/"):
            return self.send(200, b"plain-body", "image/svg+xml", {"Content-Encoding": "gzip"})
        if p.startswith("/gzipreal/"):
            return self.send(200, gzip.compress(b"<svg>gzip</svg>", mtime=0), "image/svg+xml", {"Content-Encoding": "gzip"})
        if p.startswith("/final/"):
            return self.send(200, b"<svg>final</svg>", "image/svg+xml")
        if p.startswith("/s300"):
            self.send_response(300); self.send_header("Content-Length", "0"); self.end_headers(); return
        if p.startswith("/s302"):
            self.send_response(302); self.send_header("Content-Length", "0"); self.end_headers(); return
        if p.startswith("/s304"):
            self.send_response(304); self.end_headers(); return
        if p.startswith("/s399"):
            self.send_response(399); self.send_header("Content-Length", "0"); self.end_headers(); return
        if p.startswith("/slow"):
            head = p.split("/")[1]
            try: ms = int(head[4:])
            except ValueError: return self.send(400, b"bad delay")
            active += 1
            try: time.sleep(ms / 1000)
            finally: active -= 1
            p = p[len(head) + 1:]
        if p.startswith("/svg/"):
            state = self.decode(p[5:])
            if state is None: return self.send(400, b"bad payload")
            code = state.get("code", "")
            svg = f'<svg xmlns="http://www.w3.org/2000/svg" data-len="{len(code)}"><text>{len(code)}</text></svg>'
            return self.send(200, svg, "image/svg+xml")
        if p.startswith("/img/"):
            state = self.decode(p[5:])
            if state is None: return self.send(400, b"bad payload")
            if urllib.parse.parse_qs(u.query).get("type", [""])[0] != "png": return self.send(400, b"only png")
            code = state.get("code", "")
            return self.send(200, b"\x89PNG\r\n\x1a\nfake:" + str(len(code)).encode(), "image/png")
        self.send(404, b"not found")
if __name__ == "__main__": http.server.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
