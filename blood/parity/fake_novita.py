"""A deterministic stand-in for Novita's OpenAI-compatible API, so both implementations see the same answers
and the same requests (the real service is never called). The behavior is chosen by the fake API key or the
model name in the request, so the server keeps no state and cases can run at once."""
import http.server, json, sys, threading, time, urllib.parse

PREFIX = "/openai"
ACTIVE = {}
LOCK = threading.Lock()

def mark(model, delta):
    with LOCK: ACTIVE[model] = ACTIVE.get(model, 0) + delta

def active(model):
    with LOCK: return ACTIVE.get(model, 0)

class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def reply(self, code, body, kind="application/json; charset=utf-8"):
        b = body if isinstance(body, bytes) else body.encode("utf8")
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        try: self.wfile.write(b)
        except OSError: pass

    def auth_key(self):
        a = self.headers.get("Authorization", "")
        return a[len("Bearer "):] if a.startswith("Bearer ") else None

    def do_GET(self):
        if self.path.startswith(PREFIX + "/active"):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            model = (q.get("model") or [""])[0]
            return self.reply(200, str(active(model)), "text/plain; charset=utf-8")
        if self.path != PREFIX + "/models":
            return self.reply(404, "not found", "text/plain; charset=utf-8")
        key = self.auth_key()
        if key is None:
            return self.reply(401, '{"error": "missing api key"}')
        if key == "http401":
            return self.reply(401, '{"error": "Invalid API key"}')
        if key == "http500":
            return self.reply(500, "models boom " + "ñ🗺️" * 300)
        if key == "junk":
            return self.reply(200, "not json")
        if key == "nondict":
            return self.reply(200, "[1, 2]")
        if key == "nodata":
            return self.reply(200, '{"models": []}')
        if key == "dictdata":
            return self.reply(200, '{"data": {"id": 1}}')
        if key == "listitem":
            return self.reply(200, '{"data": ["x"]}')
        if key.startswith("slowmodels:"):
            mark(key, 1)
            try:
                time.sleep(30)
            except OSError:
                pass
            finally:
                mark(key, -1)
            return
        items = [
            {"id": f"key={key}", "name": "A"},
            {"name": "B"},
            {"id": "ñandú/model", "name": "ñ"},
            {"foo": 1},
            {"id": None, "name": "nullid"},
        ]
        self.reply(200, json.dumps({"data": items}, ensure_ascii=False))

    def sse(self, text):
        return text.encode("utf8")

    def do_POST(self):
        if self.path != PREFIX + "/chat/completions":
            return self.reply(404, "not found", "text/plain; charset=utf-8")
        n = int(self.headers.get("Content-Length", 0))
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return self.reply(400, '{"error": "bad request body"}')
        key = self.auth_key()
        if key is None:
            return self.reply(401, '{"error": "missing api key"}')
        if key == "http401":
            return self.reply(401, '{"error": "Invalid API key"}')
        if key == "http500":
            return self.reply(500, "boom " + "ñ🗺️" * 300)
        model = body.get("model")
        if isinstance(model, str) and model.startswith("slow:"):
            mark(model, 1)
            try:
                time.sleep(30)
                self.reply(200, json.dumps({"choices": [{"message": {"role": "assistant", "content": "tarde"}}]}))
            except OSError:
                pass
            finally:
                mark(model, -1)
            return
        if isinstance(model, str) and model.startswith("delay:"):
            mark(model, 1)
            try:
                time.sleep(1.0)
                self.reply(200, json.dumps({"choices": [{"message": {"role": "assistant", "content": "tarde"}}]}))
            except OSError:
                pass
            finally:
                mark(model, -1)
            return
        if model == "missing":
            return self.reply(404, '{"error": "model not found"}')
        if model == "nondict":
            return self.reply(200, "[1, 2]")
        if model == "badjson":
            return self.reply(200, "not json")
        if model == "server500":
            return self.reply(500, "boom " + "ñ🗺️" * 300)
        stream = body.get("stream") is True
        if stream:
            return self.stream(model, body, key)
        content = None
        usage = None
        if model == "empty":
            return self.reply(200, '{"choices": []}')
        if isinstance(model, str) and model.startswith("big:"):
            return self.reply(200, json.dumps({"choices": [{"message": {"role": "assistant", "content": "x" * int(model[4:])}}]}))
        if model == "nochoices":
            return self.reply(200, "{}")
        if model == "nullcontent":
            return self.reply(200, '{"choices": [{"message": {"content": null}}], "usage": {"total_tokens": 1}}')
        if model == "nomsg":
            return self.reply(200, '{"choices": [{}]}')
        if model == "ansi":
            content = "\x1b[31mRojo\x1b[0m ñ"
        elif model == "usage":
            content = "x"
            usage = {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12, "price": 0.5,
                     "nested": {"a": [1, True, None, "ñ"], "b": {}}}
        elif model == "usageempty":
            content = "y"
            usage = {}
        elif model == "rich":
            content = {"x": [1, "ñ", None], "b": True}
            usage = {"total_tokens": 1}
        elif model == "bigint":
            content = "big"
            usage = {"big": 123456789012345678901234567890, "neg": -9223372036854775809, "f": 1.0}
        elif model == "echo":
            summary = {"path": self.path, "auth": self.headers.get("Authorization"),
                       "content_type": self.headers.get("Content-Type"), "body": body}
            content = json.dumps(summary, ensure_ascii=False, sort_keys=True)
        else:
            content = "Hola ñ 🗺️"
            usage = {"prompt_tokens": 10, "completion_tokens": 3, "total_tokens": 13}
        out = {"choices": [{"message": {"role": "assistant", "content": content}}]}
        if usage is not None:
            out["usage"] = usage
        self.reply(200, json.dumps(out, ensure_ascii=False))

    def delta(self, content):
        return "data: " + json.dumps({"choices": [{"delta": {"content": content}}]}, ensure_ascii=False) + "\n\n"

    def stream(self, model, body, key):
        kind = "text/event-stream; charset=utf-8"
        if isinstance(model, str) and model.startswith("slowstream:"):
            try:
                self.send_response(200)
                self.send_header("Content-Type", kind)
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.flush()
                mark(model, 1)
                time.sleep(30)
            except OSError:
                pass
            finally:
                mark(model, -1)
            return
        if isinstance(model, str) and model.startswith("delaystream:"):
            try:
                self.send_response(200)
                self.send_header("Content-Type", kind)
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.flush()
                mark(model, 1)
                time.sleep(1.0)
                self.wfile.write(self.sse(self.delta("tarde") + "data: [DONE]\n\n"))
                self.wfile.flush()
            except OSError:
                pass
            finally:
                mark(model, -1)
            return
        if model == "sseempty":
            return self.reply(200, 'data: {"choices": []}\n\n', kind)
        if model == "ssemidempty":
            text = self.delta("Ho") + 'data: {"choices": []}\n\n' + self.delta("fin")
            return self.reply(200, text, kind)
        if model == "ssedone":
            text = self.delta("uno") + self.delta("dos") + "data: [DONE]\n\n" + self.delta("tres") + 'data: {"choices": []}\n\n'
            return self.reply(200, text, kind)
        if model == "ssebad":
            parts = [
                "data: {oops\n", ": keep-alive\n", "event: ping\n", "data:notspace\n",
                'data:  {"choices": [{"delta": {"content": "A"}}]}\n',
                "data: " + json.dumps({"choices": [{"delta": {"content": "B"}}]}, ensure_ascii=False) + "\n",
                'data: {"choices": [{"delta": {"content": ""}}]}\n',
                'data: {"choices": [{}]}\n',
                'data: {"choices": [{"delta": {}}]}\n',
                'data: {"choices": [{"delta": {"content": null}}]}\n',
                "data: [DONE] \n",
                self.delta("Z"),
            ]
            return self.reply(200, "".join(parts), kind)
        if model == "ssecrlf":
            text = "data: {\"choices\": [{\"delta\": {\"content\": \"X\"}}]}\r\n\r\ndata: {\"choices\": [{\"delta\": {\"content\": \"Y\"}}]}\rdata: [DONE]\r"
            return self.reply(200, text, kind)
        if model == "ssenel":
            text = self.delta("Hola\u0085mundo") + self.delta(" fin\u2028!")
            return self.reply(200, text, kind)
        if model == "sseansi":
            text = self.delta("\x1b[31m") + self.delta("Rojo\x1b[0m ñ") + self.delta("!")
            return self.reply(200, text, kind)
        if model == "ssenumber":
            return self.reply(200, 'data: {"choices": [{"delta": {"content": 5}}]}\n\n', kind)
        if model == "echostream":
            summary = {"path": self.path, "auth": self.headers.get("Authorization"),
                       "content_type": self.headers.get("Content-Type"), "body": body}
            text = json.dumps(summary, ensure_ascii=False, sort_keys=True)
            mid = len(text) // 2
            return self.reply(200, self.delta(text[:mid]) + self.delta(text[mid:]) + "data: [DONE]\n\n", kind)
        text = self.delta("Ho") + self.delta("la ñ ") + self.delta("🗺️") + "data: [DONE]\n\n"
        self.reply(200, text, kind)

if __name__ == "__main__":
    http.server.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
