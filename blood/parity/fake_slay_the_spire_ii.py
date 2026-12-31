"""A stand-in for the STS2 local bridge API over plain HTTP, enough for both adapters.

Every request path ends with /api/v1/singleplayer; the prefix before it picks the answer:
  "" or "/echo"   normal: GET returns a sample state, POST echoes what it received
  /state/<name>   GET returns the named raw state
  /bytes/<name>   200 with odd bodies (non-JSON, non-object, invalid UTF-8, numbers...)
  /http/<code>    that HTTP status with a sample body (3xx redirect to the sample state)
  /delay<ms>[/<marker path>]  touches the marker path (if given) when the request arrives, then waits
  /cut/<kind>     reads the request, then answers badly: eof (closes), reset (RST), nonhttp, trunc, info (101)
The /__reset and /__hits control endpoints are never counted as hits.
"""
import http.server, json, os, socket, struct, sys, threading, time, urllib.parse

STATES = {
    "combat": {"state_type": "monster", "message": "Tu turno \u00f1", "run": {"act": 1, "floor": 3, "ascension": 7, "character": "IRONCLAD"},
               "battle": {"round": 2, "turn": 1, "is_play_phase": True,
                          "player": {"energy": 3, "max_energy": 4, "hp": 55,
                                     "hand": [{"id": "c1", "name": "Golpe", "cost": 1}, {"id": "c2", "name": "Defensa", "cost": 1}],
                                     "draw_pile_count": 10, "discard_pile_count": 2, "exhaust_pile_count": 0},
                          "enemies": [{"id": "slime_0", "name": "Limo", "hp": 12}, {"id": "nibbit_0", "name": "Nibbit", "hp": 30}]}},
    "elite": {"state_type": "elite", "run": {"act": 2}, "battle": {"round": 1}},
    "boss": {"state_type": "boss", "run": [1, 2], "battle": {"player": {"energy": None, "hand": "nope", "draw_pile_count": 3},
                                                              "enemies": [{"id": "corazon", "name": "Coraz\u00f3n"}]}},
    "hand_select": {"state_type": "hand_select", "run": {"floor": 9},
                    "hand_select": {"mode": "discard", "prompt": "Elige una carta", "cards": [{"id": "a"}], "selected_cards": [], "can_confirm": True},
                    "battle": {"player": {"energy": 1}}},
    "card_reward": {"state_type": "card_reward", "run": {"act": 1}, "card_reward": {"cards": [{"id": "x", "name": "Fuego"}], "can_skip": True, "player": {"gold": 12}}},
    "combat_rewards": {"state_type": "combat_rewards", "run": {}, "rewards": {"items": [{"kind": "gold", "amount": 10}], "can_proceed": False, "player": {"hp": 20}}},
    "map": {"state_type": "map", "run": {"floor": 4},
            "map": {"next_options": [{"index": 0, "kind": "monster"}, {"index": 1, "kind": "shop"}],
                    "player": {"gold": 50}, "current_position": {"x": 1, "y": 2}, "visited": [{"x": 0, "y": 0}], "nodes": [{"x": 1, "y": 2}], "boss": {"name": "Hexaghost"}}},
    "event": {"state_type": "event", "run": {"act": 1},
              "event": {"event_name": "Big Fish", "event_id": "big_fish", "body": "Una historia", "options": [{"index": 0, "text": "Comer"}],
                        "player": {"hp": 40}, "in_dialogue": True, "is_ancient": False}},
    "rest_site": {"state_type": "rest_site", "run": {"floor": 6}, "rest_site": {"options": [{"index": 0, "name": "Descansar"}], "player": {"hp": 30}, "can_proceed": True}},
    "shop": {"state_type": "shop", "run": {"gold": 99},
             "shop": {"items": [{"name": "Bash", "category": "card", "price": 50}, {"name": "Ancla", "category": "relic", "price": 99},
                                {"name": "Poci\u00f3n", "category": "potion", "price": 20}, {"name": "Quitar", "category": "card_removal", "price": 75},
                                {"name": "Otra", "category": "card_removal", "price": 76}, {"name": "Raro", "category": "other"}, {"name": "Sin categoria"}],
                       "player": {"gold": 99}, "can_proceed": False}},
    "card_select": {"state_type": "card_select", "run": {"act": 1},
                    "card_select": {"screen_type": "upgrade", "prompt": "Sube una carta", "cards": [{"id": "c", "name": "Golpe"}], "player": {"gold": 0},
                                    "preview_showing": False, "can_skip": False, "can_confirm": True, "can_cancel": True}},
    "relic_select": {"state_type": "relic_select", "run": {"floor": 10}, "relic_select": {"prompt": "Elige reliquia", "relics": [{"id": "r", "name": "Ancla"}], "player": {}, "can_skip": True}},
    "treasure": {"state_type": "treasure", "run": {"floor": 11}, "treasure": {"relics": [{"id": "r2", "name": "Corona"}], "player": {"hp": 60}, "can_proceed": True, "message": "Un cofre"}},
    "game_over": {"state_type": "game_over", "run": {"floor": 15}, "game_over": {"player": {"hp": 0}, "screen_type": "death", "can_return_to_main_menu": True,
                                                                               "can_continue": False, "can_view_run": True, "options": [{"index": 0, "text": "Menu"}]}},
    "menu": {"state_type": "menu", "message": "Bienvenido", "run": {"act": 1, "floor": 0},
             "menu": {"screen": "main", "can_continue_game": True, "can_start_new_game": True, "can_abandon_game": False,
                      "characters": ["IRONCLAD", "SILENT", {"id": "x"}], "ascension": 3}},
    "menu_missing": {"state_type": "menu", "menu": None},
    "overlay": {"state_type": "overlay", "run": {"act": 1}, "overlay": {"title": "Carta", "cards": [{"id": "a"}]}},
    "overlay_missing": {"state_type": "overlay"},
    "unknown": {"state_type": "weird", "message": "raro", "run": {"act": 4}, "extra": [1, 2]},
    "empty_type": {"state_type": "", "run": None},
    "null_type": {"state_type": None, "message": "sin tipo"},
    "zero_type": {"state_type": 0},
    "int_type": {"state_type": 5, "run": {"act": 1}},
    "float_type": {"state_type": 2.5},
    "bool_type": {"state_type": False},
    "list_type": {"state_type": [1, "a", None, True]},
    "dict_type": {"state_type": {"a": 1, "b": "x"}},
    "no_type": {"message": "nada", "run": {"act": 0}},
    "raw_non_dict": {"state_type": "monster", "run": "texto", "battle": "no"},
    "combat_defaults": {"state_type": "monster", "battle": {"player": {}}},
    "shop_bad_item": {"state_type": "shop", "shop": {"items": [{"category": "card"}, "oops"]}},
}

def state_bytes(name):
    st = STATES.get(name)
    if st is None:
        st = {"state_type": "unknown", "message": "no such state " + str(name)}
    return json.dumps(st, ensure_ascii=False).encode("utf-8")

BODIES = {
    "invalidutf8": b"\xff\xfe",
    "partial": b'{"a":"\xed\xa0\x80"}',
    "trunc": b"\xe2\x82",
    "overlong": b"\xc0\xaf",
    "mixed": b"ok \xe2\x82\x41 \xf0\x9f\x98 \xed\xa0\x80 \xf4\x90\x80\x80",
    "list": b"[1,2]",
    "string": b'"hola \xc3\xb1"',
    "int": b"42",
    "float": b"1.5",
    "big": b"123456789012345678901234567890",
    "bool": b"true",
    "null": b"null",
    "numbers": b'{"x":123456789012345678901234567890,"y":-0.0,"z":1e20,"w":0.0001,"v":0.00001,"n":1.0}',
    "nan": b'{"x": NaN, "y": Infinity, "z": -Infinity}',
    "badjson": b"not json",
    "badjsonlong": "no es json ".encode() + ("\u00f1\u00e9\U0001f600" * 100).encode(),
    "empty": b"",
    "whitespace": b"   \n",
    "bom": b'\xef\xbb\xbf{"a":1}',
    "dup": b'{"a":1,"b":2,"a":3}',
    "unicode": json.dumps({"saludo": "\u00f1\u00e9\U0001f600", "control": "a\nb\tc\r\u0000\u001b[31m", "quote": 'x"y\\z'}, ensure_ascii=False).encode("utf-8"),
    "escapes": b'{"s":"\\ud83d\\ude00 \\u00f1 \\n\\t\\" \\\\ \\u001b[31mred"}',
    "nested": b'{"a":[{"b":{"c":[1,2,{"d":true}]}}],"empty":{},"arr":[]}',
    "json_extra": b'{"a":1} trailing',
    "json_nan_msg": b'{"a": [1, 2,]}',
}
HTTP_BODIES = {
    400: b"bad request \xff\xfe end",
    401: b'{"error":"unauthorized","code":401}',
    404: "no encontrado \u00f1\n".encode("utf-8"),
    422: b'{"errors": ["a", "b"]}',
    500: b"boom\nline2",
    503: b"",
    204: b"",
    201: b'{"created": true}',
    300: b'{"choices": []}',
    304: b"",
    307: b"moved\n",
    308: b"perm\n",
    418: b"ok \xe2\x82\x41 \xf0\x9f\x98 \xed\xa0\x80 \xf4\x90\x80\x80",
}

class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    hits = 0
    lock = threading.Lock()
    def log_message(self, *a): pass
    def out(self, code, body=b"", ctype="application/json", headers=()):
        self.send_response(code)
        if body or code not in (204, 304):
            self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in headers: self.send_header(k, v)
        self.end_headers()
        if body and self.command != "HEAD":
            try: self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError): pass
    def go(self):
        u = urllib.parse.urlsplit(self.path)
        path = self.path.split("?", 1)[0]
        query = u.query
        if path == "/__reset":
            with H.lock: H.hits = 0
            return self.out(200, b"{}")
        if path == "/__hits":
            with H.lock: n = H.hits
            return self.out(200, json.dumps({"count": n}).encode())
        suffix = "/api/v1/singleplayer"
        if not path.endswith(suffix):
            return self.out(404, b"wrong path")
        prefix = path[:-len(suffix)]
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""
        if not prefix.startswith("/__"):
            with H.lock: H.hits += 1
        # delay prefix
        if prefix.startswith("/delay") or prefix.startswith("/hang"):
            rest = prefix[len("/delay"):] if prefix.startswith("/delay") else prefix[len("/hang"):]
            i = 0
            while i < len(rest) and rest[i].isdigit(): i += 1
            ms = int(rest[:i] or "0")
            marker = rest[i:]
            if marker and marker.startswith("/"):
                marker = marker[1:]
            if marker:
                try:
                    with open(marker, "w") as f: f.write("x")
                except OSError: pass
            time.sleep(ms / 1000.0)
            try:
                if self.command == "GET": return self.out(200, state_bytes("combat"))
                return self.echo(raw, path, query)
            except (BrokenPipeError, ConnectionResetError): return
        if prefix.startswith("/cut/"):
            kind = prefix[len("/cut/"):]
            self.close_connection = True
            try:
                if kind == "eof":
                    self.connection.shutdown(socket.SHUT_RDWR)
                    self.connection.close()
                elif kind == "reset":
                    self.connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
                    self.connection.close()
                elif kind == "nonhttp":
                    self.connection.sendall(b"not http at all\r\n\r\n")
                    self.connection.close()
                elif kind == "trunc":
                    self.connection.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 50\r\n\r\n{\"a\":")
                    self.connection.close()
                elif kind == "info":
                    self.connection.sendall(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: h2c\r\nConnection: Upgrade\r\n\r\n")
                    self.connection.close()
            except OSError:
                pass
            return
        if prefix == "/big":
            return self.out(200, json.dumps({"state_type": "unknown", "message": "x" * 200000}).encode("utf-8"))
        if prefix.startswith("/big/"):
            try: total = int(prefix[len("/big/"):])
            except ValueError: total = 0
            return self.many(total)
        if prefix.startswith("/bytes/"):
            name = prefix[len("/bytes/"):]
            body = BODIES.get(name, b"{}")
            return self.out(200, body, "application/json; charset=utf-8")
        if prefix == "/redir-uri":
            return self.out(302, b"", headers=[("URI", "/echo/redir" + suffix)])
        if prefix == "/redir-badscheme":
            return self.out(302, b"mal", headers=[("Location", "file:///etc/passwd")])
        if prefix == "/redir-rel":
            return self.out(302, b"", headers=[("Location", "../echo/redir" + suffix)])
        if prefix == "/loop":
            return self.out(302, b"", headers=[("Location", "/loop" + suffix)])
        if prefix == "/noloc":
            return self.out(302, b"sin destino")
        if prefix.startswith("/http/"):
            code = int(prefix[len("/http/"):].split("/")[0])
            if code in (301, 302, 303, 307, 308):
                target = "/echo/redir" + suffix
                return self.out(code, b"", headers=[("Location", target)])
            return self.out(code, HTTP_BODIES.get(code, b""))
        if prefix.startswith("/echo"):
            return self.echo(raw, path, query)
        if prefix.startswith("/state/"):
            return self.out(200, state_bytes(prefix[len("/state/"):]))
        if self.command == "GET":
            return self.out(200, state_bytes("combat"))
        return self.echo(raw, path, query)
    def many(self, total):
        prefix = b'{"state_type":"unknown","message":"'
        suffix = b'"}'
        n = max(0, total - len(prefix) - len(suffix))
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(prefix) + n + len(suffix)))
        self.end_headers()
        try:
            self.wfile.write(prefix)
            chunk = b"x" * 65536
            left = n
            while left > 0:
                k = min(left, len(chunk))
                self.wfile.write(chunk[:k])
                left -= k
            self.wfile.write(suffix)
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
    def echo(self, raw, path, query):
        text = raw.decode("utf-8", "replace")
        parsed = None
        try: parsed = json.loads(text)
        except Exception: parsed = None
        val = {"method": self.command, "path": path, "query": query,
               "content_type": self.headers.get("Content-Type"), "raw_body": text, "json": parsed}
        return self.out(200, json.dumps(val, ensure_ascii=False).encode("utf-8"))
    do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = go

class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True

if __name__ == "__main__":
    Server(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
