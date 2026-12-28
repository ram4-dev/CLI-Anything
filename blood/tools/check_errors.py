#!/usr/bin/env python3
"""Compares kit's Python exception hierarchy and Naming.label with CPython 3.12.
  tools/py.sh python tools/check_errors.py [dist/kitcheck]
For every class the kit names, asks tools/kitcheck (`parent`, `label`) and compares the parent chain against the
real __mro__ of the CPython class, and Naming.label against what Python's except branches do with renames/keep
(including subclasses: JSONDecodeError and UnicodeDecodeError under ValueError, FileNotFoundError and friends
under OSError). Prints one summary line and exits 1 on any difference."""
import builtins, json, pathlib, subprocess, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from py_iso import ensure; ensure()

import json as _json, subprocess as _subprocess, xml.etree.ElementTree as ET
from defusedxml import common as _defused
import requests.exceptions as _requests
ROOT = pathlib.Path(__file__).resolve().parent.parent
KITCHECK = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist" / "kitcheck"

CLASSES = {}
for _n in dir(builtins):
    _c = getattr(builtins, _n)
    if _n in ("EnvironmentError", "IOError", "ExceptionGroup"): continue  # aliases; ExceptionGroup has two bases
    if isinstance(_c, type) and issubclass(_c, BaseException): CLASSES[_n] = _c
CLASSES.update({
    "JSONDecodeError": _json.JSONDecodeError, "TimeoutExpired": _subprocess.TimeoutExpired,
    "CalledProcessError": _subprocess.CalledProcessError, "SubprocessError": _subprocess.SubprocessError,
    "ParseError": ET.ParseError, "DefusedXmlException": _defused.DefusedXmlException, "EntitiesForbidden": _defused.EntitiesForbidden,
    "DTDForbidden": _defused.DTDForbidden, "ExternalReferenceForbidden": _defused.ExternalReferenceForbidden,
    "NotSupportedError": _defused.NotSupportedError, "RequestException": _requests.RequestException, "HTTPError": _requests.HTTPError,
})
NAMINGS = [
    ("README example", [("RuntimeError", "runtime_error")], ["ValueError", "IndexError"], False),
    ("ollama, browser", [("RuntimeError", "runtime_error")], [], True),
    ("obsidian", [("RuntimeError", "runtime_error")], [], True),
    ("drawio", [("FileNotFoundError", "file_not_found"), ("FileExistsError", "file_exists")], ["ValueError", "IndexError", "RuntimeError", "EntitiesForbidden"], False),
    ("openscreen", [("FileNotFoundError", "file_not_found"), ("ValueError", "validation"), ("IndexError", "validation"), ("JSONDecodeError", "validation"), ("UnicodeDecodeError", "validation"), ("RuntimeError", "runtime")], [], False),
    ("blender", [("FileNotFoundError", "file_not_found"), ("FileExistsError", "file_exists")], ["ValueError", "IndexError", "RuntimeError", "JSONDecodeError", "UnicodeDecodeError"], False),
    ("OSError and ValueError kept", [], ["OSError", "ValueError"], False),
    ("Exception kept", [], ["Exception"], False),
]
KINDS = sorted(CLASSES) + ["NotAnError"]
qs = []
for k in KINDS: qs.append({"op": "parent", "s": k})
for name, renames, keep, keep_all in NAMINGS:
    for k in KINDS:
        qs.append({"op": "label", "s": k, "renames": [list(p) for p in renames], "keep": keep, "keep_all": keep_all, "unknown": "unexpected"})
p = subprocess.run([str(KITCHECK)], input="".join(json.dumps(q) + "\n" for q in qs).encode(), capture_output=True)
out = p.stdout.decode().split("\n")[:-1]
if len(out) != len(qs): sys.exit(f"answers {len(out)} of {len(qs)}: {p.stderr.decode()[-400:]}")
problems = []; i = 0
for k in KINDS:
    got = json.loads(out[i]); i += 1
    if k in CLASSES:
        cls = CLASSES[k]
        want_chain = [c.__name__ for c in cls.__mro__[1:] if c is not object]
        # walk kit's parent chain
        chain = []
        at = k; seen = set()
        while True:
            # find the answer for at (only KINDS have it; ancestors are KINDS too)
            # ask from a cache collected below
            break
        # collect in second pass below
# Build kit parent map from answers (first len(KINDS) answers)
kit_parent = {}
idx = 0
for k in KINDS:
    kit_parent[k] = json.loads(out[idx]); idx += 1
for k, cls in sorted(CLASSES.items()):
    want_chain = [c.__name__ for c in cls.__mro__[1:] if c is not object]
    chain = []; at = k; guard = 0
    while at in kit_parent and kit_parent[at] is not None and guard < 100:
        at = kit_parent[at]; chain.append(at); guard += 1
    if chain != want_chain:
        problems.append(f"✖ hierarchy {k}: kit {chain}, CPython {want_chain}")
if kit_parent.get("NotAnError") is not None: problems.append("✖ unknown class has a parent")
# Naming.label expectations from CPython's MRO
for name, renames, keep, keep_all in NAMINGS:
    ren = dict(renames)
    for k in KINDS:
        got = json.loads(out[idx]); idx += 1
        mro_names = [k] + ([c.__name__ for c in CLASSES[k].__mro__[1:] if c is not object] if k in CLASSES else [])
        want = None
        for c in mro_names:
            if c in ren: want = [ren[c], True]; break
            if c in keep: want = [k, True]; break
        if want is None: want = [k, True] if keep_all else ["unexpected", False]
        if got != want:
            problems.append(f"✖ label {name} {k}: kit {got}, CPython expects {want}")
if problems:
    print("\n".join(problems[:40])); sys.exit(1)
print(f"errors: {len(CLASSES)} classes' hierarchy and {len(NAMINGS) * len(KINDS)} Naming.label answers match CPython")
