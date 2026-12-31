"""A deterministic stand-in for ChromaDB's v2 HTTP API, enough for both chromadb adapters.

Paths under a leading prefix choose how the server answers: /close closes the connection after reading,
/cutbody sends a short body, /status/404 forces a 404, /json/bad, /json/empty and /json/space send
damaged bodies, and /shape/<kind> sends odd response shapes. Reset through GET /__reset.
"""
import http.server, json, sys, urllib.parse

STATE = {"collections": [], "next": 1}
ID_SHAPES = {"idint": 5, "idnull": None, "idbool": True, "idfloat": 1.5, "idlist": [1, 2],
             "idbig": 123456789012345678901234567890}
ID_STR = {"idint": "5", "idnull": "None", "idbool": "True", "idfloat": "1.5",
          "idlist": "[1, 2]", "idbig": "123456789012345678901234567890"}

def fresh():
    STATE["collections"] = []
    STATE["next"] = 1

def find_collection(store, key):
    for c in store:
        if c.get("name") == key or c.get("id") == key:
            return c
    return None

class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"
    def log_message(self, *a): pass

    def out(self, code, body=b"", kind="application/json", extra=None):
        b = body if isinstance(body, bytes) else (b"" if body is None else json.dumps(body).encode("utf-8"))
        self.send_response(code)
        if b:
            self.send_header("Content-Type", kind)
        if extra:
            for k, v in extra: self.send_header(k, v)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        if b: self.wfile.write(b)

    def do_GET(self): self.go()
    def do_POST(self): self.go()
    def do_DELETE(self): self.go()

    def go(self):
        u = urllib.parse.urlsplit(self.path)
        if u.path == "/__reset":
            fresh(); return self.out(200, {})
        raw = u.path
        prefix = ""
        at = raw.find("/api/v2/")
        if at >= 0:
            prefix = raw[:at].strip("/")
            suffix_raw = raw[at + len("/api/v2/"):]
        else:
            suffix_raw = raw.lstrip("/")
        n = int(self.headers.get("Content-Length") or 0)
        body_bytes = self.rfile.read(n) if n else b""
        try:
            req_json = json.loads(body_bytes.decode("utf-8")) if body_bytes else None
        except Exception:
            req_json = None

        if prefix == "close":
            self.close_connection = True
            return
        if prefix == "cutbody":
            self.send_response(200); self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", "100"); self.end_headers()
            self.wfile.write(b"abc"); self.wfile.flush()
            self.close_connection = True
            return
        if prefix == "status/404":
            return self.out(404, {"detail": "missing"})
        if prefix == "status/500":
            return self.out(500, {"detail": "boom"})
        if prefix == "json/bad":
            return self.out(200, b"{bad", "application/json")
        if prefix == "json/empty":
            return self.out(200, b"", "application/json", [("Content-Length", "0")])
        if prefix == "json/space":
            return self.out(200, b" ", "application/json")
        if prefix in ("act500", "actbad", "actempty", "act404"):
            segs_a = [urllib.parse.unquote(s) for s in (suffix_raw.split("/") if suffix_raw else [])]
            pos = None
            for i in range(len(segs_a)):
                if segs_a[i:i + 4] == ["tenants", "default_tenant", "databases", "default_database"]:
                    pos = i + 4
            if pos is not None and len(segs_a) == pos + 2 and segs_a[pos] == "collections" and self.command == "GET":
                return self.out(200, {"id": "cid-act", "name": segs_a[pos + 1], "metadata": None})
            if prefix == "act500": return self.out(500, {"detail": "boom"})
            if prefix == "act404": return self.out(404, {"detail": "missing"})
            if prefix == "actbad": return self.out(200, b"{bad", "application/json")
            if prefix == "actempty": return self.out(200, b"", "application/json", [("Content-Length", "0")])
        if prefix.startswith("shape/"):
            kind = prefix[len("shape/"):]
            info_kinds = ("infonull", "infolist", "infomissingid", "infometa", "infometaempty")
            server_kinds = ("badheartbeat", "strheartbeat", "nullheartbeat", "intheartbeat", "nullversion", "numversion", "colsdict", "colsint", "colsitems")
            segs0 = [urllib.parse.unquote(s) for s in suffix_raw.split("/") if s]
            collections_pos = None
            for i in range(len(segs0)):
                if segs0[i:i + 4] == ["tenants", "default_tenant", "databases", "default_database"]:
                    collections_pos = i + 4
            if collections_pos is not None and len(segs0) >= collections_pos + 2 and segs0[collections_pos] == "collections":
                tail = segs0[collections_pos + 1:]
                if kind in ID_SHAPES:
                    if self.command == "GET" and len(tail) == 1:
                        return self.out(200, {"id": ID_SHAPES[kind], "name": tail[0], "metadata": None})
                    if self.command == "POST" and len(tail) == 2:
                        if tail[0] != ID_STR[kind]:
                            return self.out(404, {"detail": "wrong id"})
                        return self.action({"id": ID_SHAPES[kind], "name": "idshape", "docs": []}, tail[1], req_json)
                    return self.out(404, {"detail": "no such route"})
                if self.command == "GET" and len(tail) == 1 and kind not in info_kinds + server_kinds:
                    return self.out(200, {"id": "cid-shape", "name": tail[0], "metadata": None})
                if self.command == "GET" and len(tail) == 1:
                    return self.shape(kind, suffix_raw, req_json)
                if self.command == "POST" and len(tail) == 2:
                    return self.shape(kind, suffix_raw, req_json)
            return self.shape(kind, suffix_raw, req_json)

        segs_raw = suffix_raw.split("/") if suffix_raw else []
        for s in segs_raw:
            if s == "." or s == "..":
                return self.out(404, {"detail": "no such route"})
        segs = [urllib.parse.unquote(s) for s in segs_raw]
        store = STATE["collections"]

        if segs == ["heartbeat"]:
            return self.out(200, {"nanosecond_heartbeat": 1234567890})
        if segs == ["version"]:
            return self.out(200, "1.0.0")
        if segs[:4] == ["tenants", "default_tenant", "databases", "default_database"]:
            rest = segs[4:]
            if rest == ["collections"]:
                if self.command == "GET":
                    return self.out(200, store)
                if self.command == "POST":
                    body = req_json or {}
                    name = body.get("name")
                    if any(c.get("name") == name for c in store):
                        return self.out(409, {"detail": "exists"})
                    cid = f"col-{STATE['next']}"; STATE["next"] += 1
                    if name == "weirdid": cid = "id/with space"
                    entry = {"id": cid, "name": name, "metadata": body.get("metadata")}
                    if isinstance(name, str) and name.startswith("noid"): entry.pop("id")
                    store.append(entry)
                    ans = dict(entry)
                    if isinstance(name, str) and name.startswith("echo"):
                        ans["echo"] = body
                    return self.out(200, ans)
                return self.out(405, {})
            if rest[:1] == ["collections"]:
                tail = rest[1:]
                if len(tail) == 1:
                    key = tail[0]
                    c = find_collection(store, key)
                    if c is None:
                        return self.out(404, {"detail": "Collection not found"})
                    if self.command == "GET":
                        ans = dict(c)
                        if isinstance(c.get("name"), str) and c["name"].startswith("echo"):
                            ans["echo_get"] = key
                        return self.out(200, ans)
                    if self.command == "DELETE":
                        store.remove(c)
                        return self.out(200, {})
                    return self.out(405, {})
                if len(tail) == 2 and self.command == "POST":
                    cid, action = tail
                    c = find_collection(store, cid)
                    if c is None:
                        return self.out(404, {"detail": "Collection not found"})
                    return self.action(c, action, req_json or {})
        return self.out(404, {"detail": "no such route"})

    def action(self, c, action, body):
        docs = c.setdefault("docs", [])
        echo = isinstance(c.get("name"), str) and c["name"].startswith("echo")
        if action == "add":
            ids = body.get("ids") or []
            texts = body.get("documents") or []
            metas = body.get("metadatas")
            for i, doc_id in enumerate(ids):
                docs.append({"id": doc_id, "document": texts[i] if i < len(texts) else None,
                             "metadata": metas[i] if metas is not None and i < len(metas) else None})
            if echo:
                return self.out(200, {"echo": body})
            return self.out(200, b"", "application/json", [("Content-Length", "0")])
        if action == "get":
            chosen = docs
            if body.get("ids"):
                wanted = body["ids"]
                chosen = [d for d in docs if d["id"] in wanted]
            off = body.get("offset", 0)
            lim = body.get("limit")
            if off is not None: chosen = chosen[off:]
            if lim is not None: chosen = chosen[:lim]
            ans = {
                "ids": [d["id"] for d in chosen],
                "documents": [d["document"] for d in chosen],
                "metadatas": [d["metadata"] for d in chosen],
            }
            if echo: ans["echo"] = body
            return self.out(200, ans)
        if action == "delete":
            ids = set(body.get("ids") or [])
            docs[:] = [d for d in docs if d["id"] not in ids]
            if echo:
                return self.out(200, {"echo": body})
            return self.out(200, b"", "application/json", [("Content-Length", "0")])
        if action == "count":
            return self.out(200, len(docs))
        if action == "query":
            n = body.get("n_results", 5)
            if not isinstance(n, int) or isinstance(n, bool):
                return self.out(400, {"detail": "n_results"})
            if n < 0:
                return self.out(400, {"detail": "n_results"})
            chosen = docs[:n] if n >= 0 else []
            ans = {
                "ids": [[d["id"] for d in chosen]],
                "documents": [[d["document"] for d in chosen]],
                "metadatas": [[d["metadata"] for d in chosen]],
                "distances": [[round(0.1 * (i + 1), 3) for i in range(len(chosen))]],
            }
            if echo: ans["echo"] = body
            return self.out(200, ans)
        return self.out(404, {"detail": "no such action"})

    def shape(self, kind, suffix_raw, req_json):
        if kind == "badheartbeat": return self.out(200, [1, 2])
        if kind == "strheartbeat": return self.out(200, "hola")
        if kind == "nullheartbeat": return self.out(200, None)
        if kind == "intheartbeat": return self.out(200, 7)
        if kind == "nullversion": return self.out(200, None)
        if kind == "numversion": return self.out(200, 3.5)
        if kind == "colsdict": return self.out(200, {"a": 1})
        if kind == "colsint": return self.out(200, 5)
        if kind == "colsitems": return self.out(200, ["x", 5, None, [1], {"name": "ok", "id": 7, "metadata": 0}])
        if kind == "infonull": return self.out(200, None)
        if kind == "infolist": return self.out(200, [1, 2])
        if kind == "infomissingid": return self.out(200, {"name": "x"})
        if kind == "infometa": return self.out(200, {"id": "i", "name": "n", "metadata": [1, {"a": None}]})
        if kind == "infometaempty": return self.out(200, {"id": "i"})
        if kind == "getempty": return self.out(200, {})
        if kind == "getnull": return self.out(200, {"ids": None, "documents": None, "metadatas": None})
        if kind == "getnoids": return self.out(200, {"documents": ["x"]})
        if kind == "getshortdocs": return self.out(200, {"ids": ["a", "b"], "documents": ["only"], "metadatas": [{}]})
        if kind == "getshortmeta": return self.out(200, {"ids": ["a", "b"], "documents": ["x", "y"], "metadatas": [{}]})
        if kind == "getnonstr": return self.out(200, {"ids": ["a", 5, None], "documents": [5, ["x"], 0], "metadatas": [None, 3, {"k": 1}]})
        if kind == "getmetanull": return self.out(200, {"ids": ["a"], "documents": ["x"], "metadatas": None})
        if kind == "getlongdocs": return self.out(200, {"ids": ["a", "b"], "documents": ["x" * 100, "ñ" * 85], "metadatas": [{"k": "v"}, {}]})
        if kind == "addobj": return self.out(200, {"anything": [1, 2]})
        if kind == "addnull": return self.out(200, None)
        if kind == "cntstr": return self.out(200, "tres")
        if kind == "cntnull": return self.out(200, None)
        if kind == "qempty": return self.out(200, {})
        if kind == "qids": return self.out(200, {"ids": []})
        if kind == "qemptyout": return self.out(200, {"ids": [[]], "documents": [[]], "distances": [[]], "metadatas": [[]]})
        if kind == "qshort": return self.out(200, {"ids": [["a", "b"]], "documents": [["uno"]], "distances": [[0.5]]})
        if kind == "qnonstr": return self.out(200, {"ids": [["a", 5]], "documents": [[5, None]], "distances": [[0.5, "x"]], "metadatas": [[None, {"k": "v"}]]})
        if kind == "qlongdoc": return self.out(200, {"ids": [["a"]], "documents": [["z" * 200]], "distances": [[0.5]]})
        if kind == "qmetanull": return self.out(200, {"ids": [["a"]], "documents": [["d"]], "distances": [[0.5]], "metadatas": [[None]]})
        if kind == "qbigdict": return self.out(200, {"ids": [["a"]], "documents": [[{f"k{i}": i for i in range(121)}]], "distances": [[0.5]], "metadatas": [[{}]]})
        if kind == "getidsempty": return self.out(200, {"ids": [""], "documents": [""], "metadatas": [None]})
        if kind == "getbigdict": return self.out(200, {"ids": ["a"], "documents": [{f"k{i}": i for i in range(81)}], "metadatas": [{}]})
        return self.out(404, {"detail": "no such shape"})

if __name__ == "__main__":
    http.server.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
