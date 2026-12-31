"""live2d model files: inspect, validate, edit and the rest, on models made in the case folder."""
import atexit, json, pathlib, re, shutil, sys
from html.parser import HTMLParser
from tmpdir import mkdtemp

MASKS = [
    (r"\d{8}_\d{6}_\d{6}\.model3", "<BACKUP>.model3"),
    (r"Generated \d{4}-\d\d-\d\d \d\d:\d\d", "Generated <TIME>"),
    (r"\b\d\d:\d\d:\d\d\b", "<CLOCK>"),
]
BINARY = "head"

WATCH_RUN = r"""import os, select, subprocess, sys, time
out, run = sys.argv[1], sys.argv[2]
env = dict(os.environ); env["PYTHONUNBUFFERED"] = "1"
p = subprocess.Popen([run, "watch", ".", "--interval", "0.05"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
buf = b""; changed = False; valid = False; touched = False; tick = 0; start = time.time()
fd = p.stdout.fileno()
while time.time() - start < 15:
    r, _, _ = select.select([fd], [], [], 0.02)
    if r:
        data = os.read(fd, 4096)
        if not data: break
        buf += data
        if b"Interval:" in buf: touched = True
        if b"Changed:" in buf: changed = True
        if b"Valid" in buf or b"\xe2\x9d\x8c" in buf: valid = True
    if touched and not (changed and valid):
        tick += 1
        os.utime("m.model3.json", ns=(1000000000 + tick * 1000000000, 1000000000 + tick * 1000000000))
    if changed and valid: break
p.terminate()
try: p.wait(timeout=5)
except subprocess.TimeoutExpired: p.kill(); p.wait()
err = p.stderr.read()
open(out, "wb").write(b"rc=%d\n" % p.returncode + buf + b"\n--err--\n" + err)
sys.exit(0 if changed and valid else 1)
"""

BIN = pathlib.Path(mkdtemp("live2d-run-")); atexit.register(shutil.rmtree, BIN, True)
BLOOD = pathlib.Path(__file__).resolve().parents[2] / "dist" / "cli-anything-live2d"
RUN = BIN / "run-live2d"
RUN.write_text("""#!/bin/sh
if [ -n "$PYTHONPATH" ]; then
  exec "__PY__" -c "import sys; sys.argv[0]='cli-anything-live2d'; from cli_anything.live2d.live2d_cli import main; main()" "$@"
else
  exec "__BLOOD__" "$@"
fi
""".replace("__PY__", sys.executable).replace("__BLOOD__", str(BLOOD)))
RUN.chmod(0o755)
PTY_RUN = r"""import os, pty, select, subprocess, sys
out, run = sys.argv[1], sys.argv[2]
answer = open("answer.txt", "rb").read()
master, slave = pty.openpty()
p = subprocess.Popen([run, *sys.argv[3:]], stdin=slave, stdout=slave, stderr=subprocess.PIPE, close_fds=True)
os.close(slave)
chunks = []; sent = False
while True:
    r, _, _ = select.select([master], [], [], 5)
    if not r: break
    try: data = os.read(master, 4096)
    except OSError: data = b""
    if not data: break
    chunks.append(data)
    if not sent and b"Are you sure? [y/N]:" in b"".join(chunks):
        os.write(master, answer); sent = True
err = p.stderr.read(); rc = p.wait()
open(out, "wb").write(b"rc=%d\n" % rc + b"".join(chunks) + b"\n--err--\n" + err)
"""

ZIPCHECK = """import hashlib, sys, zipfile
out = []
for path in sys.argv[2:]:
    with zipfile.ZipFile(path) as z:
        out.append("== " + path)
        for info in z.infolist():
            data = z.read(info.filename)
            out.append("%s method=%d crc=%08x size=%d sha256=%s" % (info.filename, info.compress_type, info.CRC, len(data), hashlib.sha256(data).hexdigest()))
open(sys.argv[1], "w").write("\\n".join(out) + "\\n")
"""

HTMLEVIL = {
    "Version": "v<&>\"'",
    "FileReferences": {
        "Moc": "moc<&>\"'",
        "Textures": ["t<&>\"'.png", "javascript:alert(1)", "missing\"><p>&'"],
        "Physics": "ph<script>x</script>&\"'",
        "Pose": "po<&>\"'",
        "Expressions": [{"Name": "e<script>alert(1)</script>&\"'", "File": "ex<&>\"'.exp3.json"}],
        "Motions": {"g<script>alert(1)</script>&\"'": [{"File": "mo<&>\"'.motion3.json", "FadeInTime": "fi<&>\"'", "FadeOutTime": "fo<&>\"'"}]},
    },
}
HTMLGOOD = {
    "Version": "3",
    "FileReferences": {
        "Moc": "g.moc3",
        "Textures": ["textures/a.png", "textures/b.png", "textures/missing.png"],
        "Physics": "g.physics3.json",
        "Pose": "g.pose3.json",
        "Expressions": [{"Name": "happy", "File": "expressions/g.exp3.json"}],
        "Motions": {"Idle": [{"File": "motions/g.motion3.json", "FadeInTime": 0.5, "FadeOutTime": 0.5}]},
    },
}
HTMLNORM = """import re, sys
for path in sys.argv[1:]:
    text = open(path, encoding="utf-8").read()
    text = re.sub(r"Generated \\d{4}-\\d\\d-\\d\\d \\d\\d:\\d\\d", "Generated DATE", text)
    open(path, "w", encoding="utf-8").write(text)
"""
EVIL_TEXT = ["evil<&>\"'", "v<&>\"'", "moc<&>\"'", "ph<script>x</script>&\"'", "po<&>\"'",
             "t<&>\"'.png", "javascript:alert(1)", "missing\"><p>&'",
             "e<script>alert(1)</script>&\"'", "ex<&>\"'.exp3.json",
             "g<script>alert(1)</script>&\"'", "mo<&>\"'.motion3.json", "fi<&>\"'", "fo<&>\"'"]
HTML_ALLOWED = {"html": {"lang"}, "meta": {"charset", "name", "content"}, "div": {"class"}, "span": {"class"},
                "img": {"src", "alt"}, "p": {"style"}}

class _HTMLScan(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags = []; self.data = []; self.attrs = []
    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, tuple(sorted(k for k, _ in attrs))))
        self.attrs.extend((tag, k, v or "") for k, v in attrs)
    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
    def handle_data(self, data):
        self.data.append(data)

def html_scan(text):
    scan = _HTMLScan(); scan.feed(text); scan.close(); return scan

MODEL = {
    "Version": 3,
    "FileReferences": {
        "Moc": "m.moc3",
        "Textures": ["textures/a.png", "textures/b.png"],
        "Physics": "m.physics3.json",
        "Pose": "",
        "UserData": "",
        "DisplayInfo": "",
        "Expressions": [{"Name": "happy", "File": "expressions/happy.exp3.json"}],
        "Motions": {
            "Idle": [{"File": "motions/idle.motion3.json", "FadeInTime": 0.5, "FadeOutTime": 0.5}],
            "TapBody": [{"File": "motions/tap.motion3.json", "FadeInTime": 0.2, "FadeOutTime": 0.3, "Sound": "sounds/tap.wav"}],
        },
    },
    "Groups": [
        {"Target": "Parameter", "Name": "EyeBlink", "Ids": "ParamEyeLOpen,ParamEyeROpen"},
        {"Target": "Parameter", "Name": "LipSync", "Ids": "ParamMouthOpenY"},
    ],
}
MOTION = {
    "Version": 3,
    "Meta": {"Duration": 2.0, "Fps": 30.0, "Loop": True, "CurveCount": 3, "TotalSegmentCount": 5, "TotalPointCount": 8},
    "Curves": [
        {"Target": "Parameter", "Id": "ParamAngleX", "Segments": [0.0, 0.0, 0, 1.0, 1.0, 1, 2.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.0]},
        {"Target": "Parameter", "Id": "ParamEyeLOpen", "Segments": [0.0, 1.0, 2, 1.0, 0.0, 3, 2.0, 0.5]},
        {"Target": "Part", "Id": "PartArm", "Segments": [0.0, 1.0]},
    ],
}
EXPR = {"Version": 3, "FadeInTime": 0.5, "FadeOutTime": 0.25, "Parameters": [{"Id": "ParamEyeLOpen", "Value": 1.0}, {"Id": "ParamMouthOpenY", "Value": 0.5}]}

def png(w, h):
    return b"\x89PNG\r\n\x1a\n" + b"\0\0\0\rIHDR" + w.to_bytes(4, "big") + h.to_bytes(4, "big") + b"\0" * 20
def jpg(w, h):
    return b"\xff\xd8\xff\xc0\0\x11\x08" + h.to_bytes(2, "big") + w.to_bytes(2, "big") + b"\0" * 10
def webp_l(w, h):
    bits = (w - 1) | ((h - 1) << 14)
    return b"RIFF\0\0\0\0WEBPVP8L" + bits.to_bytes(4, "little") + b"\0" * 12

PHYSICS = {
    "Version": 3,
    "PhysicsSettings": [
        {
            "Id": "PhysicsSetting1",
            "Input": [{"Target": "Parameter", "Id": "ParamAngleX", "Type": "X", "Reflect": False}],
            "Output": [{"Target": "Parameter", "Id": "ParamHairFront", "Type": "X", "Reflect": True, "Scale": 2.0, "Weight": 1.5}],
            "Vertices": [{"Position": {"X": 0.0, "Y": 0.0}, "Mobility": 1.0, "Delay": 0.5, "Acceleration": 0.3, "Radius": 0.2}],
            "Normalization": {"ParamAngleX": {"Minimum": -30.0, "Default": 0.0, "Maximum": 30.0}},
        },
        {
            "Id": "PhysicsSetting2",
            "Input": [{"Target": "Parameter", "Id": "ParamAngleY", "Type": "Y"}],
            "Output": [{"Target": "Parameter", "Id": "ParamHairFront", "Type": "Y", "Scale": 1.0, "Weight": 1.0}],
            "Vertex": [{"Position": {"X": 1.0, "Y": 2.0}}],
        },
    ],
}

def base():
    return [
        ("write", "m.model3.json", json.dumps(MODEL, indent=2, ensure_ascii=False)),
        ("write", "m.moc3", b"MOC3\x03\x00\x00\x00" + b"\0" * 2048),
        ("write", "m.physics3.json", json.dumps(PHYSICS)),
        ("write", "textures/a.png", png(64, 32)),
        ("write", "textures/b.png", png(32, 64)),
        ("write", "textures/photo.jpg", jpg(100, 50)),
        ("write", "textures/pic.webp", webp_l(20, 10)),
        ("write", "textures/bad.png", b"hola"),
        ("write", "expressions/happy.exp3.json", json.dumps(EXPR)),
        ("write", "motions/idle.motion3.json", json.dumps(MOTION)),
        ("write", "motions/tap.motion3.json", json.dumps(MOTION)),
        ("write", "sounds/tap.wav", b"RIFF\0\0\0\0WAVE"),
        ("write", "extra.png", png(8, 8)),
    ]

both = lambda *a: [list(a), ["--json", *a]]

CASES = [
    ("help", [["--help"], ["--version"], *[[c, "--help"] for c in ("inspect", "validate", "motions", "motion-info", "expressions", "expr-info", "textures", "physics", "moc3", "params", "deps", "compare", "pack", "yoyo-check", "init", "scan", "export", "edit-motion", "add-motion", "rm-motion", "add-expr", "rm-expr", "edit-texture", "edit-model", "undo", "batch", "lint", "diff", "param-edit", "snapshot", "watch", "atlas", "migrate", "find-replace", "orphan", "restore-file", "backup-clean", "manifest", "stats", "gen-motion", "gen-expr", "rename-group", "param-list", "flatten", "runtime-check")]]),
    ("usage", [["nope"], ["inspect"], ["inspect", "missing.model3.json"], ["motions", "m.model3.json", "--group"], ["validate", "m.model3.json", "--min-moc3-size", "x"], ["rm-motion", "m.model3.json", "-g", "Idle", "-i", "0", "--no"]])
    ,
    ("inspect", [*base(), *both("inspect", "m.model3.json"), *both("inspect", "./m.model3.json"), *both("inspect", "textures/a.png")]),
    ("validate", [*base(), *both("validate", "m.model3.json"), *both("validate", "m.model3.json", "--strict"), *both("validate", "m.model3.json", "--strict", "--min-moc3-size", "9999"), *both("validate", "m.model3.json", "--min-moc3-size", "-5"), *both("validate", "m.model3.json", "--verbose")]),
    ("validate missing", [
        ("write", "miss.model3.json", json.dumps({"Version": 3, "FileReferences": {"Moc": "no.moc3", "Textures": ["no.png", ""], "Physics": "no.physics3.json", "Expressions": [{"Name": "x", "File": "no.exp3.json"}], "Motions": {"Idle": [{"File": "no.motion3.json"}]}}})),
        *both("validate", "miss.model3.json"), *both("validate", "miss.model3.json", "--strict"),
        ("write", "empty.model3.json", json.dumps({})),
        *both("validate", "empty.model3.json"), *both("validate", "empty.model3.json", "--strict"),
    ]),
    ("motions and expressions", [*base(), *both("motions", "m.model3.json"), *both("motions", "m.model3.json", "-g", "Idle"), *both("motions", "m.model3.json", "-g", "nope"), *both("motions", "m.model3.json", "-g", ""),
        *both("motion-info", "motions/idle.motion3.json"), *both("expressions", "m.model3.json"), *both("expr-info", "expressions/happy.exp3.json")]),
    ("motion and expression of another shape", [
        ("write", "m2.model3.json", json.dumps({"Version": 3, "FileReferences": {"Motions": {}, "Expressions": []}})),
        ("write", "notarget.motion3.json", json.dumps({"Version": 1, "Meta": {}, "Curves": [{"Id": "ParamX", "Segments": [0.0, 0.0, 9, 2.0, 1.0]}, {"Target": "Model", "Id": "ModelOpacity", "Segments": []}]})),
        ("write", "empty.exp3.json", json.dumps({})),
        *both("motions", "m2.model3.json"), *both("expressions", "m2.model3.json"),
        *both("motion-info", "notarget.motion3.json"), *both("expr-info", "empty.exp3.json"),
    ]),
    ("textures, physics, moc3, params", [*base(),
        ("write", "t.model3.json", json.dumps({"Version": 2, "FileReferences": {"Moc": "m.moc3", "Textures": ["textures/a.png", "textures/photo.jpg", "textures/pic.webp", "textures/bad.png", "textures/none.png", ""], "Physics": "m.physics3.json", "Groups": []}, "Groups": [{"Target": "Parameter", "Name": "EyeBlink", "Ids": "ParamEyeLOpen,ParamEyeROpen"}, {"Target": "Parameter", "Name": "LipSync", "Ids": ["ParamMouthOpenY", "ParamMouthForm"]}, {"Target": "Parameter"}]})),
        *both("textures", "t.model3.json"), *both("physics", "m.physics3.json"), *both("moc3", "m.moc3"), *both("params", "t.model3.json"), *both("params", "m.model3.json"),
        ("write", "bad.moc3", b"hola"), ("write", "short.moc3", b"MO"), ("write", "v.moc3", b"MOC3\x2a\x01\x00\x00"),
        *both("moc3", "bad.moc3"), *both("moc3", "short.moc3"), *both("moc3", "v.moc3"),
        ("write", "e.model3.json", json.dumps({"FileReferences": {"Moc": "m.moc3", "Textures": []}})),
        *both("textures", "e.model3.json"), *both("params", "e.model3.json"),
    ]),
    ("folder scan and stats", [*base(),
        ("write", "models/uno.model3.json", json.dumps(MODEL)),
        ("write", "models/d.moc3", b"MOC3\x03\x00\x00\x00" + b"\0" * 10),
        ("write", "models/textures/a.png", png(16, 16)), ("write", "models/textures/b.png", png(16, 16)),
        ("write", "models/m.physics3.json", json.dumps(PHYSICS)),
        ("write", "models/expressions/happy.exp3.json", json.dumps(EXPR)),
        ("write", "models/motions/idle.motion3.json", json.dumps(MOTION)), ("write", "models/motions/tap.motion3.json", json.dumps(MOTION)),
        ("write", "models/sub/dos.model3.json", json.dumps({"Version": 3, "FileReferences": {"Moc": "d.moc3", "Textures": ["textures/a.png"]}, "Groups": []})),
        ("write", "models/roto.model3.json", "{"),
        ("write", "models/a-b/x.model3.json", json.dumps({"FileReferences": {"Moc": "d.moc3"}})),
        ("write", "models/a/x.model3.json", json.dumps({"FileReferences": {}})),
        *both("scan", "models"), *both("scan", "models", "--validate"), *both("scan", "models", "-v"),
        *both("stats", "models"),
        *both("atlas", "m.model3.json"), *both("atlas", "m.model3.json", "--merge"), *both("atlas", "m.model3.json", "--split"), ["atlas", "m.model3.json", "--merge", "--split", "--max-size", "40"],
        *both("scan", "nope"), *both("scan", "m.model3.json"), *both("stats", "nope"),
    ]),
    ("deps and param list", [*base(),
        *both("deps", "m.model3.json"), *both("param-list", "m.model3.json"),
        ("write", "dep.model3.json", json.dumps({"FileReferences": {"Motions": {"Idle": [{"File": "motions/idle.motion3.json"}, {"File": "motions/none.motion3.json"}], "Tap": [{"File": "motions/tap.motion3.json"}]}, "Expressions": [{"Name": "happy", "File": "expressions/happy.exp3.json"}, {"Name": "roto", "File": "expressions/roto.exp3.json"}]}})),
        ("write", "expressions/roto.exp3.json", "{"),
        *both("deps", "dep.model3.json"), *both("param-list", "dep.model3.json"),
        ("write", "nodeps.model3.json", json.dumps({"FileReferences": {}})),
        *both("deps", "nodeps.model3.json"), *both("param-list", "nodeps.model3.json"),
    ]),
    ("compare and diff", [*base(),
        ("write", "a.model3.json", json.dumps({"Version": 1, "FileReferences": {"Moc": "m.moc3", "Textures": ["textures/a.png"], "Physics": "m.physics3.json", "Expressions": [{"Name": "happy", "File": "expressions/a.exp3.json"}], "Motions": {"Idle": [{"File": "motions/idle.motion3.json", "FadeInTime": 0.5, "FadeOutTime": 0.5}], "Tap": [{"File": "motions/tap.motion3.json"}]}}, "Groups": [{"Target": "Parameter", "Name": "G", "Ids": "1,2"}]})),
        ("write", "b.model3.json", json.dumps({"Version": 3, "FileReferences": {"Moc": "m2.moc3", "Textures": ["textures/a.png", "textures/b.png"], "Expressions": [{"Name": "happy", "File": "expressions/b.exp3.json"}], "Motions": {"Idle": [{"File": "motions/idle.motion3.json", "FadeInTime": 0.9, "FadeOutTime": 0.5}, {"File": "motions/new.motion3.json"}], "Wave": [{"File": "motions/wave.motion3.json"}]}}, "Groups": [{"Target": "Parameter", "Name": "G", "Ids": "1,3"}]})),
        ("write", "c.model3.json", json.dumps({"Version": 3, "FileReferences": {"Moc": "m.moc3", "Textures": ["textures/a.png"], "Physics": "m.physics3.json", "Expressions": [{"Name": "happy", "File": "expressions/a.exp3.json"}], "Motions": {"Idle": [{"File": "motions/idle.motion3.json", "FadeInTime": 0.5, "FadeOutTime": 0.5}], "Tap": [{"File": "motions/tap.motion3.json"}]}}, "Groups": [{"Target": "Parameter", "Name": "G", "Ids": "1,2"}]})),
        *both("compare", "a.model3.json", "c.model3.json"), *both("compare", "a.model3.json", "b.model3.json"), *both("compare", "b.model3.json", "a.model3.json"),
        *both("diff", "a.model3.json", "c.model3.json"), *both("diff", "a.model3.json", "b.model3.json"), *both("diff", "b.model3.json", "a.model3.json"),
    ]),
    ("lint", [*base(),
        *both("lint", "m.model3.json"), *both("lint", "m.model3.json", "--level", "error"), *both("lint", "m.model3.json", "--level", "info"),
        ("write", "bad name.model3.json", json.dumps({"FileReferences": {"Moc": "no.moc3", "Textures": ["no.png", "textures/photo.jpg", "textures/pic.webp"], "Expressions": [{"Name": "dup", "File": "no1.exp3.json"}, {"Name": "dup", "File": "no2.exp3.json"}], "Motions": {"run": [{"File": "no.motion3.json", "FadeInTime": -1.0, "FadeOutTime": 3.0}, {"File": "motions/idle.motion3.json", "FadeInTime": 2.5, "FadeOutTime": -0.5}]}}})),
        *both("lint", "bad name.model3.json"), *both("lint", "bad name.model3.json", "--level", "info"),
        ("write", "zero.motion3.json", json.dumps({"Version": 3, "Meta": {"Duration": 0, "Fps": 10}, "Curves": []})),
        ("write", "z.model3.json", json.dumps({"FileReferences": {"Moc": "m.moc3", "Textures": ["textures/a.png"], "Motions": {"Idle": [{"File": "zero.motion3.json", "FadeInTime": 0, "FadeOutTime": 0}]}, "Expressions": [{"Name": "x", "File": "expressions/happy.exp3.json"}]}})),
        *both("lint", "z.model3.json"),
    ]),
    ("orphan and param-list", [*base(),
        *both("orphan", "m.model3.json"),
        ("write", "referenced.model3.json", json.dumps({"FileReferences": {"Moc": "m.moc3", "Textures": ["textures/a.png"], "Motions": {"Idle": [{"File": "motions/idle.motion3.json"}]}, "Expressions": [{"Name": "happy", "File": "expressions/happy.exp3.json"}]}})),
        *both("orphan", "referenced.model3.json"),
        ("write", ".live2d-backups/m.model3/20240101_000000_000000.model3.json", "{}"),
        *both("orphan", "referenced.model3.json"),
        ("write", "sub/uno.model3.json", json.dumps({"FileReferences": {"Moc": "m.moc3"}})),
        ("write", "small.moc3", b"MOC3\x03\x00\x00\x00"),
        *both("orphan", "sub/uno.model3.json"),
    ]),
    ("runtime check", [*base(),
        *both("runtime-check", "m.model3.json"), *both("runtime-check", "m.model3.json", "--target", "web-sdk"), *both("runtime-check", "m.model3.json", "--target", "cubism-viewer"), *both("runtime-check", "m.model3.json", "--target", "yoyo"),
        ("write", "rt.model3.json", json.dumps({"FileReferences": {"Moc": "small.moc3", "Textures": ["no.png", "textures/a.png"]}})),
        ("write", "small.moc3", b"MOC3\x03\x00\x00\x00"),
        *both("runtime-check", "rt.model3.json"), *both("runtime-check", "rt.model3.json", "--target", "web-sdk"), *both("runtime-check", "rt.model3.json", "--target", "cubism-viewer"), *both("runtime-check", "rt.model3.json", "--target", "yoyo"),
        ("write", "rt2.model3.json", json.dumps({"FileReferences": {"Moc": "m.moc3", "Textures": ["textures/a.png"], "Motions": {"Idle": [{"File": "motions/idle.motion3.json", "FadeInTime": 1.5, "FadeOutTime": 0.2}]}, "Expressions": []}})),
        *both("runtime-check", "rt2.model3.json"), *both("runtime-check", "rt2.model3.json", "--target", "yoyo"),
    ]),
    ("yoyo check", [*base(),
        *both("yoyo-check", "m.model3.json"), *both("yoyo-check", "m.model3.json", "--require-motion", "Idle"), *both("yoyo-check", "m.model3.json", "--require-motion", "Idle", "--require-motion", "Wave"), *both("yoyo-check", "m.model3.json", "--require-motion", "  IDLE "),
        ("write", "small.moc3", b"MOC3\x03\x00\x00\x00"),
        ("write", "y.model3.json", json.dumps({"FileReferences": {"Moc": "small.moc3", "Textures": []}})),
        ("write", "y2.model3.json", json.dumps({"FileReferences": {"Moc": "m.moc3", "Textures": ["textures/a.png"], "Expressions": [{"Name": "h", "File": "expressions/happy.exp3.json"}]}})),
        *both("yoyo-check", "y.model3.json"), *both("yoyo-check", "y2.model3.json"), *both("yoyo-check", "y2.model3.json", "--require-motion", ""),
    ]),
    ("edit motion and expression", [*base(),
        ["edit-motion", "m.model3.json", "-g", "Idle", "-i", "0", "--fade-in", "1.5", "--fade-out", "0.25", "--file", "motions/other.motion3.json"],
        ["--json", "edit-motion", "m.model3.json", "-g", "Idle", "-i", "0", "--fade-in", "1.5"],
        ["edit-motion", "m.model3.json", "-g", "Idle", "-i", "0"],
        ["edit-motion", "m.model3.json", "-g", "nope", "-i", "0", "--fade-in", "1"],
        ["edit-motion", "m.model3.json", "-g", "Idle", "-i", "5", "--fade-in", "1"],
        ["edit-motion", "m.model3.json", "-g", "Idle", "-i", "-1", "--fade-in", "1"],
        ["add-motion", "m.model3.json", "-g", "Idle", "-i", "0"] if False else ["add-motion", "m.model3.json", "-g", "Wave", "--file", "motions/wave.motion3.json", "--fade-in", "0.1", "--fade-out", "2"],
        ["--json", "add-motion", "m.model3.json", "-g", "Idle", "--file", "motions/x.motion3.json"],
        ["rm-motion", "m.model3.json", "-g", "Idle", "-i", "0", "--yes"],
        ("stdin", "n\n"), ["rm-motion", "m.model3.json", "-g", "Idle", "-i", "0"],
        ("stdin", "y\n"), ["rm-motion", "m.model3.json", "-g", "Idle", "-i", "0"], ("stdin", None),
        ["rm-motion", "m.model3.json", "-g", "nope", "-i", "0", "--yes"],
        ["rm-motion", "m.model3.json", "-g", "Idle", "-i", "9", "--yes"],
        ["add-expr", "m.model3.json", "-n", "sad", "-f", "expressions/sad.exp3.json"],
        ["add-expr", "m.model3.json", "-n", "sad", "-f", "x"],
        ("stdin", "yes\n"), ["rm-expr", "m.model3.json", "-n", "sad"], ("stdin", None),
        ["--json", "rm-expr", "m.model3.json", "-n", "happy", "--yes"],
        ["rm-expr", "m.model3.json", "-n", "nope", "--yes"],
        ["edit-texture", "m.model3.json", "-i", "0", "--path", "textures/other.png"],
        ["edit-texture", "m.model3.json", "-i", "5", "--path", "x"],
        ["edit-texture", "m.model3.json", "-i", "-1", "--path", "x"],
        ["edit-model", "m.model3.json", "--moc3", "new.moc3", "--pose", "p.pose3.json", "--userdata", ""],
        ["edit-model", "m.model3.json"],
        ["undo", "--list", "m.model3.json"], ["--json", "undo", "--list", "m.model3.json"],
        ["undo", "m.model3.json"], ["undo", "m.model3.json", "--backup", "nope.model3.json"],
        ["restore-file", "m.model3.json", "--file", "m.model3.json", "--backup", "nope.model3.json"],
        ["restore-file", "m.model3.json", "--file", "otra.png"],
        ["restore-file", "m.model3.json", "--file", "m.model3.json"],
        ["undo", "no.model3.json", "--list"],
    ]),
    ("edit errors leave backups", [*base(),
        ("write", "roto.model3.json", "{"),
        ["edit-model", "roto.model3.json", "--moc3", "x"],
        ["add-expr", "roto.model3.json", "-n", "a", "-f", "b"],
        ["find-replace", "roto.model3.json", "-f", "a", "-r", "b"],
        ["param-edit", "expressions/happy.exp3.json", "-p", "ParamEyeLOpen", "-v", "0.5", "--fade-in", "0.1", "--fade-out", "0.2"],
        ["param-edit", "expressions/happy.exp3.json", "-p", "ParamNew", "-v", "-1.5"],
        ["param-edit", "expressions/none.exp3.json", "-p", "x", "-v", "1"],
        ("write", "bad.exp3.json", "{"),
        ["param-edit", "bad.exp3.json", "-p", "x", "-v", "1"],
        ["param-edit", "expressions/happy.exp3.json", "-p", "ParamEyeLOpen", "-v", "x"],
    ]),
    ("batch", [*base(),
        ("write", "models/uno.model3.json", json.dumps(MODEL)),
        ("write", "models/d.moc3", b"MOC3\x03\x00\x00\x00" + b"\0" * 10),
        ("write", "models/textures/a.png", png(16, 16)), ("write", "models/textures/b.png", png(16, 16)),
        ("write", "models/m.physics3.json", json.dumps(PHYSICS)),
        ("write", "models/expressions/happy.exp3.json", json.dumps(EXPR)),
        ("write", "models/motions/idle.motion3.json", json.dumps(MOTION)), ("write", "models/motions/tap.motion3.json", json.dumps(MOTION)),
        ["batch", "models"],
        ["batch", "models", "--dry-run"],
        ["batch", "models", "--set-fade-in", "1.25", "--set-fade-out", "0.75"],
        ["batch", "models", "--add-motion-group", "Wave", "--add-motion-file", "motions/wave.motion3.json", "--add-expr-name", "happy", "--add-expr-file", "x", "--add-expr-name", "y"],
        ["batch", "models", "--add-motion-group", "Wave", "--add-motion-file", "motions/wave.motion3.json", "--add-expr-name", "sad", "--add-expr-file", "expressions/sad.exp3.json", "--set-moc3", "other.moc3"],
        ["batch", "models", "--set-fade-in", "0.2", "--dry-run"],
        ["batch", "models", "--set-fade-in", "0.2"],
        ["batch", "nope", "--set-fade-in", "1"],
        ("write", "vacio/readme.txt", "x"),
        ["batch", "vacio", "--set-fade-in", "1"],
    ]),
    ("migrate, find-replace, rename-group", [*base(),
        ("write", "old.model3.json", json.dumps({"Version": 1, "FileReferences": {"Moc": "moc/moc.moc3", "Textures": ["tex/a.png", "tex/b.png"], "Physics": "phys/phys.json", "Motions": {"Idle": [{"File": "mot/idle.motion3.json", "FadeInTime": 0.5, "FadeOutTime": 0.5}]}, "Expressions": [{"Name": "happy", "File": "exp/happy.exp3.json"}]}, "Groups": []})),
        ["migrate", "old.model3.json"], ["migrate", "old.model3.json", "--dry-run"], ["migrate", "old.model3.json", "--target-version", "5"],
        ("write", "v2.model3.json", json.dumps({"Version": 2, "FileReferences": {}})),
        ["migrate", "v2.model3.json"], ["migrate", "v2.model3.json", "--target-version", "0"],
        ["migrate", "m.model3.json", "--target-version", "3"],
        ["--json", "migrate", "m.model3.json", "--target-version", "4", "--dry-run"],
        ["find-replace", "m.model3.json", "-f", "textures", "-r", "tex", "--dry-run"],
        ["--json", "find-replace", "m.model3.json", "-f", "textures", "-r", "tex"],
        ["find-replace", "m.model3.json", "-f", "Idle", "-r", "idle"],
        ["find-replace", "m.model3.json", "-f", "zzz", "-r", "q"],
        ["find-replace", "m.model3.json", "-f", "", "-r", "-"],
        ["rename-group", "m.model3.json", "--old", "Idle", "--new", "Reposo"],
        ["rename-group", "m.model3.json", "--old", "nope", "--new", "x"],
        ["rename-group", "m.model3.json", "--old", "Reposo", "--new", "TapBody"],
    ]),
    ("flatten", [*base(),
        ["flatten", "m.model3.json", "-o", "flat", "--dry-run"],
        ["flatten", "m.model3.json", "-o", "flat"],
        ["flatten", "m.model3.json", "-o", "flat2", "--dry-run"],
        ("write", "models/a/uno.model3.json", json.dumps({"FileReferences": {"Moc": "shared.moc3", "Textures": ["one.png"]}})),
        ("write", "models/b/dos.model3.json", json.dumps({"FileReferences": {"Moc": "shared.moc3", "Textures": ["two.png"]}})),
        ("write", "models/a/shared.moc3", b"MOC3\x03\x00\x00\x00"), ("write", "models/a/one.png", png(4, 4)),
        ("write", "models/b/shared.moc3", b"MOC3\x03\x00\x00\x00"), ("write", "models/b/two.png", png(4, 4)),
        ["flatten", "models/a/uno.model3.json", "-o", "coll"],
        ("write", "c/x.model3.json", json.dumps({"FileReferences": {"Moc": "m.moc3", "Textures": ["a/p.png"]}})),
        ("write", "c/a/p.png", png(4, 4)), ("write", "c/b/p.png", png(4, 4)), ("write", "c/m.moc3", b"MOC3\x03\x00\x00\x00"),
        ["flatten", "c/x.model3.json", "-o", "coll2"],
        ("write", "c/y.model3.json", json.dumps({"FileReferences": {"Moc": "m.moc3", "Textures": ["a/p.png", "b/p.png"]}})),
        ["flatten", "c/y.model3.json", "-o", "coll3"],
        ["--json", "flatten", "m.model3.json", "-o", "flat3"],
    ]),
    ("init and generators", [
        ["init", "mi"],
        ("sh", f'"{sys.executable}" -c "import hashlib,pathlib; print(hashlib.sha256(pathlib.Path(\'mi/mi.moc3\').read_bytes()).hexdigest())" > moc3.txt'),
        ["init", "otro", "-d", "base"],
        ["--json", "init", "tres", "-d", "base"],
        ["init", "cuatro", "-d", "base/sub"],
        ["gen-motion", "idle"],
        ["--json", "gen-motion", "walk", "-d", "1.5", "--fps", "60", "-o", "out/w.motion3.json"] if False else ["gen-motion", "walk", "-d", "1.5", "--fps", "60", "-o", "w.motion3.json"],
        ["gen-motion", "loop", "--loop", "-o", "l.motion3.json"],
        ["gen-expr", "sonrisa"],
        ["gen-expr", "ojo", "--fade-in", "0.1", "--fade-out", "1.25", "-o", "ojo.exp3.json"],
        ("write", "blocked", "x"),
        ["gen-motion", "x", "-o", "blocked/x.motion3.json"],
        ["init", "x", "-d", "blocked"],
    ]),
    ("export, manifest, snapshot and pack", [*base(),
        ["export", "m.model3.json"],
        ["--json", "export", "m.model3.json"],
        ["export", "m.model3.json", "--format", "csv"],
        ["export", "m.model3.json", "--format", "csv", "-o", "out.csv"],
        ["manifest", "m.model3.json"],
        ["--json", "manifest", "m.model3.json"],
        ["manifest", "m.model3.json", "-o", "man.json"],
        ["snapshot", "m.model3.json"],
        ["--json", "snapshot", "m.model3.json", "-o", "view.html"],
        ["snapshot", "m.model3.json", "-o", "embed.html", "--embed"],
        ["pack", "m.model3.json"],
        ["--json", "pack", "m.model3.json", "-o", "packed.zip"],
        ["pack", "m.model3.json", "--no-motions", "--no-expressions", "-o", "small.zip"],
        ("write", "zipcheck.py", ZIPCHECK),
        ("sh", f'"{sys.executable}" zipcheck.py zips.txt m.model3.zip packed.zip small.zip'),
    ]),
    ("big integers", [*base(),
        ["validate", "m.model3.json", "--min-moc3-size", "9999999999999999999999999999999999999999"],
        ["--json", "validate", "m.model3.json", "--strict", "--min-moc3-size", "9999999999999999999999999999999999999999"],
        ["validate", "m.model3.json", "--min-moc3-size", "9" * 4300],
        ["validate", "m.model3.json", "--min-moc3-size", "9" * 4301],
        ["edit-motion", "m.model3.json", "-g", "Idle", "-i", "9999999999999999999999999999999999999999", "--fade-in", "1"],
        ["rm-motion", "m.model3.json", "-g", "Idle", "-i", "9999999999999999999999999999999999999999", "--yes"],
        ["edit-texture", "m.model3.json", "-i", "9999999999999999999999999999999999999999", "--path", "x"],
        ["atlas", "m.model3.json", "--split", "--max-size", "9999999999999999999999999999999999999999"],
        ["--json", "migrate", "m.model3.json", "--target-version", "9999999999999999999999999999999999999999", "--dry-run"],
        ["backup-clean", "m.model3.json", "--keep", "9999999999999999999999999999999999999999", "--dry-run"],
        ["--json", "backup-clean", "m.model3.json", "--keep", "-9999999999999999999999999999999999999999", "--dry-run"],
        ("write", ".live2d-backups/m.model3/20240101_000000_000001.model3.json", "{}"),
        ("write", ".live2d-backups/m.model3/20240101_000000_000002.model3.json", "{}"),
        ("write", ".live2d-backups/m.model3/20240101_000000_000003.model3.json", "{}"),
        ["backup-clean", "m.model3.json", "--keep", "-9999999999999999999999999999999999999999", "--dry-run"],
        ["--json", "backup-clean", "m.model3.json", "--keep", "2"],
        ["backup-clean", "m.model3.json", "--keep", "1"],
        ["--json", "backup-clean", "m.model3.json", "--keep", "-1"],
        ["backup-clean", "m.model3.json", "--keep", "0"],
    ]),
    ("outputs refuse existing files", [*base(),
        ("write", "old.csv", "OLD\n"), ("write", "old.html", "OLD\n"), ("write", "old.motion3.json", "OLD\n"),
        ("write", "old.exp3.json", "OLD\n"), ("write", "old.json", "OLD\n"), ("write", "old.zip", "OLD\n"),
        ("write", "flat/m.model3.json", "OLD\n"), ("write", "flat/motions/idle.motion3.json", "OLD\n"),
        ("write", "mi/mi.model3.json", "OLD\n"),
        ["export", "m.model3.json", "-o", "old.csv"],
        ["snapshot", "m.model3.json", "-o", "old.html"],
        ["gen-motion", "x", "-o", "old.motion3.json"],
        ["gen-expr", "x", "-o", "old.exp3.json"],
        ["manifest", "m.model3.json", "-o", "old.json"],
        ["pack", "m.model3.json", "-o", "old.zip"],
        ["flatten", "m.model3.json", "-o", "flat"],
        ["init", "mi"],
    ]),
    ("outputs refuse the input file", [*base(),
        ("sh", "cp m.model3.json e.model3.json; cp m.model3.json s.model3.json; cp m.model3.json p.model3.json; cp m.model3.json f.model3.json; ln -s m.model3.json link.json; mkdir sub; ln -s ../m.model3.json sub/link2.json"),
        ["export", "e.model3.json", "-o", "e.model3.json"],
        ["snapshot", "s.model3.json", "-o", "s.model3.json"],
        ["manifest", "p.model3.json", "-o", "p.model3.json"],
        ["pack", "f.model3.json", "-o", "f.model3.json"],
        ["export", "m.model3.json", "-o", "link.json"],
        ["snapshot", "m.model3.json", "-o", "sub/../m.model3.json"],
        ["export", "m.model3.json", "-o", "sub/link2.json"],
    ]),
    ("read-only files", [*base(),
        ("sh", "cp m.model3.json ro.model3.json; chmod 444 ro.model3.json; echo OLD > roout.csv; chmod 444 roout.csv; mkdir rodir; echo OLD > rodir/ro.csv; chmod 444 rodir/ro.csv; chmod 555 rodir"),
        ["add-expr", "ro.model3.json", "-n", "x", "-f", "y"],
        ["export", "m.model3.json", "-o", "roout.csv"],
        ["export", "m.model3.json", "-o", "rodir/new.csv"],
        ["export", "m.model3.json", "-o", "rodir/ro.csv"],
        ("sh", "chmod 755 rodir"),
    ]),
    ("model symlink", [*base(),
        ("sh", "cp m.model3.json real.model3.json; ln -s real.model3.json sym.model3.json"),
        ["edit-model", "sym.model3.json", "--moc3", "x.moc3"],
    ]),
    ("special outputs", [*base(),
        ["export", "m.model3.json", "-o", "/dev/null"],
        ["export", "m.model3.json", "-o", "/dev/stdout"],
        ["gen-expr", "x", "-o", "/dev/null"],
        ["snapshot", "m.model3.json", "-o", "/dev/null"],
        ["pack", "m.model3.json", "-o", "/dev/null"],
        ("sh", "mkfifo fifo.out; (cat fifo.out > fifo.txt && touch fifo.done) &"),
        ["export", "m.model3.json", "--format", "csv", "-o", "fifo.out"],
        ("sh", "timeout 10 sh -c 'while [ ! -f fifo.done ]; do sleep 0.02; done'"),
    ]),
    ("confirmations in a pty", [*base(),
        ("write", "ptyrun.py", PTY_RUN),
        ("write", "answer.txt", "y\r"),
        ("sh", f'"{sys.executable}" ptyrun.py y.txt "{RUN}" rm-expr m.model3.json -n happy'),
        ("write", "answer.txt", "n\r"),
        ("sh", f'"{sys.executable}" ptyrun.py n.txt "{RUN}" rm-expr m.model3.json -n happy'),
        ("write", "answer.txt", " y \r"),
        ("sh", f'"{sys.executable}" ptyrun.py y2.txt "{RUN}" rm-motion m.model3.json -g Idle -i 0'),
        ("write", "answer.txt", "yes\r"),
        ("sh", f'"{sys.executable}" ptyrun.py yes.txt "{RUN}" --json add-expr m.model3.json -n x -f y'),
    ]),
    ("broken and odd models", [*base(),
        ("write", "empty.json", ""),
        ("write", "cut.json", "{"),
        ("write", "list.json", "[]"),
        ("write", "null.json", "null"),
        ("write", "str.json", '"x"'),
        ("write", "bom.json", bytes([239, 187, 191]) + b"{}"),
        ("write", "badutf.json", bytes([123, 255, 125])),
        ("write", "refnull.json", json.dumps({"FileReferences": None})),
        ("write", "refstr.json", json.dumps({"FileReferences": "x"})),
        ("write", "reflist.json", json.dumps({"FileReferences": []})),
        ("write", "motionslist.json", json.dumps({"FileReferences": {"Motions": []}})),
        ("write", "motionsstr.json", json.dumps({"FileReferences": {"Motions": "ab"}})),
        ("write", "motionbad.json", json.dumps({"FileReferences": {"Motions": {"Idle": [1]}}})),
        ("write", "exprdict.json", json.dumps({"FileReferences": {"Expressions": {"a": 1}}})),
        ("write", "exprnull.json", json.dumps({"FileReferences": {"Expressions": None}})),
        ("write", "metastr.json", json.dumps({"Meta": "x", "Curves": []})),
        ("write", "segsbad.json", json.dumps({"Curves": [{"Segments": 5}]})),
        ("write", "segsstr.json", json.dumps({"Curves": [{"Target": "Parameter", "Id": "P", "Segments": "abcd"}]})),
        ("write", "texstr.json", json.dumps({"FileReferences": {"Textures": 5}})),
        ("write", "textures/short.png", b"\x89PNG\r\n\x1a\n"),
        ("write", "textures/jpg.jpg", bytes([255, 216, 255, 217])),
        ("write", "textures/mal.jpg", b"\xff\xd8\xff\xc0\x00"),
        ("write", "textures/vp8.webp", b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"\x00" * 10 + bytes([0x40, 0x01, 0x2c, 0x01]) + b"\x00" * 10),
        ("write", "zero.moc3", b""),
        ("write", "half.moc3", b"MOC3"),
        ("write", "weird.model3.json", json.dumps({"FileReferences": {"Moc": "zero.moc3", "Textures": ["textures/short.png", "textures/jpg.jpg", "textures/vp8.webp", "textures/mal.jpg", "textures/none.png"]}})),
        ("write", "dir.model3.json/inner.txt", "x"),
        ("write", "docs/good.model3.json", json.dumps({"FileReferences": {"Moc": "nope.moc3"}})),
        ("write", "docs/dir.model3.json/a.txt", "x"),
        *[s for f in ("empty.json", "cut.json", "list.json", "null.json", "str.json", "bom.json", "badutf.json", "refnull.json", "refstr.json", "reflist.json", "motionslist.json", "motionsstr.json", "motionbad.json", "exprdict.json", "exprnull.json", "texstr.json") for s in both("inspect", f)],
        *both("motions", "motionslist.json"), *both("motions", "motionsstr.json"), *both("expressions", "exprnull.json"),
        *both("motion-info", "metastr.json"), *both("motion-info", "segsbad.json"), *both("motion-info", "segsstr.json"),
        *both("validate", "empty.json"), *both("validate", "badutf.json"), *both("validate", "weird.model3.json"), *both("validate", "weird.model3.json", "--strict"),
        *both("textures", "weird.model3.json"), *both("moc3", "zero.moc3"), *both("moc3", "half.moc3"), *both("lint", "weird.model3.json"),
        *both("scan", "docs"), *both("scan", "docs", "--validate"), *both("scan", "."),
    ]),
    ("floats and big numbers", [*base(),
        ["edit-motion", "m.model3.json", "-g", "Idle", "-i", "0", "--fade-in", "nan", "--fade-out", "inf"],
        ["--json", "edit-motion", "m.model3.json", "-g", "Idle", "-i", "0", "--fade-in", "-0.0"],
        ["gen-motion", "nan", "-d", "nan", "--fps", "inf", "-o", "nan.motion3.json"],
        ["gen-expr", "e", "--fade-in", "nan", "--fade-out", "-inf", "-o", "e.exp3.json"],
        ["param-edit", "expressions/happy.exp3.json", "-p", "ParamEyeLOpen", "-v", "nan", "--fade-in", "inf"],
        ["--json", "param-edit", "expressions/happy.exp3.json", "-p", "ParamEyeLOpen", "-v", "1e309"],
        ["atlas", "m.model3.json", "--max-size", "-5", "--split"],
        ("write", "big.model3.json", json.dumps({"Version": 999999999999999999999999999999, "FileReferences": {"Moc": "m.moc3", "Textures": ["textures/a.png"], "Motions": {"Idle": [{"File": "motions/idle.motion3.json", "FadeInTime": 10**400, "FadeOutTime": 0}]}}})),
        *both("inspect", "big.model3.json"), *both("validate", "big.model3.json", "--min-moc3-size", "10" * 50),
        *both("migrate", "big.model3.json", "--target-version", "3"), *both("lint", "big.model3.json"), *both("validate", "big.model3.json", "--strict"),
    ]),
    ("error order", [*base(),
        ["--json", "--version"],
        ["validate", "missing.model3.json", "--min-moc3-size", "x"], ["validate", "missing.model3.json"],
        ["edit-motion", "m.model3.json"], ["rm-motion", "m.model3.json", "-g", "Idle"], ["rm-motion", "m.model3.json", "-i", "x", "-g", "Idle"],
        ["migrate", "m.model3.json", "--target-version", "x"], ["atlas", "m.model3.json", "--max-size", "x"],
        ["--json", "nope"], ["nope", "--json"], ["validate", "--help", "x"],
        ("stdin", "n\n"), ["rm-motion", "m.model3.json", "-g", "nope", "-i", "99"],
        ("stdin", "y\n"), ["rm-motion", "m.model3.json", "-g", "nope", "-i", "99"], ("stdin", None),
    ]),
    ("paths and odd names", [*base(),
        ("sh", "mkdir -p 'dir ñ' sub; cp m.model3.json 'dir ñ/añ 🗺.json'; cp m.moc3 m.physics3.json 'dir ñ/'; cp -r motions expressions textures 'dir ñ/'; ln -s m.model3.json link.json"),
        *both("inspect", "dir ñ/añ 🗺.json"),
        *both("inspect", "dir ñ/../dir ñ/añ 🗺.json"),
        *both("inspect", "./link.json"),
        *both("motions", "dir ñ/añ 🗺.json"),
        ["export", "dir ñ/añ 🗺.json", "--format", "csv", "-o", "salida ñ 🗺.csv"],
        ["--json", "export", "dir ñ/añ 🗺.json", "-o", "sub/../out ñ.json"],
        ["snapshot", "dir ñ/añ 🗺.json", "-o", "vista ñ 🗺.html"],
        ["snapshot", "link.json"],
        ["manifest", "dir ñ/añ 🗺.json", "-o", "man ñ.json"],
        ["pack", "dir ñ/añ 🗺.json", "-o", "pack ñ 🗺.zip"],
        ["stats", "dir ñ"],
    ]),
    ("watch", [*base(),
        ("write", "watchrun.py", WATCH_RUN),
        ("sh", f'"{sys.executable}" watchrun.py watch.txt "{RUN}"'),
        ["watch", "nope"],
        ["watch", "m.model3.json"],
        ["watch", ".", "--interval", "-1"],
        ["watch", ".", "--interval", "nan"],
    ]),
    ("snapshot escapes model text", [
        ("write", "evil<&>\"'.model3.json", json.dumps(HTMLEVIL, ensure_ascii=False)),
        ("write", "t<&>\"'.png", png(8, 8)),
        ("write", "javascript:alert(1)", png(8, 8)),
        ("write", "ex<&>\"'.exp3.json", json.dumps(EXPR)),
        ("write", "mo<&>\"'.motion3.json", json.dumps(MOTION)),
        ("write", "g.model3.json", json.dumps(HTMLGOOD, ensure_ascii=False)),
        ("write", "textures/a.png", png(8, 8)), ("write", "textures/b.png", png(8, 8)),
        ("write", "expressions/g.exp3.json", json.dumps(EXPR)),
        ("write", "motions/g.motion3.json", json.dumps(MOTION)),
        ("write", "htmlnorm.py", HTMLNORM),
        ["snapshot", "evil<&>\"'.model3.json", "-o", "evil.html"],
        ["snapshot", "g.model3.json", "-o", "good.html"],
        ("sh", f'"{sys.executable}" htmlnorm.py evil.html good.html'),
    ]),
    ("restore backup path", [*base(),
        ("write", "outside.model3.json", json.dumps({"Version": 7, "FileReferences": {}})),
        ("write", ".live2d-backups/m.model3/20240101_000000_000000.model3.json", json.dumps({"Version": 8, "FileReferences": {}})),
        ["restore-file", "m.model3.json", "--file", "m.model3.json", "--backup", "20240101_000000_000000.model3.json"],
        ["restore-file", "m.model3.json", "--file", "m.model3.json", "--backup", "../../outside.model3.json"],
        ["undo", "m.model3.json", "--backup", "../../outside.model3.json"],
        ["restore-file", "m.model3.json", "--file", "m.model3.json", "--backup", "/dev/null"],
    ]),
]

IO = {"plain": ["--version"], "json": ["--json", "--version"], "bad": ["nope"]}


def _wf(files, name):
    return files.get("<WORK>/" + name)

def existing_outputs_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    targets = ["old.csv", "old.html", "old.motion3.json", "old.exp3.json", "old.json", "old.zip", "flat/m.model3.json", "mi/mi.model3.json"]
    if len(pl) != len(targets) or len(bl) != len(targets): return False
    def bad(why):
        import sys; sys.stderr.write("DEBUG existing: " + why + "\n"); return False
    if len(pl) != len(targets) or len(bl) != len(targets): return bad("len %d %d" % (len(pl), len(bl)))
    for i, ((pa, pc, po, pe), (ba, bc, bo, be)) in enumerate(zip(pl, bl)):
        if pa != ba: return bad("args %d" % i)
        if pc != 0 or bc != 1 or po == "" or bo != "": return bad("codes %d %r %r %r %r" % (i, pc, bc, po[:20], bo[:20]))
        if not be.startswith("CRASH FileExistsError: Output file already exists: " + targets[i]): return bad("err %d %r" % (i, be[:120]))
    for name in targets:
        if _wf(bf, name) != "OLD\n": return bad("blood file %s %r" % (name, _wf(bf, name)[:40] if isinstance(_wf(bf,name), str) else _wf(bf,name)))
    if "<WORK>/mi/mi.moc3" in bf: return bad("blood moc3 exists")
    if _wf(pf, "old.csv") == "OLD\n" or _wf(pf, "old.html") == "OLD\n" or _wf(pf, "old.json") == "OLD\n": return bad("py old unchanged")
    if "<WORK>/flat/m.moc3" in bf or "<WORK>/flat/m.moc3" not in pf: return bad("flat moc3")
    if "<WORK>/mi/mi.moc3" not in pf: return bad("py moc3 missing")
    return True

def same_input_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 7 or len(bl) != 7: return False
    for i, ((pa, pc, po, pe), (ba, bc, bo, be)) in enumerate(zip(pl, bl)):
        if pa != ba or bo != "" or bc != 1: return False
        if not be.startswith("CRASH FileExistsError: Output file is the same as the input file: "): return False
        if i < 6:
            if pc != 0 or po == "": return False
        else:
            if pc != 1 or po != "" or pe != "Error: Expecting value: line 1 column 1 (char 0)\n": return False
    original = json.dumps(MODEL, indent=2, ensure_ascii=False)
    for name in ("e.model3.json", "s.model3.json", "p.model3.json", "f.model3.json", "m.model3.json"):
        if _wf(bf, name) != original: return False
        if _wf(pf, name) == original: return False
    if bf.get("<WORK>/link.json") != "-> m.model3.json" or bf.get("<WORK>/sub/link2.json") != "-> ../m.model3.json": return False
    return True

def readonly_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 4 or len(bl) != 4: return False
    original = json.dumps(MODEL, indent=2, ensure_ascii=False)
    (pa, pc, po, pe), (ba, bc, bo, be) = pl[0], bl[0]
    if pa != ba or pc != 0 or bc != 1 or bo != "": return False
    if be != "CRASH PermissionError: [Errno 13] Permission denied: '<WORK>/ro.model3.json'\n": return False
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl[1:], bl[1:]):
        if (pa, pc, po, pe) != (ba, bc, bo, be): return False
    if _wf(bf, "ro.model3.json") != original: return False
    if _wf(pf, "ro.model3.json") == original: return False
    if _wf(bf, "roout.csv") != "OLD\n" or _wf(pf, "roout.csv") != "OLD\n": return False
    if _wf(bf, "rodir/ro.csv") != "OLD\n" or _wf(pf, "rodir/ro.csv") != "OLD\n": return False
    return True

def model_symlink_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 1 or len(bl) != 1 or pl != bl: return False
    original = json.dumps(MODEL, indent=2, ensure_ascii=False)
    if _wf(pf, "real.model3.json") != original: return False
    if _wf(bf, "real.model3.json") == original: return False
    if bf.get("<WORK>/sym.model3.json") != "-> real.model3.json": return False
    if json.loads(_wf(pf, "sym.model3.json"))["FileReferences"]["Moc"] != "x.moc3": return False
    if json.loads(_wf(bf, "real.model3.json"))["FileReferences"]["Moc"] != "x.moc3": return False
    return True

ACCEPTED = {
    "outputs refuse existing files": ("Blood refuses to replace an existing file; Python overwrites it", existing_outputs_ok),
    "outputs refuse the input file": ("Blood refuses an output that is an input, directly or through a link; Python overwrites it", same_input_ok),
    "read-only files": ("Blood refuses to save over a read-only model; Python replaces it", readonly_ok),
    "model symlink": ("Blood writes through a model symlink; Python replaces the link with a new file", model_symlink_ok),
}


def backup_path_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 4 or len(bl) != 4: return False
    for i, ((pa, pc, po, pe), (ba, bc, bo, be)) in enumerate(zip(pl, bl)):
        if pa != ba: return False
        if i == 0:
            if (pc, po, pe) != (bc, bo, be): return False
        else:
            if pc != 0 or bc != 1 or bo != "": return False
            if not be.startswith("Error: Backup name must be a file name in the backup folder: "): return False
            if be.splitlines()[0] != "Error: Backup name must be a file name in the backup folder: " + pa[-1]: return False
    if json.loads(_wf(bf, "m.model3.json")).get("Version") != 8: return False
    if _wf(pf, "m.model3.json") != "": return False
    return True

ACCEPTED["restore backup path"] = ("Blood only takes a backup name inside the backup folder", backup_path_ok)

def snapshot_escape_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or pl != bl: return False
    evil_html = bf.get("<WORK>/evil.html"); good_html = bf.get("<WORK>/good.html")
    if not evil_html or not good_html: return False
    evil = html_scan(evil_html); good = html_scan(good_html)
    if evil.tags != good.tags: return False
    for tag, name, value in evil.attrs:
        if name.startswith("on"): return False
        if name not in HTML_ALLOWED.get(tag, set()): return False
        most = value.replace("\t", "").replace("\n", "").replace("\r", "").strip("".join(chr(i) for i in range(33)))
        if tag == "img" and name == "src" and most.lower().startswith("javascript:"): return False
    if any(tag in ("script", "iframe", "object", "embed", "svg", "a") for tag, _ in evil.tags): return False
    text = "\n".join(evil.data)
    if not all(t in text for t in EVIL_TEXT): return False
    if "<WORK>" in evil_html: return False
    return True

ACCEPTED["snapshot escapes model text"] = ("Blood escapes model names, paths and texts in the snapshot HTML and neutralizes javascript: URLs", snapshot_escape_ok)
