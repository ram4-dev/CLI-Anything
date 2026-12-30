"""A deterministic stand-in for WireMock's admin API, enough for both adapters (the real one is tested apart).

Besides /__admin it serves ordinary paths matched against the current stubs, and /__hits reports what reached
it (paths and whether an Authorization header was present), so a case can see which local server got a request."""
import http.server, json, sys, urllib.parse

def fresh():
    return {"stubs": [], "requests": [], "unmatched": [], "scenarios": [
        {"id": "s1", "name": "Tienda", "state": "Started", "possibleStates": ["Started", "carrito", "pagado"]},
        {"id": "s2", "name": "Otra", "state": "Started", "possibleStates": ["Started", "final"]},
        {"id": "s3", "name": "a/b ñ?&#", "state": "Started", "possibleStates": []},
        {"id": "s4", "name": 123, "state": None, "possibleStates": {"b": 1, "a": 2}},
    ], "settings": {"fixedDelay": 0, "proxyPass": None, "extra": 1.5},
        "recording": {"status": "NeverStarted"}, "next": 1, "hits": [], "slow_health": False, "slow_shutdown": False}

class H(http.server.BaseHTTPRequestHandler):
    st = fresh()
    def log_message(self, *a): pass
    def out(self, code, body=None, kind="application/json", raw=None):
        if raw is not None:
            b = raw
        elif body is None:
            b = b""
        elif isinstance(body, bytes):
            b = body
        else:
            text = json.dumps(body, ensure_ascii=False)
            try: b = text.encode()
            except UnicodeEncodeError: b = json.dumps(body, ensure_ascii=True).encode()
        self.send_response(code)
        if b: self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(b))); self.end_headers()
        if b:
            try: self.wfile.write(b)
            except (BrokenPipeError, ConnectionResetError): pass
    def read_json(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""
        if not raw: return None, raw
        return json.loads(raw.decode("utf-8")), raw
    def id_for(self, kind="stub"):
        n = H.st["next"]; H.st["next"] += 1
        pre = "%08x" % (0x10000000 + n)
        return pre + "-0000-4000-8000-000000000000"
    def do_GET(self): self.route()
    def do_POST(self): self.route()
    def do_PUT(self): self.route()
    def do_DELETE(self): self.route()
    def route(self):
        u = urllib.parse.urlsplit(self.path); p = urllib.parse.unquote(u.path); q = urllib.parse.parse_qs(u.query, keep_blank_values=True)
        auth = self.headers.get("Authorization")
        if p == "/__hits":
            return self.out(200, {"hits": H.st["hits"], "auth": bool(auth)})
        if p == "/__reset":
            H.st = fresh(); return self.out(200, {})
        if p == "/__seed" and self.command == "POST":
            body, _ = self.read_json()
            if isinstance(body, dict):
                for key in ("stubs", "requests", "unmatched", "scenarios", "settings", "recording", "slow_health", "slow_shutdown"):
                    if key in body: H.st[key] = body[key]
                if "next" in body: H.st["next"] = body["next"]
                if "hits" in body: H.st["hits"] = body["hits"]
            return self.out(200, {})
        if not p.startswith("/__admin/"):
            return self.serve_mapping(p, q, auth)
        body, raw = self.read_json()
        if p == "/__admin/reset":
            H.st = fresh(); return self.out(200, {})
        hit = {"method": self.command, "path": p, "raw_path": u.path, "query": u.query, "json": isinstance(body, (dict, list))}
        if auth is not None: hit["auth"] = True
        H.st["hits"].append(hit)
        st = H.st
        rest = p[len("/__admin"):]
        if rest == "/health":
            if st.get("slow_health"): import time; time.sleep(2)
            return self.out(200, {"status": "healthy"})
        if rest == "/version": return self.out(200, {"version": "3.9.9"})
        if rest == "/settings":
            if self.command == "GET": return self.out(200, st["settings"])
            if self.command == "PUT":
                if isinstance(body, dict): st["settings"].update(body)
                return self.out(200, st["settings"])
        if rest == "/mappings" and self.command == "GET":
            if q.get("limit", [None])[0] == "999":
                import time; time.sleep(3)
            if q.get("limit", [None])[0] == "777": return self.out(200, [])
            if q.get("limit", [None])[0] == "778": return self.out(200, None)
            if q.get("limit", [None])[0] == "779": return self.out(200, {"mappings": None, "total": 0})
            if q.get("limit", [None])[0] == "556": return self.out(200, {"mappings": [], "total": "Titulo muy largo con [bold]marcado[/] y ñ 🗺️ " * 2})
            if q.get("limit", [None])[0] == "557": return self.out(200, {"mappings": [], "total": "[/bad]"})
            if q.get("limit", [None])[0] == "558": return self.out(200, {"mappings": [], "total": "linea1\nlinea2"})
            if q.get("limit", [None])[0] == "560":
                big = [{"id": "%08x-0000-4000-8000-000000000000" % i, "name": "nombre " + str(i) + " " + "x" * 70,
                        "request": {"method": "GET", "url": "/u/" + "y" * 50}, "response": {"status": 200}} for i in range(4000)]
                return self.out(200, {"mappings": big, "total": len(big)})
            items = st["stubs"]
            total = len(items)
            off = int(q.get("offset", ["0"])[0] or 0)
            lim = q.get("limit", [None])[0]
            items = items[off:]
            if lim is not None: items = items[:int(lim)]
            return self.out(200, {"mappings": items, "meta": {"total": total}})
        if rest == "/mappings" and self.command == "POST":
            if body == {"__badjson": True}: return self.out(200, raw=b"not json", kind="text/plain")
            if body == {"__close": True}: self.connection.close(); return
            if not isinstance(body, dict): return self.out(400, {"errors": [{"code": 10}]})
            m = dict(body); m["id"] = m.get("id") or self.id_for(); m.setdefault("name", "stub " + str(m["id"])[:8])
            st["stubs"].append(m); return self.out(201, m)
        if rest == "/mappings/reset" and self.command == "POST":
            st["stubs"] = []; return self.out(200, {})
        if rest == "/mappings/save" and self.command == "POST":
            return self.out(200, {})
        if rest == "/mappings/import" and self.command == "POST":
            if not isinstance(body, dict) or not isinstance(body.get("mappings"), list): return self.out(422, {"errors": [{"code": 10}]})
            n = 0
            for m in body["mappings"]:
                if isinstance(m, dict):
                    c = dict(m); c.setdefault("id", self.id_for()); st["stubs"].append(c); n += 1
            return self.out(200, {"imported": n})
        if rest == "/mappings/find-by-metadata" and self.command == "POST":
            pat = body if isinstance(body, dict) else {}
            match = [m for m in st["stubs"] if all(m.get("metadata", {}).get(k) == v for k, v in pat.items() if k != "matchesJsonPath")]
            if not match and st["stubs"] and pat == {"nada": 1}: match = []
            return self.out(200, {"mappings": match})
        if rest.startswith("/mappings/"):
            sid = rest[len("/mappings/"):]
            idx = next((i for i, m in enumerate(st["stubs"]) if m.get("id") == sid), None)
            if self.command == "GET":
                if idx is None: return self.out(404, {"errors": [{"code": 30, "title": "No mapping"}]})
                return self.out(200, st["stubs"][idx])
            if self.command == "PUT":
                if idx is None: return self.out(404, {"errors": [{"code": 30}]})
                m = dict(body) if isinstance(body, dict) else {}; m["id"] = sid
                st["stubs"][idx] = m; return self.out(200, m)
            if self.command == "DELETE":
                if idx is None: return self.out(404, {"errors": [{"code": 30}]})
                st["stubs"].pop(idx); return self.out(200, {})
        if rest == "/requests" and self.command == "GET":
            e = st["requests"]; lim = q.get("limit", [None])[0]
            if lim is not None: e = e[:int(lim)]
            return self.out(200, {"serveEvents": e, "total": len(st["requests"])})
        if rest == "/requests" and self.command == "DELETE":
            st["requests"] = []; return self.out(200, {})
        if rest == "/requests/find" and self.command == "POST":
            pat = body if isinstance(body, dict) else {}
            url = pat.get("url"); meth = pat.get("method")
            res = [e for e in st["requests"] if (url is None or e["request"]["url"] == url) and (meth is None or e["request"]["method"] == meth)]
            return self.out(200, {"requests": res})
        if rest == "/requests/count" and self.command == "POST":
            pat = body if isinstance(body, dict) else {}
            url = pat.get("url"); meth = pat.get("method")
            res = [e for e in st["requests"] if (url is None or e["request"]["url"] == url) and (meth is None or e["request"]["method"] == meth)]
            return self.out(200, {"count": len(res)})
        if rest == "/requests/unmatched/near-misses" and self.command == "GET":
            return self.out(200, {"nearMisses": [{"request": e["request"], "matchResult": {"distance": 1.5}} for e in st["unmatched"][:2]]})
        if rest == "/requests/unmatched" and self.command == "GET":
            return self.out(200, {"requests": st["unmatched"]})
        if rest.startswith("/requests/"):
            rid = rest[len("/requests/"):]
            e = next((e for e in st["requests"] if e["id"] == rid), None)
            if self.command == "GET":
                if e is None: return self.out(404, {"errors": [{"code": 40}]})
                return self.out(200, e)
        if rest == "/scenarios" and self.command == "GET":
            return self.out(200, {"scenarios": st["scenarios"]})
        if rest == "/scenarios/reset" and self.command == "POST":
            for sc in st["scenarios"]: sc["state"] = "Started"
            return self.out(200, {})
        if rest.startswith("/scenarios/") and rest.endswith("/state") and self.command == "PUT":
            name = rest[len("/scenarios/"):-len("/state")]
            sc = next((s for s in st["scenarios"] if s["name"] == name), None)
            if sc is None: return self.out(404, {"errors": [{"code": 50}]})
            sc["state"] = body.get("state") if isinstance(body, dict) else None
            return self.out(200, {})
        if rest == "/recordings/status" and self.command == "GET":
            return self.out(200, st["recording"])
        if rest == "/recordings/start" and self.command == "POST":
            st["recording"] = {"status": "Recording", "targetBaseUrl": body.get("targetBaseUrl") if isinstance(body, dict) else None}
            if isinstance(body, dict) and "captureHeaders" in body: st["recording"]["captureHeaders"] = body["captureHeaders"]
            return self.out(200, st["recording"])
        if rest == "/recordings/stop" and self.command == "POST":
            st["recording"] = {"status": "Stopped"}
            return self.out(200, {"mappings": [{"request": {"method": "GET", "url": "/grabado"}, "response": {"status": 200}}]})
        if rest == "/recordings/snapshot" and self.command == "POST":
            return self.out(200, {"mappings": [{"request": {"method": "GET", "url": "/snap"}, "response": {"status": 204}}]})
        if rest == "/shutdown" and self.command == "POST":
            if st.get("slow_shutdown"): import time; time.sleep(2)
            self.connection.close(); return
        return self.out(404, {"errors": [{"code": 404, "title": "Not found"}]})
    def serve_mapping(self, p, q, auth):
        st = H.st; target = p + ("?" + urllib.parse.urlsplit(self.path).query if urllib.parse.urlsplit(self.path).query else "")
        m = next((m for m in st["stubs"] if m.get("request", {}).get("method") == self.command and m.get("request", {}).get("url") == target), None)
        rid = self.id_for()
        if m:
            ev = {"id": rid, "request": {"method": self.command, "url": target, "headers": {"Host": ["127.0.0.1"]}}, "responseDefinition": {"status": m.get("response", {}).get("status", 200)}, "wasMatched": True}
            st["requests"].append(ev)
            r = m.get("response", {})
            body = r.get("body")
            if body is not None:
                ctype = (r.get("headers") or {}).get("Content-Type", "text/plain")
                return self.out(int(r.get("status", 200)), raw=str(body).encode(), kind=ctype)
            return self.out(int(r.get("status", 200)), raw=b"")
        ev = {"id": rid, "request": {"method": self.command, "url": target}, "responseDefinition": {"status": 404}, "wasMatched": False}
        st["unmatched"].append(ev)
        return self.out(404, {"error": "no stub"})

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), H)
    srv.serve_forever()
