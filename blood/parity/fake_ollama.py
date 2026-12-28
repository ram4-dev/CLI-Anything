"""A deterministic stand-in for Ollama's API, so both implementations see the same answers (the real one is tested apart)."""
import http.server, json, sys
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def reply(self, code, body, kind="application/json"):
        b = body if isinstance(body, bytes) else json.dumps(body).encode(); self.send_response(code); self.send_header("Content-Type", kind); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path == "/": return self.reply(200, b"Ollama is running", "text/plain")
        if self.path == "/api/version": return self.reply(200, {"version": "0.9.9"})
        if self.path == "/api/tags": return self.reply(200, {"models": [{"name": "ñandú:latest", "size": 4661224676, "modified_at": "2026-01-02T03:04:05.123Z", "details": {"families": ["a", "b"], "x": None, "q": 1.0}}]})
        if self.path == "/api/ps": return self.reply(200, {"models": []})
        self.reply(404, {"error": "nope"})
    def body(self): return json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
    def ndjson(self, items): return b"".join(json.dumps(c).encode() + b"\n" for c in items)
    def do_DELETE(self):
        b = self.body(); self.reply(200, b"") if b["name"] == "ok" else self.reply(404, {"error": f"model '{b['name']}' not found"})
    def do_POST(self):
        b = self.body()
        if self.path == "/api/embed": n = 1 if isinstance(b["input"], str) else len(b["input"]); return self.reply(200, {"model": b["model"], "embeddings": [[0.1, -2e-05, 1.0, 3.14159265, 1e-7, 5]] * n})
        if b.get("model") == "missing" or b.get("name") == "missing": return self.reply(404, {"error": "model not found"})
        if b.get("model") == "ansi":
            parts = ["\u001b[31mHo", "la\u001b[0m ", "🗺"]
            if b.get("stream"):
                key = (lambda t: {"message": {"role": "assistant", "content": t}}) if self.path == "/api/chat" else (lambda t: {"response": t})
                return self.reply(200, b"".join(json.dumps({**key(t), "done": i == 2}).encode() + b"\n" for i, t in enumerate(parts)), "application/x-ndjson")
            return self.reply(200, {"message": {"role": "assistant", "content": "".join(parts)} if self.path == "/api/chat" else "x", "response": "".join(parts)})
        if b.get("stream"):
            name = b.get("name") or b.get("model")
            if name == "perr":
                return self.reply(200, self.ndjson([{"status": "pulling manifest"}, {"status": "pulling", "completed": 50, "total": 100}, {"error": "pull boom"}]), "application/x-ndjson")
            if name == "pprog":
                return self.reply(200, self.ndjson([{"status": "pulling manifest"}, {"status": "pulling", "completed": 0, "total": 100}, {"status": "pulling", "completed": 50, "total": 100}, {"status": "pulling", "completed": 100, "total": 100}, {"status": "success"}]), "application/x-ndjson")
            if name == "eandm":
                first = {"message": {"role": "assistant", "content": "Hoy"}, "done": False} if self.path == "/api/chat" else {"response": "Hoy", "done": False}
                later = {"message": {"role": "assistant", "content": "b"}, "done": True} if self.path == "/api/chat" else {"response": "b", "done": True}
                return self.reply(200, self.ndjson([first, {"error": "x", "message": {"role": "assistant", "content": ""}}, later]), "application/x-ndjson")
            if name == "gerr":
                return self.reply(200, self.ndjson([{"response": "Hoy", "done": False}, {"error": "text boom"}]), "application/x-ndjson")
            if name == "cherr":
                return self.reply(200, self.ndjson([{"message": {"role": "assistant", "content": "Hoy"}, "done": False}, {"error": "chat boom"}]), "application/x-ndjson")
            if name == "nel":
                # Go's encoding/json writes U+0085 (and some writers U+2028) raw inside strings; a
                # line split on Unicode breaks would cut the JSON object in half.
                items = [{"response": "Hola" + chr(0x85) + "mundo", "done": False}, {"response": " fin" + chr(0x2028) + "!", "done": True}] if self.path == "/api/generate" else [{"message": {"role": "assistant", "content": "Hola" + chr(0x85) + "mundo"}, "done": False}, {"message": {"role": "assistant", "content": " fin" + chr(0x2028) + "!"}, "done": True}]
                return self.reply(200, b"".join(json.dumps(c, ensure_ascii=False).encode() + b"\n" for c in items), "application/x-ndjson")
            if name == "bjson":
                return self.reply(200, b"{\"response\": \"Ho\"}\n{oops\n", "application/x-ndjson")
            key = (lambda t: {"message": {"role": "assistant", "content": t}}) if self.path == "/api/chat" else (lambda t: {"response": t} if self.path == "/api/generate" else {"status": t})
            return self.reply(200, b"".join(json.dumps({**key(t), "done": i == 2}).encode() + b"\n" for i, t in enumerate(["Ho", "la ", "🗺"])), "application/x-ndjson")
        self.reply(200, b"") if self.path == "/api/copy" else self.reply(200, {"echo": b, "done": True})
if __name__ == "__main__": http.server.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
