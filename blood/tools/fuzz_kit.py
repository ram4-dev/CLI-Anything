"""Random values, numbers, XML and dates through CPython and the Blood kit: every answer must be the same text."""
import datetime, hashlib, json, random, struct, subprocess, sys
from xml.etree import ElementTree as ET
ET.register_namespace("svg", "urn:svg"); R = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 1); N = int(sys.argv[3]) if len(sys.argv) > 3 else 4000
CH = "ab ñ🗺\n\t\r\"'\\/<>&;é\x01\x7f\u2028=-0"
def fp(v): return "sha256:" + hashlib.sha256(json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
def txt(n=8, bad=""): return "".join(R.choice([c for c in CH if c not in bad]) for _ in range(R.randrange(n)))
def num():
    k = R.randrange(6)
    if k == 0: return R.randrange(-10**6, 10**6)
    if k == 1: return R.randrange(-10**25, 10**25)
    if k == 2: return round(R.uniform(-1000, 1000), R.randrange(5))
    if k == 3: return R.uniform(-1, 1) * 10.0 ** R.randrange(-20, 25)
    if k == 4: return float(R.randrange(-1000, 1000))
    x = struct.unpack("d", R.randbytes(8))[0]; return x if x == x and abs(x) != float("inf") else 0.5
def val(d=3):
    k = R.randrange(8 if d else 5)
    if k < 2: return num()
    if k == 2: return txt()
    if k in (3, 4): return R.choice([None, True, False])
    return [val(d - 1) for _ in range(R.randrange(4))] if k == 5 else {txt(): val(d - 1) for _ in range(R.randrange(4))}
def el(d=3):
    e = ET.Element(R.choice(["a", "{urn:svg}g", "{urn:x}b", "c-d", "{urn:y}q", "{http://purl.org/dc/elements/1.1/}title"]))
    for _ in range(R.randrange(3)): e.set(R.choice(["id", "{urn:svg}k", "{urn:z}w", "n"]), txt(bad="\x01"))
    e.text = R.choice([None, "\n  ", txt(bad="\x01\r")])
    if d: 
        for _ in range(R.randrange(4)): c = el(d - 1); c.tail = R.choice([None, "\n", txt(bad="\x01\r")]); e.append(c)
    return e
def xml_answer(s):
    try: e = ET.fromstring(s)
    except ET.ParseError: return "bad"
    a = ET.tostring(e, encoding="unicode"); ET.indent(e, "  "); return [a, "<?xml version='1.0' encoding='utf-8'?>\n" + ET.tostring(e, encoding="unicode")]
def tried(f, s):
    try: return f(s)
    except ValueError: return None
def decoded(b):
    try: return b.decode().replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeDecodeError as e: return str(e)
Q = []
for _ in range(N):
    v = val(); s = json.dumps(v, ensure_ascii=R.random() < .5); Q.append(({"op": "json", "s": s}, [fp(v), json.dumps(v), json.dumps(v, indent=2, sort_keys=True, ensure_ascii=False), str(v)]))
    i = R.randrange(len(s) + 1); b = s[:i] + R.choice([",", "}", "\"", "x", "", "\\"]) + s[i + R.randrange(2):]
    try: w = json.loads(b); want = [fp(w), json.dumps(w), json.dumps(w, indent=2, sort_keys=True, ensure_ascii=False), str(w)]
    except json.JSONDecodeError as e: want = str(e)
    except (ValueError, RecursionError): continue
    if "\\ud" not in b: Q.append(({"op": "json", "s": b}, want))
    x, n = R.choice([float(num())] * 30 + [float('nan'), float('inf'), -float('inf')]), R.randrange(7)
    if not 1e15 <= abs(x) < float('inf'): Q.append(({"op": "fixed", "x": x, "n": n}, [f"{x:.{n}f}", round(x, n)]))
    s = ET.tostring(el(), encoding="unicode"); Q.append(({"op": "xml", "s": s}, xml_answer(s)))
    i = R.randrange(len(s)); s = s[:i] + s[i + 1:]; Q.append(({"op": "xml", "s": s}, xml_answer(s)))
    s = "".join(R.choice(["0", "1", "9", "00", "12345678901", "_", ".", "e", "E", "+", "-", " ", "\u3000", "inf", "nan", "Infinity", "x", ""]) for _ in range(R.randrange(1, 6)))
    f = tried(float, s); Q.append(({"op": "num", "s": s}, [tried(int, s), None if f is None else repr(f)]))
    b = bytearray(txt().encode() + R.choice([b"", b"\r\n", "\u20ac\U0001f5fa\ud7ff".encode()]))
    if b and R.random() < .8: i = R.randrange(len(b)); b[i:i + R.randrange(3)] = R.randbytes(R.randrange(2))
    Q.append(({"op": "decode", "b": list(b)}, decoded(bytes(b))))
    us = R.randrange(-10**15, 4 * 10**15) * R.choice([1, 1, 10**6 // 10**6]); Q.append(({"op": "iso", "x": us * 1000}, (datetime.datetime(1970, 1, 1) + datetime.timedelta(microseconds=us)).isoformat()))
p = subprocess.run([sys.argv[1]], input="".join(json.dumps(q) + "\n" for q, _ in Q).encode(), capture_output=True)
out = p.stdout.decode().split("\n")[:-1]; bad = {}
if len(out) != len(Q): sys.exit(f"answers {len(out)} of {len(Q)}; {p.stderr.decode()[-400:]}")
for (q, want), got in zip(Q, out):
    if repr(json.loads(got)) != repr(want): bad.setdefault(q["op"], []).append((q, want, json.loads(got)))
for op, l in bad.items():
    print(op, len(l), "differences")
    for q, w, g in l[:3]: print("  in  ", repr(q)[:700], "\n  py  ", repr(w)[:700], "\n  blood", repr(g)[:700])
print(f"{len(Q) - sum(map(len, bad.values()))}/{len(Q)} identical"); sys.exit(bool(bad))
