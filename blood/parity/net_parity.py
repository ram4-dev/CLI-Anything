#!/usr/bin/env python3
"""Compares net with requests, request by request, against parity/fake_net.py.
  uv run --no-project --python 3.12 --with-requirements tools/requirements.txt python parity/net_parity.py [dist/netcheck]
The system's dist-packages are left off sys.path so Debian's chardet cannot change requests' guesses.
Every scenario runs through requests and through dist/netcheck with the same JSON steps."""
import atexit, base64, json, os, pathlib, random, re, shutil, socket, ssl, subprocess, sys, tempfile, time, traceback, urllib.request
# Debian's system Python brings its own chardet, which changes requests' apparent_encoding and so
# makes this comparison depend on the machine. Keep system dist-packages off this process's path
# before requests is imported, so it resolves chardet the same way everywhere (charset_normalizer
# from tools/requirements.txt, as with uv's managed Python).
sys.path[:] = [p for p in sys.path if "/dist-packages" not in p]
import requests, urllib3
urllib3.disable_warnings()

ROOT = pathlib.Path(__file__).resolve().parent.parent
NETCHECK = (pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist/netcheck").resolve()
FAKE = ROOT / "parity" / "fake_net.py"
requests.packages.urllib3.disable_warnings()

procs = []
def free_port():
    with socket.socket() as s: s.bind(("127.0.0.1", 0)); return s.getsockname()[1]
def stop_all():
    for p in procs:
        try: p.kill()
        except OSError: pass
atexit.register(stop_all)
def wait_port(port, tls=False):
    for _ in range(150):
        try:
            with socket.create_connection(("127.0.0.1", port), 0.2): pass
            return
        except OSError: time.sleep(0.03)
    raise RuntimeError(f"server on {port} did not start")
def start(mode, port, cert=None, key=None):
    cmd = [sys.executable, str(FAKE), mode, str(port)] + ([str(cert), str(key)] if cert else [])
    p = subprocess.Popen(cmd); procs.append(p); wait_port(port); return p

def spec_summary(status, headers, url, text, body, show, omit_body):
    out = {"status": status, "content_type": headers.get("Content-Type", ""), "url": url, "text": text,
           "headers": [[n, headers.get(n, "") or ""] for n in show]}
    if not omit_body: out["body_b64"] = base64.b64encode(body).decode()
    return out

def apply_auth_headers(headers, auth, session):
    if not auth: return None
    k = auth.get("kind", "")
    if k == "basic": return (auth.get("username", ""), auth.get("password", ""))
    if k == "bearer": headers["Authorization"] = "Bearer " + auth.get("token", "")
    if k == "token": headers["Authorization"] = "Token " + auth.get("token", "")
    return None

MASKS = []
def run_python(spec, workdir):
    base = spec.get("base", "")
    sess = requests.Session()
    if spec.get("session"):
        ss = spec.get("session_spec") or {}
        for k, v in ss.get("headers", []): sess.headers[k] = v
        auth = ss.get("auth")
        if auth:
            k = auth.get("kind", "")
            if k == "basic": sess.auth = (auth.get("username", ""), auth.get("password", ""))
            elif k == "bearer": sess.headers["Authorization"] = "Bearer " + auth.get("token", "")
            elif k == "token": sess.headers["Authorization"] = "Token " + auth.get("token", "")
    out = []
    for step in spec["steps"]:
        url = step["url"]
        if not url.startswith(("http://", "https://")): url = base + url
        headers = {k: v for k, v in step.get("headers", [])}
        kw = {"headers": headers, "allow_redirects": step.get("allow_redirects", True),
              "timeout": None if step.get("timeout_ms") is None else step["timeout_ms"] / 1000.0}
        auth = step.get("auth")
        if auth:
            tup = apply_auth_headers(headers, auth, sess)
            if tup is not None: kw["auth"] = tup
        if step.get("params") is not None: kw["params"] = step["params"]
        if step.get("json") is not None: kw["json"] = step["json"]
        if step.get("data") is not None: kw["data"] = step["data"]
        if step.get("body") is not None: kw["data"] = step["body"]
        if step.get("files") is not None:
            fl = []
            for f in step["files"]:
                data = base64.b64decode(f["data_b64"])
                ct = f.get("content_type", "")
                tup = (f["filename"], data, ct) if ct else (f["filename"], data)
                fl.append((f["field"], tup))
            kw["files"] = fl
        stream = bool(step.get("stream"))
        download = step.get("download")
        if stream or download: kw["stream"] = True
        if step.get("omit_body"): pass
        show = step.get("show_headers", [])
        omit = bool(step.get("omit_body"))
        try:
            method = step["method"]
            if spec.get("session"): resp = sess.request(method, url, **kw)
            else: resp = requests.request(method, url, **kw)
        except Exception as e:
            # requests encodes Basic credentials in _basic_auth_str; only that UnicodeEncodeError
            # is translated to net's message. A header or bearer token that fails to encode is not.
            from_basic = any(frame.name == "_basic_auth_str" for frame in traceback.extract_tb(e.__traceback__))
            out.append(({"python_error": type(e).__name__, "message": str(e)[:400], "basic_auth_latin1": from_basic}, [])); continue
        try:
            if step.get("raise"):
                try:
                    resp.raise_for_status(); out.append(({"http_error": ""}, []))
                except requests.HTTPError as e:
                    out.append(({"http_error": str(e)}, []))
                continue
            if stream:
                # The harnesses call iter_lines() with no arguments: bytes, split on LF/CR/CRLF only.
                # Harnesses decode those bytes as UTF-8 themselves (minimax/novita .decode("utf-8"),
                # ollama json.loads(line)); compare that.
                lines = [l.decode("utf-8", "replace") for l in resp.iter_lines()]
                sm = spec_summary(resp.status_code, resp.headers, resp.url, "", b"", show, True)
                out.append((sm, lines)); continue
            if download:
                path = pathlib.Path(workdir) / download
                if resp.status_code >= 400:
                    sm = spec_summary(resp.status_code, resp.headers, resp.url, resp.text, resp.content, show, omit)
                else:
                    with open(path, "wb") as f:
                        for chunk in resp.iter_content(65536):
                            if chunk: f.write(chunk)
                    sm = spec_summary(resp.status_code, resp.headers, resp.url, "", b"", show, omit)
                out.append((sm, [])); continue
            sm = spec_summary(resp.status_code, resp.headers, resp.url, resp.text, resp.content, show, omit)
            out.append((sm, []))
        finally:
            resp.close()
    return out

def parse_blood(stdout):
    results = []; pending = []
    for line in stdout.split(chr(10)):
        if line.startswith("L:"): pending.append(json.loads(line[2:]))
        elif line.strip():
            results.append((json.loads(line), pending)); pending = []
    return results

def run_blood(spec, workdir):
    p = subprocess.run([str(NETCHECK)], input=json.dumps(spec).encode(), capture_output=True, cwd=workdir, timeout=120)
    if p.returncode != 0:
        raise RuntimeError(f"netcheck exit {p.returncode}: {p.stderr.decode()[:500]}")
    return parse_blood(p.stdout.decode())

def norm_summary(s):
    s = json.loads(json.dumps(s))
    if "python_error" in s:
        # requests raises; net reports it as an error. A non-latin-1 Basic credential raises
        # UnicodeEncodeError inside requests' _basic_auth_str (message names the character); net
        # refuses it without echoing the character, so compare the reason, not the character.
        # Only that Basic-auth error is translated; every other error keeps requests' own message.
        if s.get("python_error") == "UnicodeEncodeError" and s.get("basic_auth_latin1"):
            return {"error_kind": "other", "detail": "basic auth username or password is not latin-1"}
        return {"error_kind": "other", "detail": s.get("message", "")}
    if isinstance(s.get("url"), str):
        s["url"] = re.sub(r"^(https?://)[^/@]+@", r"\1", s["url"])
    if isinstance(s.get("text"), str) and s["text"]:
        try: d = json.loads(s["text"])
        except ValueError: d = None
        if isinstance(d, dict) and {"method", "path", "headers", "body_b64"} <= set(d):
            headers = d.get("headers", {})
            ct = headers.get("content-type", "")
            m = re.search(r"boundary=([^; ]+)", ct)
            if m:
                b = m.group(1)
                headers["content-type"] = ct.replace(b, "<BOUNDARY>")
                raw = base64.b64decode(d.get("body_b64", ""))
                raw = raw.replace(b.encode(), b"<BOUNDARY>")
                d["body_b64"] = base64.b64encode(raw).decode()
            s["text"] = json.dumps(d, ensure_ascii=False, sort_keys=True)
            if "body_b64" in s: s["body_b64"] = base64.b64encode(s["text"].encode()).decode()
    return s

def norm_results(results):
    return [(norm_summary(s), lines) for s, lines in results]

def scenario(base, steps, session=False, session_spec=None):
    s = {"base": base, "steps": steps}
    if session: s["session"] = True; s["session_spec"] = session_spec or {}
    return s

def run_case(name, spec, bad, total, pyroot, blroot):
    total[0] += 1
    py_dir = pathlib.Path(tempfile.mkdtemp(dir=pyroot)); bl_dir = pathlib.Path(tempfile.mkdtemp(dir=blroot))
    try:
        py = norm_results(run_python(spec, py_dir))
        bl = norm_results(run_blood(spec, bl_dir))
        if py != bl:
            bad[0] += 1
            print(f"✖ {name}")
            for i, ((ps, pl), (bs, blines)) in enumerate(zip(py, bl)):
                if (ps, pl) != (bs, blines):
                    print(f"   step {i}: python={json.dumps(ps, ensure_ascii=False)[:400]} lines={pl}")
                    print(f"            blood ={json.dumps(bs, ensure_ascii=False)[:400]} lines={blines}")
            if len(py) != len(bl): print(f"   steps: python {len(py)} blood {len(bl)}")
            return False
        for step in spec["steps"]:
            if step.get("download"):
                a = (py_dir / step["download"]).read_bytes() if (py_dir / step["download"]).exists() else None
                b = (bl_dir / step["download"]).read_bytes() if (bl_dir / step["download"]).exists() else None
                if a != b:
                    bad[0] += 1
                    print(f"✖ {name}: downloaded file differs ({None if a is None else len(a)} vs {None if b is None else len(b)} bytes)")
                    return False
        return True
    finally:
        shutil.rmtree(py_dir, ignore_errors=True); shutil.rmtree(bl_dir, ignore_errors=True)

# ── Seeded fuzz of params, data, files, auth and charset against requests ──────────────
# Values: None, empty, nested lists/dicts, non-ASCII, quotes, signs. Deterministic for a seed
# (same generator in this file, so no fuzz tool is needed on the Blood side).
UD = chr(0xF1) + chr(0xE9) + chr(0x20AC) + chr(0x1F5FA)
ANY = [None, "", 0, -1, 1.5, True, False, "plain", "two words", "a/b?c=d&e", 'quo"te', "'q'", UD, "a\nb", "\x0bvt", "x" * 5]
def pick(r): return r.choice(ANY)
def val(r, d=0):
    k = r.randrange(7 if d < 2 else 4)
    if k < 4: return pick(r)
    if k == 4: return [pick(r) for _ in range(r.randrange(1, 4))]
    if k == 5: return [val(r, d + 1) for _ in range(r.randrange(1, 3))]
    return {("k" + r.choice("abc")): val(r, d + 1) for _ in range(r.randrange(1, 3))}
def fuzz_cases(seed, n):
    r = random.Random(seed)
    out = []
    for _ in range(n):
        kind = r.choice(["params", "data", "files", "auth", "charset"])
        if kind == "params":
            params = {r.choice(["a", "b", "kñ", "sp ace", ""]): val(r) for _ in range(r.randrange(1, 4))}
            out.append({"method": r.choice(["GET", "POST", "PUT", "PATCH"]), "url": "/echo", "params": params})
        elif kind == "data":
            data = {r.choice(["a", "b", "kñ", "sp ace", ""]): val(r) for _ in range(r.randrange(1, 4))}
            # requests sends a chunked empty body when every value is None/[]; pkg/http sends
            # Content-Length: 0 (documented in net/README.md). Keep one non-empty value here.
            def empty_val(v):
                if v is None: return True
                if isinstance(v, list): return all(x is None for x in v)
                if isinstance(v, dict): return len(v) == 0
                return False
            if all(empty_val(v) for v in data.values()): data["a"] = r.choice(["1", "x y", UD])
            step = {"method": r.choice(["POST", "PUT", "PATCH"]), "url": "/echo", "data": data}
            if r.random() < 0.25: step["json"] = {"j": pick(r)}
            out.append(step)
        elif kind == "files":
            data = {r.choice(["a", "b", "kñ", ""]): val(r) for _ in range(r.randrange(0, 3))}
            files = [{"field": r.choice(["f", "file", 'n"m']), "filename": r.choice(["a.txt", 'a"b.txt', UD + ".bin"]),
                      "data_b64": base64.b64encode(r.choice([b"1", b"hello", bytes([0, 1, 255])])).decode()}]
            if r.random() < 0.4: files[0]["content_type"] = "text/plain"
            out.append({"method": "POST", "url": "/echo", "files": files, "data": data})
        elif kind == "auth":
            if r.random() < 0.5:
                out.append({"method": "GET", "url": "/echo", "auth": {"kind": "basic", "username": r.choice(["u", "ñu", "user:name", ""]), "password": r.choice(["p", "p:w", "é", ""])}})
            else:
                # ASCII tokens only: pkg/http sends header text as UTF-8, requests as latin-1
                # (documented in net/README.md).
                out.append({"method": "GET", "url": "/echo", "auth": {"kind": r.choice(["bearer", "token"]), "token": r.choice(["tok", "tok-1", "tok.1", ""])}})
        else:
            cts = ["text/plain", "text/plain; charset=utf-8", "text/plain; charset=ISO-8859-1", "text/plain; charset=windows-1252", "text/plain; charset=bogus",
                   "text/plain; charset=", "application/json", "application/json; charset=ISO-8859-1", "text/plain; charset=iso-8859-15; charset=utf-8",
                   "Text/Plain", "application/vnd.api+json", "application/octet-stream", ""]
            ct = r.choice(cts)
            body = r.choice([b"", b"plain", ("caf" + UD[:2]).encode("latin-1", "ignore"), UD.encode(), b'a\x85b\xe2\x80\xa8c', b'\xff\xfeh\x00'])
            # Without text/json and without a charset requests guesses with charset_normalizer,
            # which is documented as a difference; keep those bodies ASCII so both agree.
            if "charset" not in ct and "text" not in ct and "application/json" not in ct:
                body = r.choice([b"", b"plain", b" {\"a\": 1} ".replace(b"\\", b"")])
            out.append({"method": "GET", "url": "/fuzz", "headers": [["X-Fuzz-CT", ct], ["X-Fuzz-Body", base64.b64encode(body).decode()]]})
    return out

def main():
    bad = [0]; total = [0]
    if not NETCHECK.exists():
        print("missing dist/netcheck; build net.main first"); sys.exit(1)
    pyroot = pathlib.Path(tempfile.mkdtemp(prefix="net-py-")); blroot = pathlib.Path(tempfile.mkdtemp(prefix="net-bl-"))
    certdir = pathlib.Path(tempfile.mkdtemp(prefix="net-cert-"))
    p_http = free_port(); p_https = free_port(); p_tls12 = free_port()
    try:
        start("http", p_http)
        cert = certdir / "cert.pem"; key = certdir / "key.pem"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-keyout", str(key), "-out", str(cert),
                        "-days", "2", "-nodes", "-subj", "/CN=localhost"], check=True, capture_output=True)
        start("https", p_https, cert, key)
        start("tls12", p_tls12, cert, key)
        H = f"http://127.0.0.1:{p_http}"
        cases = []
        # 1. query strings
        cases.append(("query params", scenario(H, [
            {"method": "GET", "url": "/echo?b=2", "params": {"a": "1", "ñ": "é 🗺", "s": "a b/c", "none": None, "lst": [1, 2], "t": True, "n": 3.5, "empty": ""}},
            {"method": "GET", "url": "/echo", "params": {"neg": -5, "f": -0.5, "zero": 0, "lst": [], "lst2": ["x", "x y"]}},
            {"method": "GET", "url": "/echo", "params": [["a", "1"], ["a", "2"], ["b", None], ["c", ["1", "2"]]]},
            {"method": "GET", "url": "/echo", "params": {"a": {"k": 1, "j": 2}}},
            {"method": "GET", "url": "/echo", "params": "x=1&y=2 a"},
            {"method": "GET", "url": "/echo", "params": "q=ñ x"},
            {"method": "GET", "url": "/echo?a=1", "params": "q=%C3%B1"},
            {"method": "GET", "url": "/echo", "params": "q=50%"},
            {"method": "GET", "url": "/echo", "params": "q=50%2"},
            {"method": "GET", "url": "/echo", "params": "x=50% "},
            {"method": "GET", "url": "/echo?a=1", "params": "q=50%"},
            {"method": "GET", "url": "/echo?q=50%"},
            {"method": "GET", "url": "/echo?x=1&", "params": {"a": "1"}},
            {"method": "GET", "url": "/echo", "params": {"a": True, "b": 1.0}},
            {"method": "GET", "url": "/echo", "params": {"a": [1, None, 2], "b": [None], "c": [[1, None], 3], "d": [{"x": 1}, None]}},
        ])))
        # 2. headers
        cases.append(("headers", scenario(H, [
            {"method": "GET", "url": "/echo", "headers": [["X-A", "1"], ["x-miX", "two"]], "show_headers": ["X-A", "missing"]},
            {"method": "GET", "url": "/echo", "headers": [["X-T", "text/plain"]]},
            {"method": "GET", "url": "/headers/repeated", "show_headers": ["X-A", "Set-Cookie", "X-None"]},
        ])))
        # 2b. repeated headers keep every Set-Cookie in a session, and Reply.header joins values
        cases.append(("repeated headers and cookies", scenario(H, [
            {"method": "GET", "url": "/headers/repeated", "show_headers": ["X-A", "Set-Cookie"]},
            {"method": "GET", "url": "/echo"},
        ], session=True)))
        # 3. json
        cases.append(("json", scenario(H, [
            {"method": "POST", "url": "/echo", "json": {"a": "ñ", "b": [1, 2], "c": None, "d": 1.0, "e": True, "emoji": "🗺", "empty": ""}},
            {"method": "PUT", "url": "/echo", "json": [1, "dos", {"k": -3}]},
        ])))
        # 4. forms
        cases.append(("forms", scenario(H, [
            {"method": "POST", "url": "/echo", "data": {"a": "1", "b": "x y", "ñ": "é", "lst": ["1", "2"], "none": None, "empty": ""}},
            {"method": "PATCH", "url": "/echo", "data": [["k", "v1"], ["k", "v2"], ["n", "-1"]]},
            {"method": "POST", "url": "/echo", "data": {}},
            {"method": "POST", "url": "/echo", "data": {"a": {"k": 1, "j": 2}}},
            {"method": "POST", "url": "/echo", "data": {"a": 1}, "json": {"b": 2}},
            {"method": "POST", "url": "/echo", "data": {"a": "x", "b": "y"}},
            {"method": "POST", "url": "/echo", "data": {"a": [1, None, 2], "b": [None], "c": [[1, None], 3]}},
        ])))
        # 5. multipart
        b64 = lambda b: base64.b64encode(b).decode()
        cases.append(("multipart", scenario(H, [
            {"method": "POST", "url": "/echo", "data": {"filename": "añ.txt", "empty": "", "lst": ["v1", "v2"]},
             "files": [{"field": "file", "filename": "añ.txt", "content_type": "text/plain", "data_b64": b64(b"hello\nworld")},
                       {"field": "bin", "filename": "x.bin", "data_b64": b64(b"\x00\x01\xff")}]},
        ])))
        # 5b. multipart escaping and error
        cases.append(("multipart escaping", scenario(H, [
            {"method": "POST", "url": "/echo", "files": [{"field": "file", "filename": 'a"b.txt', "data_b64": b64(b"x")}]},
            {"method": "POST", "url": "/echo", "files": [{"field": "file", "filename": "c\r\nX-Inj: 1.txt", "data_b64": b64(b"x")}]},
            {"method": "POST", "url": "/echo", "files": [{"field": 'n"me\r\n', "filename": "f.txt", "data_b64": b64(b"y")}]},
            {"method": "POST", "url": "/echo", "files": [{"field": "f", "filename": "a.txt", "content_type": "text/plain", "data_b64": b64(b"1")}], "data": {"k": "v"}},
            {"method": "POST", "url": "/echo", "files": [{"field": "f", "filename": "a.txt", "data_b64": b64(b"1")}], "data": {"a": [1, None, 2], "b": [None], "c": [[1, 2]]}},
        ])))
        # 5c. requests rejects a string data with files
        cases.append(("files with string data", scenario(H, [
            {"method": "POST", "url": "/echo", "files": [{"field": "f", "filename": "a.txt", "data_b64": b64(b"1")}], "data": "x"},
        ])))
        # 6. auth
        cases.append(("auth basic and token", scenario(H, [
            {"method": "GET", "url": "/echo", "auth": {"kind": "basic", "username": "usñ", "password": "p:w"}},
            {"method": "GET", "url": "/echo", "auth": {"kind": "bearer", "token": "tok-123"}},
            {"method": "GET", "url": "/echo", "auth": {"kind": "token", "token": "jms-42"}},
            {"method": "GET", "url": f"http://u:p%20w@127.0.0.1:{p_http}/echo"},
            {"method": "GET", "url": "/echo", "auth": {"kind": "basic", "username": "u", "password": "\u20ac"}},
            {"method": "GET", "url": f"http://u:p@ss@127.0.0.1:{p_http}/echo"},
            {"method": "GET", "url": f"http://bob@127.0.0.1:{p_http}/echo"},
            {"method": "GET", "url": f"http://bob:@127.0.0.1:{p_http}/echo"},
            {"method": "GET", "url": f"http://:pw@127.0.0.1:{p_http}/echo"},
            {"method": "GET", "url": "/echo/a b?q=é x"},
            {"method": "GET", "url": "/echo/ñ"},
            {"method": "GET", "url": "/echo/a%20b"},
            {"method": "GET", "url": "/%7E%41%2f%zz"},
            {"method": "GET", "url": "/echo/a/../b"},
            {"method": "GET", "url": f"http://127.0.0.1:{p_http}"},
            {"method": "GET", "url": f"http://localhost.:{p_http}/echo"},
        ])))
        # 7. redirects method/body
        cases.append(("redirects", scenario(H, [
            {"method": "GET", "url": "/redirect/301"},
            {"method": "GET", "url": "/redirect/302"},
            {"method": "POST", "url": "/redirect/301", "data": {"a": "b"}},
            {"method": "POST", "url": "/redirect/302", "data": {"a": "b"}},
            {"method": "POST", "url": "/redirect/303", "data": {"a": "b"}},
            {"method": "POST", "url": "/redirect/307", "data": {"a": "b"}},
            {"method": "POST", "url": "/redirect/308", "json": {"k": 1}},
            {"method": "PUT", "url": "/redirect/302", "data": {"a": "b"}},
            {"method": "PUT", "url": "/redirect/303", "data": {"a": "b"}},
            {"method": "PUT", "url": "/redirect/307", "data": {"a": "b"}},
            {"method": "GET", "url": "/redirect/rel"},
            {"method": "GET", "url": "/redirect/noloc"},
            {"method": "GET", "url": "/redirect/302", "allow_redirects": False},
            {"method": "GET", "url": "/redirect/userinfo"},
            {"method": "GET", "url": "/redirect/404"},
        ])))
        # 8. cookies in a session
        cases.append(("session cookies", scenario(H, [
            {"method": "GET", "url": "/cookie/set"},
            {"method": "GET", "url": "/echo"},
            {"method": "GET", "url": "/only/echo"},
            {"method": "GET", "url": "/cookie/change"},
            {"method": "GET", "url": "/only/echo", "headers": [["X-After", "1"]]},
            {"method": "GET", "url": "/redirect/setcookie"},
            {"method": "GET", "url": "/echo"},
            {"method": "GET", "url": "/cookie/clear"},
            {"method": "GET", "url": "/echo"},
            {"method": "GET", "url": "/cookie/many"},
            {"method": "GET", "url": "/echo"},
        ], session=True)))
        # 9. cross-origin redirect strips credentials and cookies
        cases.append(("cross-origin redirect", scenario(H, [
            {"method": "GET", "url": "/cookie/set"},
            {"method": "GET", "url": "/redirect/cross"},
        ], session=True, session_spec={"auth": {"kind": "basic", "username": "user", "password": "secret"}, "headers": [["X-Sess", "1"]]})))
        # 10. text decoding
        text_steps = [{"method": "GET", "url": p} for p in ["/text/latin1", "/text/latin1-none", "/text/latin1-alias", "/text/latin1-alias2", "/text/utf8", "/text/utf16", "/text/utf16be", "/text/utf32", "/text/utf32le", "/text/utf32be", "/text/utf16le-bom", "/text/utf16be-bom", "/text/utf16le-bebom", "/text/utf16be-lebom", "/text/utf32le-bom", "/text/utf32be-bom", "/text/utf32le-bebom", "/text/utf32be-lebom", "/text/utf16-hi-stray", "/text/utf16le-hi-stray", "/text/utf16be-hi-stray", "/text/utf16le-hihi-stray", "/text/utf16le-lo-stray", "/text/cp1252", "/text/cp1251", "/text/koi8", "/text/latin15", "/text/dup-charset", "/text/bogus", "/text/bom", "/text/replace", "/text/json", "/text/json-charset", "/text/plusjson", "/text/upper", "/text/json-upper", "/text/empty-charset", "/text/empty-charset-json", "/gzip"]]
        text_steps.append({"method": "GET", "url": "/text/dup-content-type", "show_headers": ["Content-Type"]})
        text_steps.append({"method": "GET", "url": "/text/dup-content-type2", "show_headers": ["Content-Type"]})
        cases.append(("text charset", scenario(H, text_steps)))
        # 11. streams
        cases.append(("stream lines", scenario(H, [
            {"method": "GET", "url": "/stream/lines", "stream": True, "omit_body": True},
            {"method": "GET", "url": "/stream/breaks", "stream": True, "omit_body": True},
            {"method": "GET", "url": "/stream/ndjson-breaks", "stream": True, "omit_body": True},
            {"method": "GET", "url": "/stream/latin1", "stream": True, "omit_body": True},
        ])))
        # 12. download to file, with no size limit like requests (a 270 MiB body)
        cases.append(("download", scenario(H, [
            {"method": "GET", "url": "/download/big", "download": "out.bin", "omit_body": True, "timeout_ms": 30000},
            {"method": "GET", "url": "/status/404", "download": "nope.bin", "omit_body": True},
            {"method": "GET", "url": "/download/huge", "download": "huge.bin", "omit_body": True, "timeout_ms": 120000},
        ])))
        # 13. raise_for_status: Python's HTTPStatus phrases, custom server phrases, URL form
        cases.append(("raise_for_status", scenario(H, [
            {"method": "GET", "url": "/status/404", "raise": True},
            {"method": "GET", "url": "/status/500", "raise": True},
            {"method": "GET", "url": "/status/403", "raise": True},
            {"method": "GET", "url": "/status/418", "raise": True},
            {"method": "GET", "url": "/status/422", "raise": True},
            {"method": "GET", "url": "/status/413", "raise": True},
            {"method": "GET", "url": "/status/414", "raise": True},
            {"method": "GET", "url": "/status/429", "raise": True},
            {"method": "GET", "url": "/status/451", "raise": True},
            {"method": "GET", "url": "/status/408", "raise": True},
            {"method": "GET", "url": "/status/599", "raise": True},
            {"method": "GET", "url": "/status/200", "raise": True},
            {"method": "GET", "url": "/redirect/302", "allow_redirects": False, "raise": True},
            {"method": "GET", "url": f"http://127.0.0.1:{p_http}/status/404", "raise": True},
            {"method": "GET", "url": f"http://localhost:{p_http}/status/404", "raise": True},
            {"method": "GET", "url": f"http://localhost.:{p_http}/status/404", "raise": True},
        ])))
        # 14. status codes and empty bodies
        cases.append(("statuses", scenario(H, [
            {"method": "GET", "url": "/status/204"}, {"method": "DELETE", "url": "/status/200"}, {"method": "GET", "url": "/status/404"},
        ])))
        for name, spec in cases:
            if not run_case(name, spec, bad, total, pyroot, blroot): pass
            else: print(f"✔ {name}")
        # A download that is cut leaves no file behind (and an existing target and a user's
        # `<path>.part` untouched), unlike requests' half file.
        total[0] += 1
        cut_spec = scenario(H, [{"method": "GET", "url": "/error/download-cut", "download": "cut.bin", "omit_body": True, "timeout_ms": 3000}])
        bl_dir = pathlib.Path(tempfile.mkdtemp(dir=blroot))
        py_dir = pathlib.Path(tempfile.mkdtemp(dir=pyroot))
        try:
            bl_res = run_blood(cut_spec, str(bl_dir))[0][0]
            left = sorted(p.name for p in bl_dir.iterdir())
            ok = bl_res.get("error_kind") == "other" and not left
            # A pre-existing target and a user's own cut.bin.part survive a cut download.
            (bl_dir / "cut.bin").write_bytes(b"OLD"); (bl_dir / "cut.bin.part").write_bytes(b"KEEP")
            run_blood(cut_spec, str(bl_dir))
            if (bl_dir / "cut.bin").read_bytes() != b"OLD" or (bl_dir / "cut.bin.part").read_bytes() != b"KEEP" or sorted(p.name for p in bl_dir.iterdir()) != ["cut.bin", "cut.bin.part"]:
                ok = False
                print(f"✖ cut download clobbered an existing file: {sorted(p.name for p in bl_dir.iterdir())}")
            if ok:
                print("✔ cut download fails and leaves existing files untouched")
            else:
                bad[0] += 1
                print(f"✖ cut download: result={bl_res} files={left}")
        finally:
            shutil.rmtree(bl_dir, ignore_errors=True); shutil.rmtree(py_dir, ignore_errors=True)

        # Error behaviour: each fails with its own kind, never with credentials. The secret is
        # really in the request (userinfo in the URL, or a header) and must not appear in the reply.
        secret_tests = [
            ("refused", {"base": "", "steps": [{"method": "GET", "url": "http://127.0.0.1:1/", "auth": {"kind": "bearer", "token": "s3cr3t-token"}}]}, "connect", "s3cr3t-token"),
            ("refused with credentials", {"base": "", "steps": [{"method": "GET", "url": "http://u:s3cr3t@127.0.0.1:1/", "headers": [["Authorization", "Bearer s3cr3t-token"]]}]}, "connect", "s3cr3t"),
            ("cut body", {"base": H, "steps": [{"method": "GET", "url": "/error/cut", "timeout_ms": 3000, "auth": {"kind": "basic", "username": "u", "password": "s3cr3t"}}]}, "other", "s3cr3t"),
            ("slow headers", {"base": H, "steps": [{"method": "GET", "url": "/error/slow-headers", "timeout_ms": 150, "auth": {"kind": "bearer", "token": "s3cr3t-token"}}]}, "timeout", "s3cr3t-token"),
            ("slow body", {"base": H, "steps": [{"method": "GET", "url": "/error/slow-body", "timeout_ms": 150, "auth": {"kind": "bearer", "token": "s3cr3t-token"}}]}, "timeout", "s3cr3t-token"),
            ("garbage reply", {"base": H, "steps": [{"method": "GET", "url": "/error/garbage", "timeout_ms": 3000, "auth": {"kind": "bearer", "token": "s3cr3t-token"}}]}, "other", "s3cr3t-token"),
            ("invalid TLS certificate", {"base": "", "steps": [{"method": "GET", "url": f"https://u:s3cr3t@127.0.0.1:{p_https}/echo", "auth": {"kind": "bearer", "token": "s3cr3t-token"}}]}, "connect", "s3cr3t"),
            ("TLS 1.2 only host", {"base": "", "steps": [{"method": "GET", "url": f"https://u:s3cr3t@127.0.0.1:{p_tls12}/echo"}]}, "connect", "s3cr3t"),
            ("too many redirects", {"base": H, "steps": [{"method": "GET", "url": "/redirect/loop", "auth": {"kind": "bearer", "token": "s3cr3t-token"}}]}, "other", "s3cr3t-token"),
        ]
        # First prove the secret does reach the server, so a leak in the error is really testable.
        total[0] += 1
        probe = scenario(H, [{"method": "GET", "url": "/echo", "auth": {"kind": "bearer", "token": "s3cr3t-token"}}, {"method": "GET", "url": f"http://u:s3cr3t@127.0.0.1:{p_http}/echo"}])
        prow = norm_results(run_blood(probe, str(blroot)))
        seen = json.dumps(prow)
        second_auth = json.loads(prow[1][0]["text"])["headers"].get("authorization", "")
        if "s3cr3t-token" in seen and second_auth == "Basic dTpzM2NyM3Q=":
            print("✔ the stand-in server sees the credentials its error cases send")
        else:
            bad[0] += 1
            print(f"✖ the stand-in server did not see the credentials: {seen[:300]}")
        # Only requests' Basic-auth UnicodeEncodeError (raised by _basic_auth_str) is translated
        # to net's fixed message; an error from a header or a bearer token keeps requests' own
        # message. Real requests calls, not hand-made summaries.
        total[0] += 1
        checks = [
            ("basic auth ascii + non-latin-1 header",
             [{"method": "GET", "url": "/echo", "auth": {"kind": "basic", "username": "u", "password": "p"}, "headers": [["X-A", "\u20ac"]]}],
             False, None),
            ("bearer token with non-latin-1",
             [{"method": "GET", "url": "/echo", "auth": {"kind": "bearer", "token": "t\u20ac"}}],
             False, None),
            ("basic auth non-latin-1 password",
             [{"method": "GET", "url": "/echo", "auth": {"kind": "basic", "username": "u", "password": "\u20ac"}}],
             True, "basic auth username or password is not latin-1"),
        ]
        probe_bad = []
        for label, steps, want_basic, want_detail in checks:
            raw = run_python({"base": H, "steps": steps}, str(blroot))[0][0]
            norm = norm_summary(raw)
            if raw.get("python_error") != "UnicodeEncodeError" or bool(raw.get("basic_auth_latin1")) != want_basic:
                probe_bad.append(f"{label}: raw={raw}")
            elif want_detail is not None and norm.get("detail") != want_detail:
                probe_bad.append(f"{label}: norm={norm}")
            elif want_detail is None and (norm.get("detail") == "basic auth username or password is not latin-1" or "latin-1" not in norm.get("detail", "")):
                probe_bad.append(f"{label}: wrongly translated norm={norm}")
        if probe_bad:
            bad[0] += 1
            print("✖ only the Basic-auth UnicodeEncodeError is translated: " + "; ".join(probe_bad))
        else:
            print("✔ only the Basic-auth UnicodeEncodeError is translated to net's message")
        for name, spec, want_kind, secret in secret_tests:
            total[0] += 1
            try:
                res = run_blood(spec, str(blroot))[0][0]
            except Exception as e:
                bad[0] += 1
                print(f"✖ {name}: netcheck crashed: {e}"); continue
            ok = res.get("error_kind") == want_kind and bool(res.get("detail", ""))
            if "TLS 1.2" in name:
                d = res.get("detail", "").lower()
                ok = ok and "tls" in d and ("handshake" in d or "alert" in d or "protocol" in d)
            if "invalid TLS" in name:
                ok = ok and "tls" in res.get("detail", "").lower() and "certificate" in res.get("detail", "").lower()
            if secret in json.dumps(res):
                ok = False
                print(f"   credential leaked in {name}: {res}")
            # requests' own failure category for the same case, when requests fails too
            req_ok = True; req_what = ""
            try:
                if "TLS 1.2" in name:
                    req_what = "requests (OpenSSL) speaks TLS 1.2 and succeeds"
                elif "invalid TLS" in name:
                    try: requests.get(f"https://127.0.0.1:{p_https}/echo", timeout=5); req_ok = False; req_what = "unexpected success"
                    except requests.exceptions.SSLError: req_what = "SSLError"
                elif "slow" in name:
                    try: requests.get(H + spec["steps"][0]["url"], timeout=0.15); req_ok = False; req_what = "unexpected success"
                    except requests.exceptions.Timeout: req_what = "Timeout"
                    except requests.exceptions.ConnectionError as e:
                        req_ok = "timed out" in str(e).lower(); req_what = "Read timed out" if req_ok else "unexpected ConnectionError"
                elif "refused" in name:
                    try: requests.get(spec["steps"][0]["url"], timeout=3); req_ok = False; req_what = "unexpected success"
                    except requests.exceptions.ConnectionError: req_what = "ConnectionError"
                elif "redirects" in name:
                    try: requests.get(H + "/redirect/loop", timeout=5); req_ok = False; req_what = "unexpected success"
                    except requests.exceptions.TooManyRedirects: req_what = "TooManyRedirects"
                elif "cut" in name or "garbage" in name:
                    try: requests.get(H + spec["steps"][0]["url"], timeout=3); req_ok = False; req_what = "unexpected success"
                    except requests.exceptions.RequestException: req_what = "RequestException"
            except Exception as e:
                req_ok = False; req_what = f"unexpected {type(e).__name__}: {e}"
            if not ok or not req_ok:
                bad[0] += 1
                print(f"✖ {name}: blood={res} requests={req_what}")
            else:
                print(f"✔ {name} ({res['error_kind']}; {res.get('detail', '')[:70]}; requests: {req_what or 'n/a'})")

        # Seeded fuzz: params, data, files, auth and charset values against requests, step by step.
        total[0] += 1
        seed = int(os.environ.get("NET_FUZZ_SEED", "1")); count = int(os.environ.get("NET_FUZZ_COUNT", "300"))
        steps = fuzz_cases(seed, count)
        failed_steps = []
        chunk = 25
        py_dir = pathlib.Path(tempfile.mkdtemp(dir=pyroot)); bl_dir = pathlib.Path(tempfile.mkdtemp(dir=blroot))
        try:
            for i in range(0, len(steps), chunk):
                piece = steps[i:i + chunk]
                spec = {"base": H, "steps": piece}
                py = norm_results(run_python(spec, py_dir)); bl = norm_results(run_blood(spec, bl_dir))
                for j, ((ps, pl), (bs, blines)) in enumerate(zip(py, bl)):
                    if (ps, pl) != (bs, blines):
                        failed_steps.append((i + j, piece[j], ps, bs))
                if len(py) != len(bl): failed_steps.append((i, {"note": "length differs"}, len(py), len(bl)))
        finally:
            shutil.rmtree(py_dir, ignore_errors=True); shutil.rmtree(bl_dir, ignore_errors=True)
        if failed_steps:
            bad[0] += 1
            print(f"✖ fuzz seed={seed} ({len(failed_steps)}/{len(steps)} steps differ)")
            for idx, step_in, ps, bs in failed_steps[:12]:
                print(f"   step {idx}: {json.dumps(step_in, ensure_ascii=False)[:240]}")
                print(f"      python={json.dumps(ps, ensure_ascii=False)[:300]}")
                print(f"      blood ={json.dumps(bs, ensure_ascii=False)[:300]}")
        else:
            print(f"✔ fuzz seed={seed}: {len(steps)} random params/data/files/auth/charset steps identical to requests")

        # Streaming really arrives before the answer ends: first line comes early.
        total[0] += 1
        spec = scenario(H, [{"method": "GET", "url": "/stream/slow", "stream": True, "omit_body": True}])
        p = subprocess.Popen([str(NETCHECK)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd=str(blroot))
        p.stdin.write(json.dumps(spec).encode()); p.stdin.close()
        first = None; t0 = time.perf_counter(); lines = []
        while True:
            line = p.stdout.readline().decode()
            if not line: break
            if line.startswith("L:"):
                if first is None: first = time.perf_counter() - t0
                lines.append(json.loads(line[2:]))
            else:
                last = json.loads(line)
        p.wait()
        if first is not None and first < 0.5 and lines == ["first", "second"]:
            print(f"✔ stream arrives while server writes (first line after {first:.2f}s)")
        else:
            bad[0] += 1
            print(f"✖ stream timing: first={first} lines={lines}")
    finally:
        stop_all(); shutil.rmtree(pyroot, ignore_errors=True); shutil.rmtree(blroot, ignore_errors=True); shutil.rmtree(certdir, ignore_errors=True)
    print(f"{total[0] - bad[0]}/{total[0]} scenarios passed")
    sys.exit(1 if bad[0] else 0)

if __name__ == "__main__":
    main()
