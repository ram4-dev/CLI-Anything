"""A deterministic stand-in for AdGuardHome's REST API, so both implementations see the same answers.
Control endpoints (not recorded, no auth): /_reset clears hits and mode, /_mode?k=v sets behavior,
/_hits returns what was received (method, path, query, body, auth, cookie, content-type)."""
import base64, http.server, json, socket, struct, sys, threading, time, urllib.parse

MODE = {}
HITS = []
HOLD = {"on": False, "event": threading.Event()}

class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def out(self, code, body=b"", kind="application/json"):
        b = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        if b: self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        try: self.wfile.write(b)
        except (BrokenPipeError, ConnectionResetError): pass
    def go(self):
        u = urllib.parse.urlsplit(self.path)
        p = u.path
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n).decode("utf-8", "replace") if n else ""
        if p == "/_reset":
            HITS.clear(); MODE.clear()
            HOLD["event"].set(); HOLD["event"] = threading.Event(); HOLD["on"] = False
            return self.out(200, {})
        if p == "/_mode":
            for k, v in urllib.parse.parse_qsl(u.query):
                if v == "": MODE.pop(k, None)
                else: MODE[k] = v
            return self.out(200, MODE)
        if p == "/_hits":
            return self.out(200, HITS)
        if p == "/_held":
            return self.out(200, {"held": HOLD["on"]})
        if p == "/_release":
            HOLD["event"].set()
            return self.out(200, {})
        HITS.append({
            "method": self.command, "path": p, "query": u.query, "body": raw,
            "auth": self.headers.get("Authorization"), "cookie": self.headers.get("Cookie"),
            "content_type": self.headers.get("Content-Type"),
        })
        if not p.startswith("/control/"):
            return self.out(404, {"message": "Not Found"})
        rawmode = MODE.get("raw", "")
        if rawmode == "close":
            self.close_connection = True
            try: self.connection.close()
            except OSError: pass
            return
        if rawmode == "garbage":
            try:
                self.wfile.write(bytes([78,79,84,32,72,84,84,80,32,65,84,32,65,76,76,13,10,13,10]))
                self.wfile.flush()
            except OSError: pass
            self.close_connection = True
            return
        if rawmode == "reset":
            try:
                self.connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
                self.connection.close()
            except OSError: pass
            self.close_connection = True
            return
        if rawmode == "hang_body":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", "40")
            self.end_headers()
            try:
                self.wfile.write(b'{"a": '); self.wfile.flush()
                time.sleep(float(MODE.get("seconds", "12")))
            except OSError: pass
            self.close_connection = True
            return
        want = MODE.get("auth")
        if want:
            good = "Basic " + base64.b64encode(want.encode()).decode()
            if self.headers.get("Authorization") != good:
                return self.out(401, {"message": "Unauthorized"})
        resp = MODE.get("respond", "")
        if resp == "text": return self.out(200, b"hola \xc3\xb1\n", "text/plain; charset=utf-8")
        if resp == "badjson": return self.out(200, b'{"a": ', "application/json")
        if resp == "empty": return self.out(200, b"", "application/json")
        if resp == "null": return self.out(200, b"null", "application/json")
        if resp == "list": return self.out(200, [1, "a", {"b": True}, None, 1.5])
        if resp == "num": return self.out(200, b"42", "application/json")
        if resp == "clients_bad": return self.out(200, {"clients": 5})
        if resp == "clients_str": return self.out(200, {"clients": {"a": 1}})
        if resp == "status204": return self.out(204, b"")
        if resp == "status401": return self.out(401, {"message": "Unauthorized"})
        if resp == "status500": return self.out(500, b"server error\n", "text/plain")
        if resp == "unicode_escaped":
            return self.out(200, json.dumps({"name": "ñandú 🗺", "html": "<&>", "q": '"'}).encode("ascii"), "application/json")
        if resp == "unicode_raw":
            return self.out(200, json.dumps({"name": "ñandú 🗺", "html": "<&>", "n": 1.0}).encode("utf-8"), "application/json")
        if resp == "redirect":
            self.send_response(302); self.send_header("Location", "/control/version"); self.send_header("Content-Length", "0"); self.end_headers(); return
        if resp == "cookie":
            self.send_response(200); self.send_header("Set-Cookie", "sid=abc; Path=/"); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", "2"); self.end_headers(); self.wfile.write(b"{}"); return
        if resp == "echo" or (resp == "echo_post" and self.command == "POST"):
            body = raw
            try: body = json.loads(raw) if raw else None
            except ValueError: pass
            ans = {"method": self.command, "path": p, "query": u.query}
            if body is not None: ans["body"] = body
            return self.out(200, ans)
        if resp == "big":
            return self.out(200, {"data": "ñ" * 500000})
        if resp == "big_two_step":
            size = int(MODE.get("size", "60000000"))
            if self.command == "GET" and p in ("/control/filtering/status", "/control/querylog_config"):
                if MODE.get("hold") == "1":
                    ev = HOLD["event"]; HOLD["on"] = True
                    try: ev.wait(float(MODE.get("hold_seconds", "20")))
                    finally: HOLD["on"] = False
                if p == "/control/filtering/status":
                    return self.out(200, b'{"enabled":true,"interval":12,"filters":[],"pad":"' + b"x" * size + b'"}')
                return self.out(200, b'{"enabled":true,"interval":24,"pad":"' + b"x" * size + b'"}')
        if resp == "delay_body":
            part1 = b'{"version": "v0.107.0", "pad": "'
            part2 = b'x' * 100 + b'"}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(part1) + len(part2)))
            self.end_headers()
            try:
                self.wfile.write(part1); self.wfile.flush()
                time.sleep(float(MODE.get("seconds", "0.3")))
                self.wfile.write(part2); self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass
            return
        if resp == "delay":
            time.sleep(float(MODE.get("seconds", "0.3")))
        # Normal fixtures
        if self.command == "GET":
            if p == "/control/status":
                return self.out(200, {"version": "v0.107.0", "running": True, "protection_enabled": True, "dns_addresses": ["127.0.0.1", "::1"],
                    "num_dns_queries": 42, "avg_processing_time": 0.00123, "ñ": "🗺", "nested": {"a": [1, 2.5, None], "b": False}})
            if p == "/control/version": return self.out(200, {"version": "v0.107.1", "revision": "abc123"})
            if p == "/control/filtering/status":
                return self.out(200, {"enabled": True, "interval": 12, "filters": [{"name": "a", "url": "http://x/a"}, {"name": "b"}]})
            if p == "/control/parental/status": return self.out(200, {"enabled": False})
            if p == "/control/safebrowsing/status": return self.out(200, {"enabled": True})
            if p == "/control/safesearch/status": return self.out(200, {"enabled": False, "bing": True})
            if p == "/control/blocked_services/get": return self.out(200, {"ids": ["youtube", "tiktok"]})
            if p == "/control/clients":
                return self.out(200, {"clients": [{"name": "pc", "ids": ["192.168.1.2", "aa:bb"], "use_global_settings": True}, {"name": "ñandú 🗺", "ids": []}]})
            if p == "/control/stats": return self.out(200, {"num_dns_queries": 10, "top_queried_domains": {"a.org": 5, "b.org": 3}})
            if p == "/control/stats_config": return self.out(200, {"interval": 90})
            if p == "/control/querylog_config": return self.out(200, {"enabled": True, "interval": 24})
            if p == "/control/querylog": return self.out(200, {"data": [{"question": {"name": "a.org"}}], "query": u.query})
            if p == "/control/rewrite/list": return self.out(200, [{"domain": "x.local", "answer": "1.2.3.4"}, "texto"])
            if p == "/control/dhcp/status": return self.out(200, {"enabled": False, "v4": {"gw_ip": "192.168.1.1"}})
            if p == "/control/dhcp/leases": return self.out(200, [{"mac": "aa:bb", "ip": "192.168.1.2", "hostname": "pc"}, {"mac": "cc:dd"}])
            if p == "/control/tls/status": return self.out(200, {"enabled": True, "certificate": "x", "key": "y"})
        return self.out(200, {})

    do_GET = do_POST = do_PUT = do_DELETE = go

if __name__ == "__main__":
    http.server.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
