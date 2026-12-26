"""An in-memory Local REST API over plain HTTP, enough for both adapters. The real plugin is tested apart."""
import http.server, json, sys, urllib.parse
def fresh(): return {"Atlas/Diseño.md": "# ñ\n- [ ] x\n", "Inicio.md": "hola", "Atlas/Plan.md": "p"}
class H(http.server.BaseHTTPRequestHandler):
    notes = fresh(); active = "Inicio.md"
    def log_message(self, *a): pass
    def out(self, code, body=b"", kind="application/json"):
        b = body if isinstance(body, bytes) else json.dumps(body, indent=2).encode(); self.send_response(code)
        if b: self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def go(self):
        n = int(self.headers.get("Content-Length") or 0); body = self.rfile.read(n).decode(); u = urllib.parse.urlsplit(self.path); p = urllib.parse.unquote(u.path); N = H.notes
        if p == "/reset": H.notes = fresh(); H.active = "Inicio.md"; return self.out(200, {})
        if self.headers.get("Authorization") != "Bearer k": return self.out(401, {"errorCode": 40101})
        if p == "/": return self.out(200, {"status": "OK", "authenticated": True, "n": 1.5})
        if p == "/commands/": return self.out(200, {"commands": [{"id": "a:b", "name": "Año"}, {"id": "x" * 45, "name": "Y"}]})
        if p.startswith("/commands/"): return self.out(204) if p == "/commands/a:b/" else self.out(404, {"m": 1})
        if p == "/search/simple/":
            q = urllib.parse.parse_qs(u.query); return self.out(200, [{"filename": f, "score": -1.5, "matches": [{"match": {"start": 0}, "context": t * 60}] * 4, "ctx": q["contextLength"]} for f, t in N.items() if q["query"][0] in t])
        if p == "/search/": return self.out(200, [{"filename": "a.md", "result": True}, {"filename": "b.md", "score": 2}]) if "jsonlogic" in self.headers["Content-Type"] else self.out(400, {"message": "x"})
        if p == "/active/": return self.out(200, N[H.active].encode(), "text/markdown; charset=utf-8")
        if p.startswith("/open/"): H.active = p[6:]; return self.out(200)
        f = p[7:]
        if self.command == "GET" and p.endswith("/"):
            l = sorted({k[len(f):].split("/")[0] + ("/" if "/" in k[len(f):] else "") for k in N if k.startswith(f)}); return self.out(200, {"files": l}) if l else self.out(404, {"m": 2})
        if self.command == "PUT": N[f] = body; return self.out(204)
        if f not in N: return self.out(404, {"message": "Not Found"})
        if self.command == "DELETE": del N[f]; return self.out(204)
        self.out(200, N[f].encode(), "text/markdown; charset=utf-8")
    do_GET = do_POST = do_PUT = do_DELETE = go
if __name__ == "__main__": http.server.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
