"""Stands in for the SeaClip-Lite FastAPI backend so both wrappers see the same answers.

Paths start with an optional mode segment: /err500/api/issues, /badjson/health, /echo/api/issues...
Without a mode they behave as the normal stateful backend. /__reset clears the state."""
import http.server, json, sys, time, urllib.parse

STATE = {"issues": {}, "next_issue": 1, "schedules": {}, "next_schedule": 1, "pipelines": {}, "slow_received": 0}

def reset():
    STATE["issues"] = {}; STATE["next_issue"] = 1
    STATE["schedules"] = {}; STATE["next_schedule"] = 1
    STATE["pipelines"] = {}
    STATE["slow_received"] = 0

MODES = {"err500", "status404", "badjson", "badjson2", "emptyjson", "healthlist", "badtype",
         "baditem", "echo", "echobody", "creatednoid", "pipemissing", "pipestring", "slowness",
         "odd", "empty", "ansi", "slow"}

class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def send_body(self, code, body, kind="application/json", raw=False):
        if raw:
            b = body if isinstance(body, bytes) else body.encode("utf-8")
        else:
            b = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        try:
            self.wfile.write(b)
        except BrokenPipeError:
            pass

    def read_body(self):
        n = int(self.headers.get("Content-Length", 0) or 0)
        return self.rfile.read(n) if n else b""

    def split(self):
        parsed = urllib.parse.urlsplit(self.path)
        parts = parsed.path.lstrip("/").split("/")
        mode = "ok"
        if parts and parts[0] in MODES:
            mode = parts.pop(0)
        return mode, "/" + "/".join(parts), parsed.query

    def handle_any(self, method):
        mode, path, query = self.split()
        raw = self.read_body()
        if path == "/__reset":
            reset(); return self.send_body(200, {"reset": True})
        if path == "/__state":
            return self.send_body(200, STATE)
        if mode == "slowness":
            time.sleep(0.12)
        if mode == "slow":
            STATE["slow_received"] += 1
            time.sleep(1.2)
        if mode == "err500":
            return self.send_body(500, "boom", "text/plain", raw=True)
        if mode == "status404":
            return self.send_body(404, {"error": "nope"})
        if mode == "badjson":
            return self.send_body(200, "not json", "application/json", raw=True)
        if mode == "badjson2":
            return self.send_body(200, '{"a":', "application/json", raw=True)
        if mode == "emptyjson":
            return self.send_body(200, b"", "application/json", raw=True)
        if mode == "badtype":
            return self.send_body(200, "nope")
        if mode == "baditem":
            if path == "/api/issues" and method == "GET":
                return self.send_body(200, ["x"])
            return self.send_body(200, "nope")
        if mode == "echo":
            if path == "/health" and method == "GET":
                return self.send_body(200, {"method": method, "path": path, "query": query})
            if method == "GET":
                return self.send_body(200, [{"id": "echo", "title": query, "status": method, "priority": path}])
            return self.send_body(200, [{"id": "echo", "title": query, "status": method, "priority": path}])
        if mode == "echobody":
            return self.send_body(200, {"id": "echo", "method": method, "path": path, "query": query,
                                        "body": raw.decode("utf-8", "replace")})
        if path == "/health":
            if mode == "ansi":
                return self.send_body(200, {"status": "a\x1b[31mred"})
            if mode == "healthlist":
                return self.send_body(200, [1, "ñ"])
            if mode == "odd":
                return self.send_body(200, {"z": None, "b": True, "f": 1.5, "n": -3, "s": "ñ 🗺️", "d": {"k": "v"}, "l": ["a", 2]})
            return self.send_body(200, {"status": "ok", "version": "1.2.3", "nested": {"a": [1, None, True], "ñ": "🗺️"},
                                        "ok": True, "none": None, "float": 1.5})
        if path == "/api/issues":
            if method == "GET":
                if mode == "ansi":
                    return self.send_body(200, [{"id": "ansi-1", "title": "a\x1b[31mred\x1b[0m", "status": "backlog", "priority": "high"}])
                if mode == "empty":
                    return self.send_body(200, [])
                if mode == "odd":
                    return self.send_body(200, [
                        {"id": "abcdefghijklmnop", "title": "x" * 50 + " ñ 🗺️", "status": "backlog", "priority": "high"},
                        {"title": "sin id", "status": None},
                    ])
                q = urllib.parse.parse_qs(query, keep_blank_values=True)
                items = list(STATE["issues"].values())
                if "status" in q: items = [i for i in items if i.get("status") == q["status"][0]]
                if "priority" in q: items = [i for i in items if i.get("priority") == q["priority"][0]]
                if "search" in q: items = [i for i in items if q["search"][0] in i.get("title", "")]
                if "limit" in q:
                    try: n = int(q["limit"][0])
                    except ValueError: n = 0
                    if n >= 0: items = items[:n]
                return self.send_body(200, items)
            if method == "POST":
                body = json.loads(raw.decode("utf-8") or "{}")
                if mode == "creatednoid":
                    return self.send_body(200, {"title": body.get("title")})
                if mode == "odd":
                    return self.send_body(200, {"id": "ñ🗺️-id", "title": body.get("title"), "extra": None})
                n = STATE["next_issue"]; STATE["next_issue"] += 1
                iid = f"iss-{n:04d}"
                item = {"id": iid, "title": body.get("title", ""), "description": body.get("description", ""),
                        "priority": body.get("priority", ""), "status": "backlog"}
                STATE["issues"][iid] = item
                return self.send_body(200, item)
        if path.startswith("/api/issues/"):
            rest = path[len("/api/issues/"):]
            if "/" in rest:
                iid, action = rest.split("/", 1)
            else:
                iid, action = rest, ""
            if method == "DELETE" and action == "":
                if iid not in STATE["issues"]:
                    return self.send_body(404, {"detail": "Not Found"})
                gone = STATE["issues"].pop(iid)
                return self.send_body(200, {"deleted": iid, "issue": gone})
            if method == "POST" and action in ("move", "status"):
                if iid not in STATE["issues"]:
                    return self.send_body(404, {"detail": "Not Found"})
                body = json.loads(raw.decode("utf-8") or "{}")
                if action == "move":
                    STATE["issues"][iid]["status"] = body.get("column", "")
                    return self.send_body(200, {"ok": True, "id": iid, "column": body.get("column")})
                STATE["issues"][iid]["status"] = body.get("status", "")
                return self.send_body(200, {"ok": True, "id": iid, "status": body.get("status")})
        if path.startswith("/api/pipeline/"):
            rest = path[len("/api/pipeline/"):]
            if "/" in rest:
                iid, action = rest.rsplit("/", 1)
            else:
                iid, action = rest, ""
            if method == "POST" and action == "start":
                body = json.loads(raw.decode("utf-8") or "{}")
                p = {"issue_id": iid, "current_stage": "triage", "status": "running", "mode": body.get("mode")}
                STATE["pipelines"][iid] = p
                return self.send_body(200, {"started": True, "issue_id": iid, "mode": body.get("mode")})
            if method == "GET" and action == "status":
                if mode == "pipemissing":
                    return self.send_body(200, {"issue_id": iid})
                if mode == "pipestring":
                    return self.send_body(200, "nope")
                if iid not in STATE["pipelines"]:
                    return self.send_body(404, {"detail": "Not Found"})
                return self.send_body(200, STATE["pipelines"][iid])
            if method == "POST" and action == "resume":
                if iid in STATE["pipelines"]:
                    STATE["pipelines"][iid]["status"] = "running"
                return self.send_body(200, {"resumed": True, "issue_id": iid})
            if method == "POST" and action == "stop":
                if iid in STATE["pipelines"]:
                    STATE["pipelines"][iid]["status"] = "stopped"
                return self.send_body(200, {"stopped": True, "issue_id": iid})
        if path == "/api/scheduler/add" and method == "POST":
            body = json.loads(raw.decode("utf-8") or "{}")
            n = STATE["next_schedule"]; STATE["next_schedule"] += 1
            sid = f"sched-{n:04d}"
            STATE["schedules"][sid] = body
            return self.send_body(200, {"added": True, "id": sid})
        if path.startswith("/api/scheduler/") and path.endswith("/sync") and method == "POST":
            sid = path[len("/api/scheduler/"):-len("/sync")]
            if sid not in STATE["schedules"] and not sid.startswith("any-"):
                return self.send_body(404, {"detail": "Not Found"})
            return self.send_body(200, {"synced": True, "schedule_id": sid})
        return self.send_body(404, {"detail": "Not Found"})

    def do_GET(self): self.handle_any("GET")
    def do_POST(self): self.handle_any("POST")
    def do_DELETE(self): self.handle_any("DELETE")

if __name__ == "__main__":
    http.server.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
