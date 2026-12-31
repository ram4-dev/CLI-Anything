"""A deterministic stand-in for JumpServer's REST API: answers from the request and echoes what it received."""
import http.server, json, sys, time, urllib.parse

LIST_SUFFIXES = (
    "/assets/hosts/", "/assets/devices/", "/assets/databases/", "/assets/webs/", "/assets/clouds/",
    "/assets/gpts/", "/assets/directories/", "/assets/customs/", "/assets/platforms/", "/assets/gateways/",
    "/assets/zones/", "/assets/nodes/", "/users/users/", "/users/groups/", "/perms/asset-permissions/",
    "/perms/my/assets/", "/accounts/accounts/", "/accounts/account-templates/", "/terminal/sessions/",
    "/terminal/commands/", "/terminal/terminals/", "/audits/login-logs/", "/audits/operate-logs/",
    "/audits/ftp-logs/", "/audits/password-change-logs/", "/audits/activities/", "/ops/jobs/", "/ops/adhocs/",
    "/ops/playbooks/", "/settings/settings/", "/labels/labels/", "/rbac/roles/", "/rbac/role-bindings/",
    "/orgs/",
)

ROW1 = {"id": "a1", "name": "Alpha ñ", "username": "ana", "role": "User", "source": "local",
    "is_active": True, "users_amount": 2, "assets_amount": 1, "date_expired": "2030-01-01",
    "privileged": False, "secret_type": "password", "asset": "1", "user": "1", "account": "acc1",
    "protocol": "ssh", "is_finished": False, "date_start": "2024-01-01T00:00:00Z", "input": "ls -la",
    "timestamp": "2024-01-01", "risk_level": "1", "action": "create", "resource_type": "Asset",
    "resource": "r1", "datetime": "2024-01-01", "email": "ana@example.com", "comment": "nota"}
ROW2 = {"id": "b2", "name": "Beta", "username": "beto", "is_active": False, "nested": {"k": [1, 2]},
    "emoji": "🗺️", "long": "x" * 70}

TREE = [{"id": "n1", "name": "Root", "value": "root-key", "children": [
    {"id": "n2", "name": "Child", "children": []}, {"id": "n3", "value": "hoja"}]},
    {"id": "n4", "name": "Other"}]

SPECIAL = {
    "err400": (400, {"detail": "Bad request detail"}),
    "err400none": (400, {"detail": None}),
    "err400error": (400, {"error": "Error key message"}),
    "err400obj": (400, {"foo": "bar"}),
    "err400list": (400, [1, "dos", None]),
    "err401": (401, {"detail": "Unauthorized detail"}),
    "err404": (404, {"detail": "Not found"}),
    "err500": (500, {"detail": "Server exploded"}),
}

TEXT_SPECIAL = {
    "err400text": (400, b"plain text bad", "text/plain"),
    "err400empty": (400, b"", "text/plain"),
    "err500text": (500, b"internal text", "text/plain"),
    "badjson": (200, b"<html>nope\n</html>", "text/html"),
    "badjson2": (200, b'{"a":', "application/json"),
    "emptybody": (200, b"", "application/json"),
    "spacesbody": (200, b"   \n ", "application/json"),
}

JSON_SPECIAL = {
    "jsonstring": "hi", "jsonlist": [1, "dos", None], "jsonnull": None, "jsonnum": 5,
}

RETRY_STATE = {}

class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def reply(self, code, raw, kind="application/json", extra=None):
        b = raw if isinstance(raw, bytes) else json.dumps(raw, ensure_ascii=False).encode("utf8", "replace")
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(b)))
        for k, v in (extra or {}).items(): self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD": self.wfile.write(b)

    def handle_any(self):
        n = int(self.headers.get("Content-Length", 0) or 0)
        raw = self.rfile.read(n) if n else b""
        raw_text = raw.decode("utf8", "replace")
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        segments = [s for s in path.split("/") if s]
        headers = {
            "accept": self.headers.get("accept"), "content-type": self.headers.get("content-type"),
            "authorization": self.headers.get("authorization"), "x-jms-org": self.headers.get("x-jms-org"),
        }
        echo = {"method": self.command, "path": self.path, "headers": headers, "body": raw_text}

        # Retry markers: failures until enough time passed, keyed per client.
        if "slowretry" in segments or "retryafter" in segments:
            tag = "slowretry" if "slowretry" in segments else "retryafter"
            key = (tag, self.headers.get("User-Agent", ""))
            now = time.monotonic()
            if tag == "slowretry":
                RETRY_STATE.setdefault(key, now)
                if now - RETRY_STATE[key] < 0.9:
                    return self.reply(503, {"detail": "try again"}, extra={"Retry-After": "0"})
            else:
                if key not in RETRY_STATE:
                    RETRY_STATE[key] = now
                    return self.reply(503, {"detail": "try again"}, extra={"Retry-After": "1"})
                if now - RETRY_STATE[key] < 0.8:
                    return self.reply(503, {"detail": "try again"}, extra={"Retry-After": "1"})
            RETRY_STATE.pop(key, None)

        # Redirect markers: /r307/<port>/... and /r308/<port>/... go to another origin,
        # /r307same/... and /r308same/... to the same origin, and /r307cred/... carries fake userinfo.
        if len(segments) >= 3 and segments[0] in ("r307", "r308", "r307same", "r308same", "r307cred"):
            tag = segments[0]
            code = 307 if tag.startswith("r307") or tag == "r307cred" else 308
            if tag == "r307same" or tag == "r308same":
                target = f"http://127.0.0.1:{self.server.server_port}/" + "/".join(segments[1:])
            else:
                host = f"user:hunter2@127.0.0.1:{segments[1]}" if tag == "r307cred" else f"127.0.0.1:{segments[1]}"
                target = f"http://{host}/" + "/".join(segments[2:])
            if parsed.query:
                target += "?" + parsed.query
            return self.reply(code, b"", extra={"Location": target})

        # Special response markers can be in any path segment (a session base URL can carry one).
        for seg in segments:
            if seg in SPECIAL:
                code, body = SPECIAL[seg]
                return self.reply(code, body)
            if seg in TEXT_SPECIAL:
                code, body, kind = TEXT_SPECIAL[seg]
                return self.reply(code, body, kind)
            if seg in JSON_SPECIAL:
                return self.reply(200, JSON_SPECIAL[seg])

        if path == "/api/v1/authentication/auth/":
            try: creds = json.loads(raw_text) if raw_text else {}
            except Exception: creds = {}
            user = creds.get("username")
            pw = creds.get("password")
            if user == "badjson": return self.reply(200, b"<html>x</html>", "text/html")
            if user == "listjson": return self.reply(200, [1])
            if user == "notoken": return self.reply(200, {"other": 1})
            if pw == "wrong": return self.reply(401, {"detail": "Invalid credentials"})
            if pw == "boom": return self.reply(500, {"detail": "boom"})
            if pw == "text500": return self.reply(500, b"boom text", "text/plain")
            if user == "boomtoken": return self.reply(200, {"token": "boomtoken"})
            if user == "badtoken": return self.reply(200, {"token": "badtoken"})
            return self.reply(200, {"token": "tok-" + str(user), "extra": "ignored"})

        if path == "/api/v1/users/profile/":
            auth = headers["authorization"]
            if auth == "Token badtoken": return self.reply(401, {"detail": "Invalid token"})
            if auth == "Token boomtoken": return self.reply(500, {"detail": "boom token"})
            if auth == "Token htmlprofile": return self.reply(200, b"<html>p</html>", "text/html")
            if auth == "Token listprofile": return self.reply(200, [1, 2])
            if auth == "Token nofields": return self.reply(200, {})
            return self.reply(200, {"id": "u1", "username": "admin", "name": "Administrator ñ", "role": "Administrator", "email": "admin@example.com"})

        if path.startswith("/api/v1/orgs/") and len(segments) == 4:
            org = segments[3]
            return self.reply(200, {"id": org, "name": "Org " + org})

        if path == "/api/v1/assets/nodes/children/tree/":
            return self.reply(200, TREE)
        if path.startswith("/api/v1/assets/nodes/") and path.endswith("/children/"):
            return self.reply(200, TREE[:1])
        if path.startswith("/api/v1/terminal/sessions/") and path.endswith("/replay/"):
            sid = segments[4] if len(segments) > 4 else ""
            if sid == "nourl": return self.reply(200, {"other": "x"})
            return self.reply(200, {"url": "/replay/" + sid, "replay_url": "/other"})
        if path == "/api/v1/settings/public/":
            if "nover" in segments: return self.reply(200, {"VERSION": "4.0"})
            if "noversion" in segments: return self.reply(200, {})
            if "listpublic" in segments: return self.reply(200, [1])
            return self.reply(200, {"XPACK_VERSION": "4.0.1", "VERSION": "4.0"})
        if path == "/api/v1/health/":
            return self.reply(200, {"status": "up", "version": "4.0"})

        # Echo with a paginated shape for list endpoints, a plain object otherwise.
        is_list = any(path.endswith(s) for s in LIST_SUFFIXES) and self.command == "GET"
        if is_list:
            row = dict(ROW1); row["echo_path"] = self.path
            row2 = dict(ROW2); row2["echo_path"] = self.path
            return self.reply(200, {"count": 2, "results": [row, row2], "echo": echo})
        answer = {"echo": echo, "id": "obj1", "name": "Obj ñ", "username": "admin", "is_active": True, "nested": {"k": [1, 2]}}
        return self.reply(200, answer)

    do_GET = handle_any
    do_POST = handle_any
    do_PUT = handle_any
    do_PATCH = handle_any
    do_DELETE = handle_any
    do_HEAD = handle_any

if __name__ == "__main__":
    http.server.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
