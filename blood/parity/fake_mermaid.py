"""A deterministic stand-in for mermaid.ink and mermaid.live over plain HTTP, so both implementations see the same
answers. It answers like the real renderer: /svg/<pako:...> and /img/<pako:...>?type=png return the decoded state's
code length and a body; /live/<mode> is not fetched by either (share only builds the URL).

  fake_mermaid.py PORT
"""
import base64, http.server, json, sys, urllib.parse, zlib
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, code, body=b"", kind="text/plain"):
        b = body if isinstance(body, bytes) else body.encode(); self.send_response(code)
        self.send_header("Content-Type", kind); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def decode(self, token):
        if not token.startswith("pako:"): return None
        s = token[5:]
        raw = base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
        return json.loads(zlib.decompress(raw))
    def do_GET(self):
        u = urllib.parse.urlsplit(self.path); p = u.path
        if p == "/": return self.send(200, b"mermaid fake")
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
