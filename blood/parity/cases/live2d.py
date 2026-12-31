"""live2d model files: inspect, validate, edit and the rest, on models made in the case folder."""
import atexit, json, pathlib, re, shutil
from tmpdir import mkdtemp

MASKS = [
    (r"\d{8}_\d{6}_\d{6}\.model3\.json", "<BACKUP>.model3.json"),
    (r"Generated \d{4}-\d\d-\d\d \d\d:\d\d", "Generated <TIME>"),
]
BINARY = "bytes"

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
    ("inspect", [base(), *both("inspect", "m.model3.json"), *both("inspect", "./m.model3.json"), *both("inspect", "textures/a.png")]),
    ("validate", [base(), *both("validate", "m.model3.json"), *both("validate", "m.model3.json", "--strict"), *both("validate", "m.model3.json", "--strict", "--min-moc3-size", "9999"), *both("validate", "m.model3.json", "--min-moc3-size", "-5"), *both("validate", "m.model3.json", "--verbose")]),
    ("validate missing", [
        ("write", "miss.model3.json", json.dumps({"Version": 3, "FileReferences": {"Moc": "no.moc3", "Textures": ["no.png", ""], "Physics": "no.physics3.json", "Expressions": [{"Name": "x", "File": "no.exp3.json"}], "Motions": {"Idle": [{"File": "no.motion3.json"}]}}})),
        *both("validate", "miss.model3.json"), *both("validate", "miss.model3.json", "--strict"),
        ("write", "empty.model3.json", json.dumps({})),
        *both("validate", "empty.model3.json"), *both("validate", "empty.model3.json", "--strict"),
    ]),
    ("motions and expressions", [base(), *both("motions", "m.model3.json"), *both("motions", "m.model3.json", "-g", "Idle"), *both("motions", "m.model3.json", "-g", "nope"), *both("motions", "m.model3.json", "-g", ""),
        *both("motion-info", "motions/idle.motion3.json"), *both("expressions", "m.model3.json"), *both("expr-info", "expressions/happy.exp3.json")]),
    ("motion and expression of another shape", [
        ("write", "m2.model3.json", json.dumps({"Version": 3, "FileReferences": {"Motions": {}, "Expressions": []}})),
        ("write", "notarget.motion3.json", json.dumps({"Version": 1, "Meta": {}, "Curves": [{"Id": "ParamX", "Segments": [0.0, 0.0, 9, 2.0, 1.0]}, {"Target": "Model", "Id": "ModelOpacity", "Segments": []}]})),
        ("write", "empty.exp3.json", json.dumps({})),
        *both("motions", "m2.model3.json"), *both("expressions", "m2.model3.json"),
        *both("motion-info", "notarget.motion3.json"), *both("expr-info", "empty.exp3.json"),
    ]),
    ("textures, physics, moc3, params", [base(),
        ("write", "t.model3.json", json.dumps({"Version": 2, "FileReferences": {"Moc": "m.moc3", "Textures": ["textures/a.png", "textures/photo.jpg", "textures/pic.webp", "textures/bad.png", "textures/none.png", ""], "Physics": "m.physics3.json", "Groups": []}, "Groups": [{"Target": "Parameter", "Name": "EyeBlink", "Ids": "ParamEyeLOpen,ParamEyeROpen"}, {"Target": "Parameter", "Name": "LipSync", "Ids": ["ParamMouthOpenY", "ParamMouthForm"]}, {"Target": "Parameter"}]})),
        *both("textures", "t.model3.json"), *both("physics", "m.physics3.json"), *both("moc3", "m.moc3"), *both("params", "t.model3.json"), *both("params", "m.model3.json"),
        ("write", "bad.moc3", b"hola"), ("write", "short.moc3", b"MO"), ("write", "v.moc3", b"MOC3\x2a\x01\x00\x00"),
        *both("moc3", "bad.moc3"), *both("moc3", "short.moc3"), *both("moc3", "v.moc3"),
        ("write", "e.model3.json", json.dumps({"FileReferences": {"Moc": "m.moc3", "Textures": []}})),
        *both("textures", "e.model3.json"), *both("params", "e.model3.json"),
    ]),
    ("folder scan and stats", [base(),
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
    ("deps and param list", [base(),
        *both("deps", "m.model3.json"), *both("param-list", "m.model3.json"),
        ("write", "dep.model3.json", json.dumps({"FileReferences": {"Motions": {"Idle": [{"File": "motions/idle.motion3.json"}, {"File": "motions/none.motion3.json"}], "Tap": [{"File": "motions/tap.motion3.json"}]}, "Expressions": [{"Name": "happy", "File": "expressions/happy.exp3.json"}, {"Name": "roto", "File": "expressions/roto.exp3.json"}]}})),
        ("write", "expressions/roto.exp3.json", "{"),
        *both("deps", "dep.model3.json"), *both("param-list", "dep.model3.json"),
        ("write", "nodeps.model3.json", json.dumps({"FileReferences": {}})),
        *both("deps", "nodeps.model3.json"), *both("param-list", "nodeps.model3.json"),
    ]),
    ("compare and diff", [base(),
        ("write", "a.model3.json", json.dumps({"Version": 1, "FileReferences": {"Moc": "m.moc3", "Textures": ["textures/a.png"], "Physics": "m.physics3.json", "Expressions": [{"Name": "happy", "File": "expressions/a.exp3.json"}], "Motions": {"Idle": [{"File": "motions/idle.motion3.json", "FadeInTime": 0.5, "FadeOutTime": 0.5}], "Tap": [{"File": "motions/tap.motion3.json"}]}}, "Groups": [{"Target": "Parameter", "Name": "G", "Ids": "1,2"}]})),
        ("write", "b.model3.json", json.dumps({"Version": 3, "FileReferences": {"Moc": "m2.moc3", "Textures": ["textures/a.png", "textures/b.png"], "Expressions": [{"Name": "happy", "File": "expressions/b.exp3.json"}], "Motions": {"Idle": [{"File": "motions/idle.motion3.json", "FadeInTime": 0.9, "FadeOutTime": 0.5}, {"File": "motions/new.motion3.json"}], "Wave": [{"File": "motions/wave.motion3.json"}]}}, "Groups": [{"Target": "Parameter", "Name": "G", "Ids": "1,3"}]})),
        ("write", "c.model3.json", json.dumps({"Version": 3, "FileReferences": {"Moc": "m.moc3", "Textures": ["textures/a.png"], "Physics": "m.physics3.json", "Expressions": [{"Name": "happy", "File": "expressions/a.exp3.json"}], "Motions": {"Idle": [{"File": "motions/idle.motion3.json", "FadeInTime": 0.5, "FadeOutTime": 0.5}], "Tap": [{"File": "motions/tap.motion3.json"}]}}, "Groups": [{"Target": "Parameter", "Name": "G", "Ids": "1,2"}]})),
        *both("compare", "a.model3.json", "c.model3.json"), *both("compare", "a.model3.json", "b.model3.json"), *both("compare", "b.model3.json", "a.model3.json"),
        *both("diff", "a.model3.json", "c.model3.json"), *both("diff", "a.model3.json", "b.model3.json"), *both("diff", "b.model3.json", "a.model3.json"),
    ]),
    ("lint", [base(),
        *both("lint", "m.model3.json"), *both("lint", "m.model3.json", "--level", "error"), *both("lint", "m.model3.json", "--level", "info"),
        ("write", "bad name.model3.json", json.dumps({"FileReferences": {"Moc": "no.moc3", "Textures": ["no.png", "textures/photo.jpg", "textures/pic.webp"], "Expressions": [{"Name": "dup", "File": "no1.exp3.json"}, {"Name": "dup", "File": "no2.exp3.json"}], "Motions": {"run": [{"File": "no.motion3.json", "FadeInTime": -1.0, "FadeOutTime": 3.0}, {"File": "motions/idle.motion3.json", "FadeInTime": 2.5, "FadeOutTime": -0.5}]}}})),
        *both("lint", "bad name.model3.json"), *both("lint", "bad name.model3.json", "--level", "info"),
        ("write", "zero.motion3.json", json.dumps({"Version": 3, "Meta": {"Duration": 0, "Fps": 10}, "Curves": []})),
        ("write", "z.model3.json", json.dumps({"FileReferences": {"Moc": "m.moc3", "Textures": ["textures/a.png"], "Motions": {"Idle": [{"File": "zero.motion3.json", "FadeInTime": 0, "FadeOutTime": 0}]}, "Expressions": [{"Name": "x", "File": "expressions/happy.exp3.json"}]}})),
        *both("lint", "z.model3.json"),
    ]),
    ("orphan and param-list", [base(),
        *both("orphan", "m.model3.json"),
        ("write", "referenced.model3.json", json.dumps({"FileReferences": {"Moc": "m.moc3", "Textures": ["textures/a.png"], "Motions": {"Idle": [{"File": "motions/idle.motion3.json"}]}, "Expressions": [{"Name": "happy", "File": "expressions/happy.exp3.json"}]}})),
        *both("orphan", "referenced.model3.json"),
        ("write", ".live2d-backups/m.model3/20240101_000000_000000.model3.json", "{}"),
        *both("orphan", "referenced.model3.json"),
        ("write", "sub/uno.model3.json", json.dumps({"FileReferences": {"Moc": "m.moc3"}})),
        ("write", "small.moc3", b"MOC3\x03\x00\x00\x00"),
        *both("orphan", "sub/uno.model3.json"),
    ]),
    ("runtime check", [base(),
        *both("runtime-check", "m.model3.json"), *both("runtime-check", "m.model3.json", "--target", "web-sdk"), *both("runtime-check", "m.model3.json", "--target", "cubism-viewer"), *both("runtime-check", "m.model3.json", "--target", "yoyo"),
        ("write", "rt.model3.json", json.dumps({"FileReferences": {"Moc": "small.moc3", "Textures": ["no.png", "textures/a.png"]}})),
        ("write", "small.moc3", b"MOC3\x03\x00\x00\x00"),
        *both("runtime-check", "rt.model3.json"), *both("runtime-check", "rt.model3.json", "--target", "web-sdk"), *both("runtime-check", "rt.model3.json", "--target", "cubism-viewer"), *both("runtime-check", "rt.model3.json", "--target", "yoyo"),
        ("write", "rt2.model3.json", json.dumps({"FileReferences": {"Moc": "m.moc3", "Textures": ["textures/a.png"], "Motions": {"Idle": [{"File": "motions/idle.motion3.json", "FadeInTime": 1.5, "FadeOutTime": 0.2}]}, "Expressions": []}})),
        *both("runtime-check", "rt2.model3.json"), *both("runtime-check", "rt2.model3.json", "--target", "yoyo"),
    ]),
    ("yoyo check", [base(),
        *both("yoyo-check", "m.model3.json"), *both("yoyo-check", "m.model3.json", "--require-motion", "Idle"), *both("yoyo-check", "m.model3.json", "--require-motion", "Idle", "--require-motion", "Wave"), *both("yoyo-check", "m.model3.json", "--require-motion", "  IDLE "),
        ("write", "small.moc3", b"MOC3\x03\x00\x00\x00"),
        ("write", "y.model3.json", json.dumps({"FileReferences": {"Moc": "small.moc3", "Textures": []}})),
        ("write", "y2.model3.json", json.dumps({"FileReferences": {"Moc": "m.moc3", "Textures": ["textures/a.png"], "Expressions": [{"Name": "h", "File": "expressions/happy.exp3.json"}]}})),
        *both("yoyo-check", "y.model3.json"), *both("yoyo-check", "y2.model3.json"), *both("yoyo-check", "y2.model3.json", "--require-motion", ""),
    ]),
]

IO = {"plain": ["--version"], "json": ["--json", "--version"], "bad": ["nope"]}
