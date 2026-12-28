"""Random values, numbers, XML and dates through CPython and the Blood kit: every answer must be the same text."""
import copy, datetime, hashlib, json, operator, os, random, struct, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from py_iso import ensure; ensure()
from xml.etree import ElementTree as ET
from defusedxml.ElementTree import fromstring as defused
ET.register_namespace("svg", "urn:svg"); R = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 1); N = int(sys.argv[3]) if len(sys.argv) > 3 else 4000
CH = "ab ñ🗺İ\n\t\r\"'\\/<>&;é\x01\x7f\u2028=-0"
def fp(v): return "sha256:" + hashlib.sha256(json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
def txt(n=8, bad=""): return "".join(R.choice([c for c in CH if c not in bad]) for _ in range(R.randrange(n)))
# Which branch of the generator each value came from, and which op each py request asked for; every one must be
# taken at least once or the run fails, so a dead branch can't hide (the text branch was dead for a while).
COUNTS = {}
def bump(kind): COUNTS[kind] = COUNTS.get(kind, 0) + 1
HUGE_INTS = [10**309, -10**309, 10**400, -10**400, 2**1024 - 2**970, -(2**1024 - 2**970), 2**1024 - 2**970 - 1, -(2**1024 - 2**970 - 1), 2**1023, -(2**1023), 2**53 + 1, -(2**53 + 1)]
def num():
    k = R.randrange(7)
    if k == 0: bump("num.small_int"); return R.randrange(-10**6, 10**6)
    if k == 1: bump("num.big_int"); return R.randrange(-10**25, 10**25)
    if k == 2: bump("num.round"); return round(R.uniform(-1000, 1000), R.randrange(5))
    if k == 3: bump("num.uniform"); return R.uniform(-1, 1) * 10.0 ** R.randrange(-20, 25)
    if k == 4: bump("num.float_int"); return float(R.randrange(-1000, 1000))
    if k == 5: bump("num.huge_int"); return R.choice(HUGE_INTS)
    bump("num.bits"); x = struct.unpack("d", R.randbytes(8))[0]; return x if x == x and abs(x) != float("inf") else 0.5
def a_float():
    for _ in range(100):
        v = num()
        if isinstance(v, int): v = float(v) if abs(v) < 10**308 else 0.5
        if v == v and abs(v) != float("inf"): return v
    return 0.5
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
def decoded(b):
    try: return b.decode().replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeDecodeError as e: return str(e)
def attempt(f, s):
    try: return str(f(s))
    except ValueError: return "None"
# Documents broken in one to three places. Inside a DTD the kit checks less than expat, so that stays out.
DOCS = ["<?xml version='1.0' encoding='utf-8'?>\r\n<!-- hi - ho --><a>text &lt; <![CDATA[x]]> ]] é🗺<?pi x?></a>\n<!-- end -->", "<m>\n  <d id=\"d\" n=\"Pág 1\"><r><c id='0'/><c id=\"1\" v='a&amp;b &#10;'/></r></d>\n</m>",
    "<!DOCTYPE html><html><b>x</b></html>", "<x:a xmlns:x='u' xmlns='v' x:b='1' b='2'><c xmlns=''/></x:a>", "{\"a\": 1}", "hello world", "<a>&#x41;&#65;</a>"]
BITS = ["<", ">", "&", ";", "/", "?", "!", "-", "]]>", "'", '"', "=", " ", "\n", "\r", "\x01", "é", "\ufffe", "x:", "<a>", "</a>", "<b/>", "a='1'", "&#0;", "&zz;", "<!--", "-->", "<![CDATA[", "<?", "?>", "0", ":", "#", "%", "(", "|", "*"]
def broken():
    s = R.choice(DOCS)
    for _ in range(R.randrange(4)):
        i = R.randrange(len(s) + 1); k = R.randrange(4); s = s[:i] if k == 0 else s[:i] + s[i + R.randrange(1, 6):] if k == 1 else s[:i] + R.choice(BITS) + s[i:]
    return s
def fault(s):
    try: defused(s.encode()); return None
    except (ET.ParseError, ValueError) as e: return str(e)

# Python's answer for kit.divide(v, by, by_type), where by_type "float" says the divisor was written as a float:
# both operands must be numbers; an int-written float divisor is converted to float (so 10**400 overflows), and an
# int dividend is converted to float before a float divisor is checked for zero too.
def py_div(v, by, by_type):
    if not isinstance(v, (int, float, bool)) or not isinstance(by, (int, float, bool)):
        raise TypeError(f"unsupported operand type(s) for /: '{type(v).__name__}' and '{type(by).__name__}'")
    if by_type == "float" or isinstance(by, float):
        y = float(by)
        if isinstance(v, float): return v / y
        x = float(v)
        return x / y
    if isinstance(v, float): return v / float(by)
    return v / by

# Python's own answer for the ops of the kit: ["ok", repr] or ["err", "Class: message"].
def py_ans(f):
    try: return ["ok", repr(f())]
    except Exception as e: return ["err", f"{type(e).__name__}: {e}"]
FLOAT_WORDS = ["inf", "Inf", "INF", "+inf", "-Inf", "infinity", "Infinity", "INFINITY", "-infinity", "+Infinity", "nan", "NaN", "NAN", "-NaN",
               "İnf", "İnfinity", "infİnity", "-İnf", "+İnfinity", "İNFİNİTY", "İ", "Kinf", "  İnf  ", "inf\u00a0", "ınf"]
def float_word():
    w = list(R.choice(["inf", "infinity", "nan"]))
    for i in range(len(w)):
        if R.random() < .35: w[i] = w[i].upper()
    if R.random() < .5: w.insert(R.randrange(len(w) + 1), "İ")
    t = "".join(w)
    if R.random() < .3: t = R.choice(["-", "+", " ", ""]) + t
    if R.random() < .2: t += R.choice([" ", "\u00a0", "İ"])
    return t
def py_value():
    k = R.randrange(14)
    if k == 13: bump("value.special_float"); return R.choice([float("nan"), float("inf"), -float("inf"), -0.0])
    if k < 5: return num()
    if k < 8:
        if R.random() < .25: bump("value.float_text"); return float_word()
        bump("value.text")
        return txt(6) if R.random() < .5 else "".join(R.choice("01ab ñ-+9 '١\u00a0\x1c𝟘İ") for _ in range(R.randrange(6)))
    if k < 10:
        v = R.choice([None, True, False]); bump("value.none" if v is None else "value.bool"); return v
    if k == 10: bump("value.list"); return [py_value() for _ in range(R.randrange(3))]
    bump("value.dict"); return {R.choice(["a", "k", "ñ", ""]): py_value() for _ in range(R.randrange(3))}
OPS = ["get", "member", "nth", "size", "each", "less", "more", "equal", "contains", "hash", "div_int", "div_float", "int", "float", "sorted", "put", "append"]
def py_q():
    op = R.choice(OPS); bump("op." + op)
    v = py_value(); w = py_value(); k = R.choice(["a", "k", "ñ", "", "b"]); i = R.choice([-5, -4, -3, -2, -1, 0, 1, 2, 3, 4])
    if op == "nth": bump("nth.negative" if i < 0 else "nth.nonnegative")
    d = py_value(); b = R.choice([0, 1, 2, -3, 7, -2**63, 2**63, 10**19, 10**20, -10**19, 10**309, 10**400, -10**400, True, False])
    if op == "div_int" and abs(int(b)) >= 2**63: bump("div.big_divisor")
    x = R.choice([0.0, -0.0, 1.0, -1.0, 2.0, -3.0, 0.5, 1e-320, 1e308, 7.0, float("inf"), -float("inf"), float("nan")])
    if op == "div_float" and R.random() < .2: v = R.choice(HUGE_INTS); x = R.choice([0.0, -0.0, 1.0, -1.0])
    # Keys of mixed types, keys equal but of different types (0, False, 0.0: sorted is stable, so their order shows),
    # and lists long enough to reach merging (minrun is 32..64) and galloping.
    pool = [py_value() for _ in range(R.randrange(1, 5))]; bump("keys.mixed")
    roll = R.random()
    if roll < .25: pool = [R.randrange(3), float(R.randrange(3)) + 0.5, "a", None, R.randrange(3)]; bump("keys.mixed_types")
    elif roll < .5: pool = R.choice([[0, False, 0.0], [1, True, 1.0], [0, False, 0.0, 1, True, 1.0], [0, -0.0, 0.0, False, 0]]); bump("keys.equal_distinguishable")
    ks = [R.choice(pool) for _ in range(R.choice([0, 1, 2, 3, 4, 5, 8, 20, 70, 200]))]
    q = {"op": "py", "do": op, "v": v, "w": w, "k": k, "i": i, "d": d, "b": b, "x": x, "ks": ks}
    if op == "get": want = py_ans(lambda: getattr(v, "get")(k, d))
    elif op == "member": want = py_ans(lambda: v[k])
    elif op == "nth": want = py_ans(lambda: v[i])
    elif op == "size": want = py_ans(lambda: len(v))
    elif op == "each": want = py_ans(lambda: list(v))
    elif op == "less": want = py_ans(lambda: v < w)
    elif op == "more": want = py_ans(lambda: v > w)
    # Both sides as the kit sees them: through JSON, where Python's decoder shares one NaN object, so [NaN] == [NaN].
    elif op == "equal": want = ["ok", repr(json.loads(json.dumps(v, allow_nan=True)) == json.loads(json.dumps(w, allow_nan=True)))]
    elif op == "contains": want = py_ans(lambda: k in v)
    # Only what `hash` refuses (a list or dict): the kit has no Python hash value, only "can be a key".
    elif op == "hash": want = ["ok", "hashable"] if isinstance(py_ans(lambda: hash(v)), list) and py_ans(lambda: hash(v))[0] == "ok" else py_ans(lambda: hash(v))
    elif op == "div_int": want = py_ans(lambda: v / b)
    elif op == "div_float": want = py_ans(lambda: v / x)
    elif op == "int": want = py_ans(lambda: int(v))
    elif op == "float": want = py_ans(lambda: float(v))
    elif op == "sorted": want = py_ans(lambda: sorted(ks))
    elif op == "put": want = py_ans(lambda: (operator.setitem(vv := copy.deepcopy(v), k, d), vv)[1])
    elif op == "append": want = py_ans(lambda: (vv := copy.deepcopy(v), vv[k].append(d), vv)[2])
    else: raise AssertionError("op without an answer: " + op)
    return q, want
Q = []
for _ in range(N):
    Q.append(py_q())
    v = val(); s = json.dumps(v, ensure_ascii=R.random() < .5); Q.append(({"op": "json", "s": s}, [fp(v), json.dumps(v), json.dumps(v, indent=2, sort_keys=True, ensure_ascii=False), str(v)]))
    i = R.randrange(len(s) + 1); b = s[:i] + R.choice([",", "}", "\"", "x", "", "\\"]) + s[i + R.randrange(2):]
    try: w = json.loads(b); want = [fp(w), json.dumps(w), json.dumps(w, indent=2, sort_keys=True, ensure_ascii=False), str(w)]
    except json.JSONDecodeError as e: want = str(e)
    except (ValueError, RecursionError): continue
    if "\\ud" not in b: Q.append(({"op": "json", "s": b}, want))
    x, n = (R.choice([float('nan'), float('inf'), -float('inf')]) if R.random() < .05 else a_float()), R.randrange(7)
    if not 1e15 <= abs(x) < float('inf'): Q.append(({"op": "fixed", "x": x, "n": n}, [f"{x:.{n}f}", round(x, n)]))
    s = ET.tostring(el(), encoding="unicode"); Q.append(({"op": "xml", "s": s}, xml_answer(s)))
    i = R.randrange(len(s)); s = s[:i] + s[i + 1:]; Q.append(({"op": "xml", "s": s}, xml_answer(s)))
    b = bytearray(txt().encode() + R.choice([b"", b"\r\n", "\u20ac\U0001f5fa\ud7ff".encode()]))
    if b and R.random() < .8: i = R.randrange(len(b)); b[i:i + R.randrange(3)] = R.randbytes(R.randrange(2))
    Q.append(({"op": "decode", "b": list(b)}, decoded(bytes(b))))
    s = broken()
    if ("encoding" not in s or "'utf-8'" in s) and s.count("<!DOCTYPE") == s.count("<!DOCTYPE html>"): Q.append(({"op": "fault", "s": s}, fault(s)))
    roll = R.random()
    s = ""
    if roll < .45: s = "".join(R.choice("0123456789_.eE+- ") for _ in range(R.randrange(8)))
    elif roll < .65: s = repr(num())
    else: s = float_word()
    Q.append(({"op": "number", "s": s}, [attempt(int, s), attempt(float, s)]))
    us = R.randrange(-10**15, 4 * 10**15) * R.choice([1, 1, 10**6 // 10**6]); Q.append(({"op": "iso", "x": us * 1000}, (datetime.datetime(1970, 1, 1) + datetime.timedelta(microseconds=us)).isoformat()))
# Every sign and zero pair for division, once per run: huge ints and floats, both divisor types.
INT_DIVISORS = [0, 1, -1, 2, -3, 2**63, -2**63, 10**19, -10**19, 10**400, -10**400, True, False]
FLOAT_DIVISORS = [0.0, -0.0, 1.0, -1.0, 2.5, 1e-320, 1e308, float("inf"), -float("inf"), float("nan")]
DIV_VALUES = [0, 1, -1, 10, -10, 2**53 + 1, 10**309, -10**309, 10**400, -10**400, 2**1024 - 2**970, -(2**1024 - 2**970), 2**1024 - 2**970 - 1, True, False,
              0.0, -0.0, 1.0, -1.0, 1e308, -1e308, float("inf"), -float("inf"), float("nan")]
DIV_OTHER = ["a", None, [1], {"k": 1}, ""]
for v in DIV_VALUES:
    for b in INT_DIVISORS:
        bump("div.edge")
        Q.append(({"op": "py", "do": "div_int", "v": v, "w": None, "k": "a", "i": 0, "d": None, "b": b, "x": 1.0, "ks": []}, py_ans(lambda v=v, b=b: py_div(v, b, "int"))))
    for x in FLOAT_DIVISORS:
        bump("div.edge")
        Q.append(({"op": "py", "do": "div_float", "v": v, "w": None, "k": "a", "i": 0, "d": None, "b": 1, "x": x, "ks": []}, py_ans(lambda v=v, x=x: py_div(v, x, "float"))))
    # A float-written divisor that is an int at runtime, and divisors that aren't numbers at all, for both ops.
    for b in (1, -2, 10**400, -(10**400), True, False):
        bump("div.edge")
        Q.append(({"op": "py", "do": "div_float", "v": v, "w": None, "k": "a", "i": 0, "d": None, "b": 1, "x": b, "ks": []}, py_ans(lambda v=v, b=b: py_div(v, b, "float"))))
    for x in (2.5, -0.5, 0.0, -0.0):
        bump("div.edge")
        Q.append(({"op": "py", "do": "div_int", "v": v, "w": None, "k": "a", "i": 0, "d": None, "b": x, "x": 1.0, "ks": []}, py_ans(lambda v=v, x=x: py_div(v, x, "int"))))
    for o in DIV_OTHER:
        bump("div.edge")
        Q.append(({"op": "py", "do": "div_int", "v": v, "w": None, "k": "a", "i": 0, "d": None, "b": o, "x": 1.0, "ks": []}, py_ans(lambda v=v, o=o: py_div(v, o, "int"))))
        Q.append(({"op": "py", "do": "div_float", "v": v, "w": None, "k": "a", "i": 0, "d": None, "b": 1, "x": o, "ks": []}, py_ans(lambda v=v, o=o: py_div(v, o, "float"))))
# Float words with İ and ASCII case variants, every run: float(), parse_float and int() of them.
for w in FLOAT_WORDS:
    bump("float.words")
    Q.append(({"op": "number", "s": w}, [attempt(int, w), attempt(float, w)]))
    Q.append(({"op": "py", "do": "float", "v": w, "w": None, "k": "a", "i": 0, "d": None, "b": 1, "x": 1.0, "ks": []}, py_ans(lambda w=w: float(w))))
    Q.append(({"op": "py", "do": "int", "v": w, "w": None, "k": "a", "i": 0, "d": None, "b": 1, "x": 1.0, "ks": []}, py_ans(lambda w=w: int(w))))
REQUIRED = (["num.small_int", "num.big_int", "num.round", "num.uniform", "num.float_int", "num.bits", "num.huge_int",
    "value.special_float", "value.text", "value.float_text", "value.none", "value.bool", "value.list", "value.dict",
    "keys.mixed", "keys.mixed_types", "keys.equal_distinguishable", "div.big_divisor", "div.edge", "nth.negative", "nth.nonnegative", "float.words"] + ["op." + op for op in OPS])
dead = [k for k in REQUIRED if COUNTS.get(k, 0) == 0]
print("branches: " + ", ".join(f"{k}={COUNTS.get(k, 0)}" for k in REQUIRED))
if dead: sys.exit("generator branches never taken: " + ", ".join(dead))
p = subprocess.run([sys.argv[1]], input="".join(json.dumps(q) + "\n" for q, _ in Q).encode(), capture_output=True)
out = p.stdout.decode().split("\n")[:-1]; bad = {}
if len(out) != len(Q): sys.exit(f"answers {len(out)} of {len(Q)}; {p.stderr.decode()[-400:]}")
for (q, want), got in zip(Q, out):
    if repr(json.loads(got)) != repr(want): bad.setdefault(q["op"], []).append((q, want, json.loads(got)))
for op, l in bad.items():
    print(op, len(l), "differences")
    for q, w, g in l[:3]: print("  in  ", repr(q)[:700], "\n  py  ", repr(w)[:700], "\n  blood", repr(g)[:700])
print(f"{len(Q) - sum(map(len, bad.values()))}/{len(Q)} identical"); sys.exit(bool(bad))
