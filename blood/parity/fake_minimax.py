"""A deterministic stand-in for the MiniMax API, so both implementations see the same answers (the real one is
tested apart). The Authorization header is only ever reported as yes/no, never echoed."""
import http.server, json, os, sys, time


class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(self, *a):
        pass

    def auth(self):
        v = self.headers.get("Authorization", "")
        return "yes" if v.startswith("Bearer ") else "no"

    def send(self, code, body=b"", kind="application/json"):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
            self.wfile.flush()
        except OSError:
            pass

    def send_json(self, code, obj):
        self.send(code, json.dumps(obj))

    def sse_start(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()

    def sse(self, text):
        try:
            self.wfile.write(text.encode("utf-8"))
            self.wfile.flush()
        except OSError:
            pass

    def read_body(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length", 0)) or 0)
        try:
            return json.loads(raw or b"{}")
        except ValueError:
            return {}

    def do_GET(self):
        if self.path.endswith("/redirect-target"):
            self.send_json(200, {"choices": [{"message": {"content": f"target method=GET auth={self.auth()} path={self.path}"}}]})
            return
        self.send(404, "nope", "text/plain")

    def do_POST(self):
        body = self.read_body()
        if self.path.endswith("/chat/completions"):
            self.chat(body)
        elif self.path.endswith("/t2a_v2"):
            self.tts(body)
        else:
            self.send(404, "nope", "text/plain")

    def marker(self, prompt):
        """A prompt `marker:<path>` creates the file after the body arrived and keeps the answer open."""
        if isinstance(prompt, str) and prompt.startswith("marker:"):
            try:
                open(prompt[7:], "w").write("started")
            except OSError:
                pass
            return True
        return False

    def notify(self, value):
        for prefix in ("notify:", "notify-error:"):
            if isinstance(value, str) and value.startswith(prefix):
                try:
                    open(value[len(prefix):], "w").write("request")
                except OSError:
                    pass
                return prefix
        return ""

    def last_content(self, body):
        msgs = body.get("messages")
        if isinstance(msgs, list) and msgs and isinstance(msgs[-1], dict):
            c = msgs[-1].get("content")
            return c if isinstance(c, str) else ""
        return ""

    def chat(self, body):
        prompt = self.last_content(body)
        model = body.get("model", "")
        if body.get("stream"):
            return self.chat_stream(body, prompt)
        if self.notify(prompt) == "notify-error:":
            return self.send(500, "falla")
        if self.marker(prompt):
            time.sleep(30)
        if prompt.startswith("marker-delay:"):
            try:
                open(prompt.split(":", 1)[1], "w").write("started")
            except OSError:
                pass
            time.sleep(0.5)
        if prompt.startswith("redirect:"):
            port = prompt.split(":", 1)[1]
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{port}/redirect-target")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if prompt == "redirect-same":
            self.send_response(302)
            self.send_header("Location", "/redirect-target")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if prompt == "bad-json":
            return self.send(200, "{not json")
        if prompt == "bad-utf8-body":
            return self.send(200, b'{"choices":[{"message":{"content":"caf\xe9"}}]}')
        if prompt == "bad-utf8-text":
            return self.send(200, b'caf\xe9', "text/plain")
        if prompt == "bad-json-long":
            return self.send(200, "x" * 600 + "{")
        if prompt == "status-404":
            return self.send(404, "no existe ñ")
        if prompt == "status-500":
            return self.send(500, "boom ñ " + "x" * 600)
        if prompt == "status-204":
            return self.send(204, b"")
        if prompt == "echo":
            info = {
                "path": self.path, "method": "POST", "auth": self.auth(), "model": model,
                "temperature": body.get("temperature"), "has_max_tokens": "max_tokens" in body,
                "max_tokens": body.get("max_tokens"), "n_messages": len(body.get("messages") or []),
                "last": prompt,
            }
            return self.send_json(200, {"choices": [{"message": {"content": json.dumps(info, ensure_ascii=False)}}]})
        if prompt == "usage-empty":
            return self.send_json(200, {"choices": [{"message": {"content": "ok"}}], "usage": {}})
        if prompt == "usage-null":
            return self.send_json(200, {"choices": [{"message": {"content": "ok"}}], "usage": None})
        if prompt == "no-choices":
            return self.send_json(200, {"usage": {"prompt_tokens": 1, "completion_tokens": 2, "total_tokens": 3}})
        if prompt == "choices-null":
            return self.send_json(200, {"choices": None})
        if prompt == "choices-empty":
            return self.send_json(200, {"choices": []})
        if prompt == "msg-missing":
            return self.send_json(200, {"choices": [{}]})
        if prompt == "content-num":
            return self.send_json(200, {"choices": [{"message": {"content": 123}}]})
        if prompt == "content-dict":
            return self.send_json(200, {"choices": [{"message": {"content": {"a": 1, "b": "ñ"}}}]})
        if prompt == "result-list":
            return self.send_json(200, [1, 2])
        if prompt == "content-multiline":
            return self.send_json(200, {"choices": [{"message": {"content": "línea 1\nlínea 2 🗺️"}}], "usage": {"prompt_tokens": 3, "total_tokens": 9}})
        self.send_json(200, {
            "choices": [{"message": {"role": "assistant", "content": "Hola ñ 🗺️"}}],
            "usage": {"prompt_tokens": 3, "completion_tokens": 4, "total_tokens": 7},
        })

    def chat_stream(self, body, prompt):
        stream_prompt = prompt
        marker = None
        if prompt.startswith("stream-marker:"):
            marker = prompt.split(":", 1)[1]
        if prompt in ("status-500", "status-404"):
            return self.send(500 if prompt == "status-500" else 404, "stream boom ñ")
        if self.notify(prompt) == "notify-error:":
            return self.send(500, "falla")
        if marker is not None:
            self.protocol_version = "HTTP/1.1"
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            def chunk(text):
                data = text.encode("utf-8")
                try:
                    self.wfile.write(f"{len(data):x}\r\n".encode("ascii") + data + b"\r\n")
                    self.wfile.flush()
                except OSError:
                    pass
            chunk("data: " + json.dumps({"choices": [{"delta": {"content": "Ho"}}]}) + "\n\n")
            try:
                open(marker, "w").write("started")
            except OSError:
                pass
            time.sleep(30)
            chunk("data: [DONE]\n\n")
            try:
                self.wfile.write(b"0\r\n\r\n")
                self.wfile.flush()
            except OSError:
                pass
            return
        self.sse_start()
        def line(obj):
            self.sse("data: " + json.dumps(obj) + "\n\n")
        if stream_prompt == "bad-utf8":
            try:
                self.wfile.write(b'data: {"choices":[{"delta":{"content":"caf\xe9"}}]}\n\n')
                self.wfile.write(b"data: [DONE]\n\n")
                self.wfile.flush()
            except OSError:
                pass
            return
        if stream_prompt == "nochoices":
            line({"choices": [{"delta": {"content": "Ho"}}]})
            line({"choices": []})
            line({"choices": [{"delta": {"content": "la"}}]})
            self.sse("data: [DONE]\n\n")
            return
        if stream_prompt == "content-num":
            line({"choices": [{"delta": {"content": 7}}]})
            self.sse("data: [DONE]\n\n")
            return
        if stream_prompt == "nodelta":
            self.sse("data: {bad\n\n")
            line({})
            line({"choices": [{}]})
            line({"choices": [{"delta": {}}]})
            self.sse(": comment\n\n")
            self.sse("data: [DONE]\n\n")
            return
        if stream_prompt == "no-data-prefix":
            self.sse("data:[DONE]\n\n")
            self.sse("event: ping\n\n")
            self.sse("data: [DONE]\n\n")
            return
        if stream_prompt == "empty":
            self.sse("data: [DONE]\n\n")
            return
        pieces = ["Ho", "la ñ ", "\u001b[31mrojo\u001b[0m", "🗺️", " fin"]
        for i, p in enumerate(pieces):
            line({"choices": [{"delta": {"content": p}}]})
            if marker and i == 0:
                try:
                    open(marker, "w").write("started")
                except OSError:
                    pass
                time.sleep(30)
        self.sse("data: [DONE]\n\n")
        self.sse("data: " + json.dumps({"choices": [{"delta": {"content": "ignored"}}]}) + "\n\n")

    def tts(self, body):
        text = body.get("text", "")
        if text in ("status-500", "status-404"):
            return self.send(500 if text == "status-500" else 404, "tts boom ñ")
        if self.notify(text) == "notify-error:":
            return self.send(500, "falla")
        if text.startswith("tts-marker:"):
            try:
                open(text.split(":", 1)[1], "w").write("started")
            except OSError:
                pass
            time.sleep(30)
        if text == "tts-cut":
            self.protocol_version = "HTTP/1.1"
            self.close_connection = True
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            data = ("data: " + json.dumps({"base_resp": {"status_code": 0}, "data": {"audio": "6162"}}) + "\n\n").encode("utf-8")
            try:
                self.wfile.write(f"{len(data):x}\r\n".encode("ascii") + data + b"\r\n")
                self.wfile.flush()
            except OSError:
                pass
            return
        self.sse_start()
        def event(obj):
            self.sse("data: " + json.dumps(obj, ensure_ascii=False) + "\n\n")
        if text == "tts-no-newline":
            event({"base_resp": {"status_code": 0}, "data": {"audio": "6162"}})
            self.sse("data: " + json.dumps({"base_resp": {"status_code": 0}, "data": {"audio": "6364"}}, ensure_ascii=False))
            return
        if text == "tts-cr-only":
            self.sse("data: " + json.dumps({"base_resp": {"status_code": 0}, "data": {"audio": "6162"}}, ensure_ascii=False) + "\r")
            self.sse("data: " + json.dumps({"base_resp": {"status_code": 0}, "data": {"audio": "6364"}}, ensure_ascii=False) + "\r")
            return
        if text == "tts-trailing-error":
            event({"base_resp": {"status_code": 0}, "data": {"audio": "6162"}})
            self.sse("data: " + json.dumps({"base_resp": {"status_code": 1004, "status_msg": "falló ñ"}}, ensure_ascii=False))
            return
        if text == "tts-hex-space":
            event({"base_resp": {"status_code": 0}, "data": {"audio": "6 162"}})
            event({"base_resp": {"status_code": 0}, "data": {"audio": "6364"}})
            self.sse("data: [DONE]\n\n")
            return
        if text == "empty":
            event({"base_resp": {"status_code": 0}, "data": {"status": 2}})
            self.sse("data: [DONE]\n\n")
            return
        if text == "api-error":
            event({"base_resp": {"status_code": 1004, "status_msg": "falló ñ"}})
            return
        if text == "api-error-missing":
            event({"base_resp": {"status_code": 1}})
            return
        if text == "api-error-string":
            event({"base_resp": {"status_code": "0", "status_msg": "cero texto"}})
            return
        if text == "api-error-zero-float":
            event({"base_resp": {"status_code": 0.0}, "data": {"audio": "6162"}})
            self.sse("data: [DONE]\n\n")
            return
        if text == "badhex":
            event({"base_resp": {"status_code": 0}, "data": {"audio": "zz"}})
            event({"base_resp": {"status_code": 0}, "data": {"audio": "6364"}})
            self.sse("data: [DONE]\n\n")
            return
        if text == "oddhex":
            event({"base_resp": {"status_code": 0}, "data": {"audio": "abc"}})
            self.sse("data: [DONE]\n\n")
            return
        if text == "mixed":
            self.sse(": keep alive\n\n")
            self.sse("data: {bad json\n\n")
            event({"base_resp": {"status_code": 0}, "data": {"audio": "61 62\n"}})
            self.sse("data:   \n\n")
            self.sse("data: [DONE]\n\n")
            event({"base_resp": {"status_code": 0}, "data": {"audio": "63"}})
            return
        if text == "data-null":
            event({"base_resp": {"status_code": 0}, "data": None})
            return
        if text == "audio-num":
            event({"base_resp": {"status_code": 0}, "data": {"audio": 5}})
            return
        if text == "bad-event":
            event([1, 2])
            return
        if text == "echo-request":
            info = {"path": self.path, "auth": self.auth(), "body": body}
            payload = json.dumps(info, sort_keys=True, ensure_ascii=False).encode("utf-8")
            event({"base_resp": {"status_code": 0}, "data": {"audio": payload.hex()}})
            self.sse("data: [DONE]\n\n")
            return
        event({"base_resp": {"status_code": 0}, "data": {"audio": "0001feff"}})
        event({"base_resp": {"status_code": 0}, "data": {"audio": "6d70332064617461"}})
        self.sse("data: [DONE]\n\n")


if __name__ == "__main__":
    httpserver = http.server.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), H)
    httpserver.daemon_threads = True
    httpserver.serve_forever()
