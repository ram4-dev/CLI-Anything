"""A deterministic stand-in for Exa's REST API: answers from the request and echoes what it received.

With `--redirect STATUS TARGET` every request answers that redirect to TARGET, so a client can be sent to
another stand-in on a second port.
"""
import http.server, json, sys, time

REDIRECT = None

def echo_results(body, headers, path, raw):
    summary = {
        "path": path,
        "raw_body": raw,
        "body": body,
        "x-api-key": headers.get("x-api-key"),
        "x-exa-integration": headers.get("x-exa-integration"),
        "user-agent": headers.get("user-agent"),
        "content-type": headers.get("content-type"),
    }
    return {
        "results": [{
            "title": "echo",
            "url": "https://example.com/echo",
            "id": "echo-1",
            "publishedDate": "2024-01-02T03:04:05.000Z",
            "author": "ñandú",
            "text": json.dumps(summary, ensure_ascii=False, sort_keys=True),
            "highlights": ["Hola ñ 🗺️"],
            "highlightScores": [0.9, -0.5],
            "summary": "Resumen",
        }],
        "costDollars": {"total": 0.005, "search": 0.001, "contents": {"pages": 1}, "extra": True},
    }

ODD = {
    "results": [
        {"url": "https://a", "title": "", "publishedDate": "2024-01-02T03:04:05.000Z", "author": {"firstName": "Ana"},
         "text": "line1\nline2\t", "highlights": ["  spaced  ", "segunda"], "highlightScores": [0.1], "summary": ""},
        {"url": "https://b", "title": "Only url"},
        {"url": "https://c", "title": "Long", "text": "x" * 500},
        {"url": "https://d", "title": "Sum", "summary": "  resumen  ", "text": "ignored"},
        {"title": 123, "url": 456, "published_date": "short", "author": 0},
        {"url": "https://n", "title": "Nulls", "publishedDate": None, "author": None, "highlights": None, "text": None, "summary": None},
    ],
    "costDollars": {"total": "free"},
}

MULTI = {
    "results": [
        {"title": "Uno ñ", "url": "https://example.com/1", "text": "cuerpo uno", "highlights": ["primera"], "highlightScores": [1]},
        {"title": "Dos 🗺️", "url": "https://example.com/2", "summary": "resumen dos", "publishedDate": "2023-12-31T23:59:59Z"},
    ],
}

def key_echo(method, headers, raw):
    """A compact answer that shows whether the request carried the key, the integration header and a body."""
    return {"results": [{"title": "key=" + str(headers.get("x-api-key")), "url": "https://example.com/echo", "id": "echo-1",
        "text": json.dumps({"method": method, "x-exa-integration": headers.get("x-exa-integration"), "content-type": headers.get("content-type"), "body": raw.decode("utf8", "replace")}, ensure_ascii=False, sort_keys=True)}]}

class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def reply(self, code, raw, kind="application/json"):
        b = raw if isinstance(raw, bytes) else json.dumps(raw, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)
    def redirect(self, status, location):
        self.send_response(status)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.end_headers()
    def do_GET(self):
        self.serve("GET")
    def do_POST(self):
        self.serve("POST")
    def serve(self, method):
        n = int(self.headers.get("Content-Length", 0) or 0)
        raw = self.rfile.read(n) if n else b""
        try: body = json.loads(raw) if raw else {}
        except Exception: body = {"raw": raw.decode("utf8", "replace")}
        headers = {k.lower(): v for k, v in self.headers.items()}
        if REDIRECT is not None:
            return self.redirect(REDIRECT[0], REDIRECT[1])
        if headers.get("x-api-key") == "badkey":
            return self.reply(401, {"error": "bad key"})
        if headers.get("x-api-key") == "warnkey":
            return self.reply(200, {"results": [], "warnings": [{"code": "IGNORED_FIELD", "path": "/category", "message": "Category is ignored."}]})
        if headers.get("x-api-key") == "topkey":
            return self.reply(200, [])
        special = body.get("query") if self.path == "/search" else (body.get("urls") or [""])[0] if self.path == "/contents" else ""
        if self.path == "/requirekey":
            if headers.get("x-api-key") == "testkey": return self.reply(200, key_echo(method, headers, raw))
            return self.reply(401, {"error": "missing key"})
        if self.path == "/keyecho":
            return self.reply(200, key_echo(method, headers, raw))
        if isinstance(special, str) and (special.startswith("hop302:") or special.startswith("hop307:")):
            return self.redirect(302 if special.startswith("hop302:") else 307, special[7:])
        if special in ("same302", "same307"):
            return self.redirect(302 if special == "same302" else 307, "/keyecho")
        if isinstance(special, str) and special.startswith("delay:"):
            open(special[6:], "w").write("1")
            time.sleep(1.0)
        if isinstance(special, str) and special.startswith("slow:"):
            open(special[5:], "w").write("1")
            time.sleep(10)
            return
        if isinstance(special, str) and special.startswith("slowbody:"):
            open(special[9:], "w").write("1")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", "35")
            self.end_headers()
            self.wfile.write(b'{"results":[')
            self.wfile.flush()
            time.sleep(10)
            return
        if special == "http500": return self.reply(500, b"boom text", "text/plain")
        if special == "http401": return self.reply(401, b'{"error":"bad key"}')
        if special == "badjson": return self.reply(200, b"<html>nope\n</html>", "text/html")
        if special == "longbad": return self.reply(200, b"x" * 600, "text/plain")
        if special == "emptybody": return self.reply(200, b"")
        if special == "spaces": return self.reply(200, b"   \n ")
        if special == "noresults": return self.reply(200, {"foo": 1})
        if special == "nullresults": return self.reply(200, {"results": None})
        if special == "strresults": return self.reply(200, {"results": "ab"})
        if special == "intresults": return self.reply(200, {"results": 1})
        if special == "bigresults": return self.reply(200, {"results": []})  # dict: iterates keys, none
        if special == "resultnum": return self.reply(200, {"results": [1]})
        if special == "badcost": return self.reply(200, {"results": [], "costDollars": 5})
        if special == "nullcost": return self.reply(200, {"results": [], "costDollars": None})
        if special == "empty": return self.reply(200, {"results": []})
        if special == "warn": return self.reply(200, {"results": [], "warnings": [{"code": "IGNORED_FIELD", "path": "/category", "message": "Category is ignored."}]})
        if special == "warn2": return self.reply(200, {"results": [], "warnings": [
            {"code": "A", "path": "/a", "message": "first"}, {"code": "B", "path": "/b", "message": "first"},
            {"bad": 1}, {"code": "C", "path": "/c", "message": "third"}, {"code": "A", "path": "/a", "message": "first"}]})
        if special == "warnbad": return self.reply(200, {"results": [], "warnings": "abc"})
        if special == "warnobj": return self.reply(200, {"results": [], "warnings": {"code": "A", "path": "/a", "message": "x"}})
        if special == "warnitem": return self.reply(200, {"results": [], "warnings": [1, None, {"code": "A", "path": "/a", "message": "x"}]})
        if special == "toplist": return self.reply(200, [])
        if special == "topstr": return self.reply(200, "hi")
        if special == "topnull": return self.reply(200, None)
        if special == "topnum": return self.reply(200, 5)
        if special == "statuses_str": return self.reply(200, {"results": [], "statuses": "abc"})
        if special == "statuses_int": return self.reply(200, {"results": [], "statuses": 5})
        if special == "statuses_item": return self.reply(200, {"results": [], "statuses": [1]})
        if special == "statuses_none": return self.reply(200, {"results": [], "statuses": None})
        if special == "statuses_ok": return self.reply(200, {"results": [], "statuses": [{"id": "x", "status": "ok"}]})
        if special == "ents_str": return self.reply(200, {"results": [{"url": "u", "entities": "abc"}]})
        if special == "ents_int": return self.reply(200, {"results": [{"url": "u", "entities": 5}]})
        if special == "ents_item": return self.reply(200, {"results": [{"url": "u", "entities": [1]}]})
        if special == "ents_bad": return self.reply(200, {"results": [{"url": "u", "entities": [{"type": "company", "id": "1"}]}]})
        if special == "ents_ok": return self.reply(200, {"results": [{"url": "u", "entities": [{"id": "1", "type": "company", "version": 1}]}]})
        if special == "hl_str": return self.reply(200, {"results": [{"url": "u", "highlights": "abc"}]})
        if special == "hl_obj": return self.reply(200, {"results": [{"url": "u", "highlights": {"a": "b"}}]})
        if special == "odd": return self.reply(200, ODD)
        if special == "multi": return self.reply(200, MULTI)
        if special == "long":
            return self.reply(200, {"results": [{"title": "Long", "url": "https://long", "text": ("línea\n" * 100) + "\x1b[31mfin\x1b[0m"}]})
        if self.path in ("/search", "/contents"):
            return self.reply(200, echo_results(body, headers, self.path, raw.decode("utf8", "replace")))
        self.reply(404, {"error": "nope"})

if __name__ == "__main__":
    args = sys.argv[2:]
    if args:
        status = int(args[0]); target = args[1]
        REDIRECT = (status, target)
    http.server.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
