"""A deterministic stand-in for ComfyUI's REST API (the real server is never reached).

The first path segment can name a scenario (e500, badjson, empty, n204, ...) that changes the answer.
Special values triggered by the request (client_id, filename, prompt_id, node_class) make the stand-in echo
what it received, sleep until a signal, touch a marker file, or answer with a damaged shape.
"""
import gzip, hashlib, http.server, json, os, sys, time, urllib.parse

PORT = 0

OBJECTS = {
    "Zeta": {"input": {"required": {"z": ["INT"]}}, "output": ["ZETA"], "output_name": ["z"], "display_name": "Zeta", "category": "test", "description": "last"},
    "CheckpointLoaderSimple": {"input": {"required": {"ckpt_name": [["z.safetensors", "a.ckpt", "ñandú.pt"], "options"]}}, "output": ["MODEL"], "output_name": ["MODEL"], "display_name": "Load Checkpoint", "description": "Loads a model", "category": "loaders"},
    "KSampler": {"input": {"required": {"seed": ["INT", {"default": 0}], "model": ["MODEL"]}, "optional": {"denoise": ["FLOAT", {"default": 1.0}]}}, "output": ["LATENT"], "output_name": ["LATENT"], "display_name": "KSampler", "category": "sampling", "description": "Samples a latent"},
    "LoraLoader": {"input": {"required": {"lora_name": [["b.safetensors", "a.safetensors"], "options"]}}, "output": ["MODEL", "CLIP"], "output_name": ["MODEL", "CLIP"]},
    "VAELoader": {"input": {"required": {"vae_name": [["v2.vae.pt", "v1.vae.pt"], "options"]}}, "output": ["VAE"], "output_name": ["VAE"]},
    "ControlNetLoader": {"input": {"required": {"control_net_name": [["cn2.pth", "cn1.pth"], "options"]}}, "output": ["CONTROL_NET"], "output_name": ["CONTROL_NET"]},
    "NoFields": {"input": {}},
    "Odd": {"display_name": 5, "description": None, "category": ["x"], "input": "str", "output": {"a": 1}, "output_name": None},
    "ñandu": {"input": {}, "output": []},
    "Alpha": {"input": {}, "output": []},
}

HISTORY = {
    "done": {"outputs": {"9": {"images": [{"filename": "ok.png", "subfolder": "", "type": "output"}]},
                          "10": {"images": [{"filename": "echo.png", "subfolder": "sub dir/ñ", "type": "temp"}]}},
             "status": {"status_str": "success", "completed": True, "messages": []}},
    "empty": {"outputs": {}, "status": {"status_str": "success", "completed": True}},
    "running": {"outputs": {}, "status": {"status_str": "running", "completed": False}},
    "nostatus": {"outputs": {}},
    "badentry": "notadict",
    "badoutputs": {"outputs": 5, "status": {"status_str": "success", "completed": True}},
    "badimages": {"outputs": {"1": {"images": 5}}, "status": {}},
    "badimg": {"outputs": {"1": {"images": ["x"]}}, "status": {}},
    "oddvalues": {"outputs": {"1": {"images": [{"filename": 5, "subfolder": None, "type": ["a"]}]}}, "status": {"status_str": 7, "completed": "yes"}},
    "unknownshape": {"outputs": {"1": {"images": [{}]}}, "status": {"status_str": None, "completed": 0}},
    "noimages": {"outputs": {"1": {"other": [1]}}, "status": {"status_str": "success", "completed": True}},
    "nulllist": {"outputs": {"1": {"images": None}}, "status": {}},
    "nested": {"outputs": {"1": {"images": [{"filename": "sub/inner.png", "subfolder": "", "type": "output"}]}}, "status": {"status_str": "success", "completed": True}},
    "escape": {"outputs": {"1": {"images": [{"filename": "../escape.png", "subfolder": "", "type": "output"}]}}, "status": {"status_str": "success", "completed": True}},
    "escape2": {"outputs": {"1": {"images": [{"filename": "a/../../escape2.png", "subfolder": "", "type": "output"}]}}, "status": {"status_str": "success", "completed": True}},
    "mixed": {"outputs": {"1": {"images": [{"filename": "ok.png", "subfolder": "", "type": "output"}, {"filename": "sub/inner.png", "subfolder": "", "type": "output"}]}}, "status": {"status_str": "success", "completed": True}},
    "oddsub": {"outputs": {"1": {"images": [{"filename": "echo.png", "subfolder": 5, "type": ["a"]}]}}, "status": {"status_str": "success", "completed": True}},
    "oddnulls": {"outputs": {"1": {"images": [{"filename": "echo.png", "subfolder": None, "type": None}]}}, "status": {"status_str": "success", "completed": True}},
    "oddlist": {"outputs": {"1": {"images": [{"filename": "echo.png", "subfolder": ["s", None, "t"], "type": {"k": 1}}]}}, "status": {"status_str": "success", "completed": True}},
    "oddname": {"outputs": {"1": {"images": [{"filename": None, "subfolder": "", "type": "output"}]}}, "status": {"status_str": "success", "completed": True}},
    "nultext": {"outputs": {"1": {"images": [{"filename": "a\u00002eb.png", "subfolder": "s\u00002f", "type": "output"}]}}, "status": {"status_str": "ok\u00002e", "completed": True}},
    "nulpath": {"outputs": {"1": {"images": [{"filename": "\u00002e\u00002e\u00002fESCAPED.png", "subfolder": "", "type": "output"}]}}, "status": {"status_str": "success", "completed": True}},
}

IMG = b"\x89PNG\r\n\x1a\n" + bytes(range(256)) + " ñandú 🗺️ ".encode("utf-8")

SCENARIOS = {"e500", "e404", "e401", "badjson", "empty", "n204", "text", "latin1", "bom", "html",
             "drop", "truncated", "slow", "slowbody", "s302", "s302n", "gzip", "cutchar", "badutf8body", "big"}
SHAPES = {
    "shape_missing_node": {},
    "shape_result_list": [],
    "shape_no_input": {"CheckpointLoaderSimple": {}},
    "shape_no_required": {"CheckpointLoaderSimple": {"input": {}}},
    "shape_no_field": {"CheckpointLoaderSimple": {"input": {"required": {}}}},
    "shape_field_empty": {"CheckpointLoaderSimple": {"input": {"required": {"ckpt_name": []}}}},
    "shape_field_int": {"CheckpointLoaderSimple": {"input": {"required": {"ckpt_name": 5}}}},
    "shape_field_dict": {"CheckpointLoaderSimple": {"input": {"required": {"ckpt_name": {"a": 1}}}}},
    "shape_not_list": {"CheckpointLoaderSimple": {"input": {"required": {"ckpt_name": ["a", "b"]}}}},
    "shape_str_field": {"CheckpointLoaderSimple": {"input": {"required": {"ckpt_name": "ab"}}}},
    "shape_empty_str": {"CheckpointLoaderSimple": {"input": {"required": {"ckpt_name": ""}}}},
    "shape_nested_null": {"CheckpointLoaderSimple": None},
    "shape_mixed_list": {"CheckpointLoaderSimple": {"input": {"required": {"ckpt_name": [[3, 1, 2]]}}}},
    "shape_mixed_types": {"CheckpointLoaderSimple": {"input": {"required": {"ckpt_name": [[3, "a", None]]}}}},
    "shape_empty_list": {"CheckpointLoaderSimple": {"input": {"required": {"ckpt_name": [[]]}}}},
    "shape_unicode": {"CheckpointLoaderSimple": {"input": {"required": {"ckpt_name": [["ñ", "Z", "a", "Á"]]}}}},
    "shape_nested_lists": {"CheckpointLoaderSimple": {"input": {"required": {"ckpt_name": [[["b"], ["a"]]]}}}},
    "q_notdict": [],
    "q_missing": {},
    "q_null": {"queue_running": None},
    "q_int": {"queue_running": 5},
    "q_pending_null": {"queue_pending": "ab"},
    "q_weird": {"queue_running": [[7, "p", {"1": {"a": [1, 2]}}]], "queue_pending": [{"x": None}]},
    "h_notdict": [],
    "h_entry_notdict": {"done": "x"},
    "h_status_notdict": {"done": {"outputs": {}, "status": 5}},
    "h_outputs_notdict": {"done": {"outputs": 5, "status": {}}},
    "h_images_notlist": {"done": {"outputs": {"1": {"images": 5}}, "status": {}}},
    "h_img_notdict": {"done": {"outputs": {"1": {"images": [1]}}, "status": {}}},
    "h_odd": {"done": {"outputs": {"1": {"images": [{"filename": 5, "subfolder": None, "type": ["a"]}]}}, "status": {"status_str": 7, "completed": "yes"}}},
    "o_notdict": [],
    "o_list": [1, 2, 3],
}

def touch(marker):
    try:
        open(marker, "a").close()
    except OSError:
        pass

class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def body_bytes(self):
        n = int(self.headers.get("Content-Length", "0") or "0")
        return self.rfile.read(n) if n else b""
    def reply(self, code, body, kind="application/json"):
        b = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        try:
            self.wfile.write(b)
        except OSError:
            pass
    def drop_now(self):
        self.close_connection = True
        try:
            self.connection.close()
        except OSError:
            pass
    def split(self):
        raw = self.path
        path, _, query = raw.partition("?")
        segs = path.split("/")
        scenario = None
        if len(segs) > 1 and (segs[1] in SCENARIOS or segs[1] in SHAPES):
            scenario = segs[1]
            path = "/" + "/".join(segs[2:])
        return scenario, path, raw, query
    def special(self, scenario, path, query):
        """Handles scenarios and returns True when it sent the answer itself."""
        if scenario in SHAPES:
            self.reply(200, SHAPES[scenario])
            return True
        if scenario == "qecho" and path == "/history":
            self.reply(200, {"done": {"outputs": {}, "status": {"status_str": query, "completed": True}}})
            return True
        if scenario == "e500": self.reply(500, b"server exploded", "text/plain"); return True
        if scenario == "e404": self.reply(404, b"missing thing", "text/plain"); return True
        if scenario == "e401": self.reply(401, b'{"error":"unauthorized"}'); return True
        if scenario == "badjson": self.reply(200, b'{"broken": ', "application/json"); return True
        if scenario == "empty": self.reply(200, b"", "application/json"); return True
        if scenario == "n204":
            self.send_response(204); self.end_headers(); return True
        if scenario == "text": self.reply(200, b"hello", "text/plain"); return True
        if scenario == "html": self.reply(200, b"<html>hi</html>", "text/html"); return True
        if scenario == "latin1":
            self.reply(200, json.dumps({"name": "ñandú", "emoji": "x"}, ensure_ascii=False).encode("iso-8859-1"), "application/json; charset=iso-8859-1")
            return True
        if scenario == "bom": self.reply(200, b"\xef\xbb\xbf" + b'{"a": 1}', "application/json"); return True
        if scenario == "drop": self.drop_now(); return True
        if scenario == "slow":
            time.sleep(3); self.reply(200, {"status": "late"}); return True
        if scenario == "slowbody":
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", "1000"); self.end_headers()
            try: self.wfile.write(b'{"a":'); self.wfile.flush()
            except OSError: pass
            time.sleep(3)
            try: self.wfile.write(b"1}"); self.wfile.flush()
            except OSError: pass
            return True
        if scenario == "truncated":
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", "1000"); self.end_headers()
            try: self.wfile.write(b'{"a": 1}'); self.wfile.flush()
            except OSError: pass
            self.close_connection = True
            return True
        if scenario == "s302":
            self.send_response(302); self.send_header("Location", "/system_stats"); self.send_header("Content-Length", "0"); self.end_headers()
            return True
        if scenario == "s302n":
            self.reply(302, {"stopped": True})
            return True
        if scenario == "gzip":
            raw = json.dumps({"name": "ñandú", "gzipped": True}, ensure_ascii=False).encode("utf-8")
            b = gzip.compress(raw)
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Encoding", "gzip"); self.send_header("Content-Length", str(len(b))); self.end_headers()
            try: self.wfile.write(b)
            except OSError: pass
            return True
        if scenario == "cutchar": self.reply(500, b"bad \xc3", "text/plain"); return True
        if scenario == "badutf8body": self.reply(200, b'{"s": "a\xc3"}', "application/json"); return True
        if scenario == "big":
            self.reply(200, {"items": [{"i": i, "text": "x" * 100} for i in range(3000)]})
            return True
        return False
    def do_GET(self):
        scenario, path, raw, query = self.split()
        if self.special(scenario, path, query): return
        q = urllib.parse.parse_qs(query, keep_blank_values=True)
        if path == "/":
            return self.reply(200, {"ui": {"theme": "dark"}, "version": "0.3.99", "unicode": "ñ 🗺️", "numbers": [1, 2.5, -3]})
        if path == "/system_stats":
            return self.reply(200, {"system": {"os": "linux", "ram_total": 16, "comfyui_version": "0.3.99"}, "devices": [{"name": "cuda:0", "vram_total": 12, "temp": 41.5}]})
        if path == "/queue":
            return self.reply(200, {"queue_running": [[7, "pid-running", {"1": {"class_type": "KSampler", "inputs": {"seed": 1}}}, {}, ["9"]], [8, "p2", {}, {}, []]],
                                    "queue_pending": [[9, "pid-pending", {"1": {}}, {}, []]]})
        if path == "/history":
            items = list(HISTORY.items())[:4]
            if "max_items" in q:
                try: n = int(q["max_items"][0])
                except ValueError: n = 0
                if n < 0: items = []
                else: items = items[:n]
            return self.reply(200, dict(items))
        if path.startswith("/history/"):
            pid = urllib.parse.unquote(path[len("/history/"):])
            if pid.startswith("echo"):
                return self.reply(200, {pid: {"outputs": {raw.split("?")[0]: {"images": [{"filename": raw, "subfolder": "", "type": "output"}]}}, "status": {"status_str": "echo", "completed": True}}})
            if pid.startswith("slow:"):
                touch(pid[len("slow:"):]); time.sleep(3)
                return self.reply(200, {pid: {"outputs": {"9": {"images": [{"filename": "ok.png", "subfolder": "", "type": "output"}]}}, "status": {"status_str": "success", "completed": True}}})
            if pid.startswith("slowbody:"):
                self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", "1000"); self.end_headers()
                try: self.wfile.write(b'{"a":'); self.wfile.flush()
                except OSError: pass
                touch(pid[len("slowbody:"):]); time.sleep(3); return
            if pid == "flat": return self.reply(200, HISTORY["done"])
            if pid.startswith("ok"): return self.reply(200, {pid: HISTORY["done"]})
            if pid.startswith("swap|") or pid.startswith("touch|"):
                parts = pid.split("|", 3)
                filename = parts[1]
                sub = parts[0] + "|" + "|".join(parts[2:])
                return self.reply(200, {pid: {"outputs": {"1": {"images": [{"filename": filename, "subfolder": sub, "type": "output"}]}}, "status": {"status_str": "success", "completed": True}}})
            if pid in HISTORY: return self.reply(200, {pid: HISTORY[pid]})
            return self.reply(200, {})
        if path == "/object_info":
            return self.reply(200, OBJECTS)
        if path.startswith("/object_info/"):
            cls = urllib.parse.unquote(path[len("/object_info/"):])
            if cls.startswith("echo"):
                return self.reply(200, {cls: {"display_name": self.path, "description": "", "category": "", "input": {}, "output": [], "output_name": []}})
            if cls.startswith("slow:"):
                touch(cls[len("slow:"):]); time.sleep(3)
                return self.reply(200, {cls: {"display_name": cls, "input": {}, "output": []}})
            if cls in OBJECTS: return self.reply(200, {cls: OBJECTS[cls]})
            return self.reply(200, {})
        if path == "/view":
            filename = q.get("filename", [""])[0]
            sub = q.get("subfolder", [""])[0]
            if sub.startswith("swap|"):
                parts = sub.split("|", 2)
                if len(parts) == 3:
                    link, target = parts[1], parts[2]
                    try: os.unlink(link)
                    except OSError: pass
                    try: os.symlink(target, link)
                    except OSError: pass
            elif sub.startswith("touch|"):
                dest = sub[len("touch|"):]
                try:
                    with open(dest, "wb") as f: f.write(b"appeared")
                except OSError: pass
            if filename.startswith("slow:"):
                touch(filename[len("slow:"):]); time.sleep(3); return self.reply(200, IMG, "application/octet-stream")
            if filename.startswith("slowbody:"):
                self.send_response(200); self.send_header("Content-Type", "application/octet-stream"); self.send_header("Content-Length", "1000"); self.end_headers()
                try: self.wfile.write(b"partial"); self.wfile.flush()
                except OSError: pass
                touch(filename[len("slowbody:"):]); time.sleep(3); return
            if filename == "empty.png": return self.reply(200, b"", "application/octet-stream")
            if filename == "missing.png": return self.reply(404, b"no such image", "text/plain")
            if filename == "big.bin": return self.reply(200, bytes((i * 37 + 11) % 256 for i in range(300000)), "application/octet-stream")
            if filename.startswith("echo") or filename == "echo.png":
                return self.reply(200, ("Q:" + query).encode("utf-8"), "application/octet-stream")
            return self.reply(200, IMG, "application/octet-stream")
        self.reply(404, b"unknown path " + path.encode("utf-8"), "text/plain")
    def do_DELETE(self):
        scenario, path, raw, query = self.split()
        if self.special(scenario, path, query): return
        body = self.body_bytes()
        if path == "/queue":
            try: parsed = json.loads(body)
            except ValueError: parsed = None
            if parsed != {"clear": True} or body != b'{"clear": true}':
                return self.reply(400, b"bad clear body: " + body, "text/plain")
            return self.reply(200, {"ok": True})
        self.reply(404, b"unknown path", "text/plain")
    def do_POST(self):
        scenario, path, raw, query = self.split()
        body = self.body_bytes()
        if self.special(scenario, path, query): return
        if path == "/interrupt":
            if body != b"" or self.headers.get("Content-Length", "0") != "0":
                return self.reply(400, b"interrupt expected no body", "text/plain")
            return self.reply(200, {"ok": True})
        if path == "/prompt":
            raw_text = body.decode("utf-8", "replace")
            try:
                parsed = json.loads(raw_text)
            except ValueError:
                return self.reply(400, b"bad prompt body", "text/plain")
            cid = parsed.get("client_id") if isinstance(parsed, dict) else None
            if isinstance(cid, str) and cid.startswith("slow:"):
                touch(cid[len("slow:"):]); time.sleep(3)
                return self.reply(200, {"prompt_id": "pid-slow", "number": 1, "node_errors": {}})
            if cid == "reject": return self.reply(200, {"error": {"message": "Prompt outputs failed validation", "type": "prompt_outputs_failed_validation", "details": "Node 1"}})
            if cid == "rejectstr": return self.reply(200, {"error": "bad thing"})
            if cid == "rejectnum": return self.reply(200, {"error": 42})
            if cid == "rejectempty": return self.reply(200, {"error": {}})
            if cid == "rejectnull": return self.reply(200, {"error": None})
            if cid == "rejectlist": return self.reply(200, {"error": ["a", 1]})
            if cid == "nofields": return self.reply(200, {})
            if cid == "odd": return self.reply(200, {"prompt_id": 7, "number": "two", "node_errors": [1, {"a": [True, None, 1.5]}]})
            if cid == "errorlist": return self.reply(200, ["error"])
            literal = json.dumps(cid, ensure_ascii=True)
            head, sep, tail = raw_text.rpartition(literal)
            normalized = head + '"<cid>"' + tail if sep else raw_text
            digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]
            return self.reply(200, {"prompt_id": "pid-" + digest, "number": 1, "node_errors": {}, "extra": "ignored"})
        self.reply(404, b"unknown path", "text/plain")

if __name__ == "__main__":
    PORT = int(sys.argv[1])
    http.server.ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
