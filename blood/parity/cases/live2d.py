"""live2d model files: inspect, validate, edit and the rest, on models made in the case folder."""
import atexit, json, pathlib, re, shutil
from tmpdir import mkdtemp

MASKS = [
    (r"\d{8}_\d{6}_\d{6}\.model3\.json", "<BACKUP>.model3.json"),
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
    "Meta": {"Duration": 2.0, "Fps": 30.0, "Loop": True, "CurveCount": 1, "TotalSegmentCount": 1, "TotalPointCount": 2},
    "Curves": [{"Target": "Parameter", "Id": "ParamAngleX", "Segments": [0.0, 0.0, 0, 1.0, 1.0]}],
}
EXPR = {"Version": 3, "FadeInTime": 0.5, "FadeOutTime": 0.5, "Parameters": [{"Id": "ParamEyeLOpen", "Value": 1.0}]}
PHYSICS = {"Version": 3, "PhysicsSettings": []}

def base():
    return [
        ("write", "m.model3.json", json.dumps(MODEL, indent=2, ensure_ascii=False)),
        ("write", "m.moc3", b"MOC3\x03\x00\x00\x00" + b"\0" * 2048),
        ("write", "m.physics3.json", json.dumps(PHYSICS)),
        ("write", "textures/a.png", b"\x89PNG\r\n\x1a\n" + b"\0\0\0\rIHDR" + (64).to_bytes(4, "big") + (32).to_bytes(4, "big") + b"\0" * 20),
        ("write", "textures/b.png", b"\x89PNG\r\n\x1a\n" + b"\0\0\0\rIHDR" + (32).to_bytes(4, "big") + (64).to_bytes(4, "big") + b"\0" * 20),
        ("write", "expressions/happy.exp3.json", json.dumps(EXPR)),
        ("write", "motions/idle.motion3.json", json.dumps(MOTION)),
        ("write", "motions/tap.motion3.json", json.dumps(MOTION)),
    ]

both = lambda *a: [list(a), ["--json", *a]]

CASES = [
    ("help", [["--help"], ["--version"], *[[c, "--help"] for c in ("inspect", "validate", "motions", "motion-info", "expressions", "expr-info", "textures", "physics", "moc3", "params", "deps", "compare", "pack", "yoyo-check", "init", "scan", "export", "edit-motion", "add-motion", "rm-motion", "add-expr", "rm-expr", "edit-texture", "edit-model", "undo", "batch", "lint", "diff", "param-edit", "snapshot", "watch", "atlas", "migrate", "find-replace", "orphan", "restore-file", "backup-clean", "manifest", "stats", "gen-motion", "gen-expr", "rename-group", "param-list", "flatten", "runtime-check")]]),
    ("usage", [["nope"], ["inspect"], ["inspect", "missing.model3.json"], ["motions", "m.model3.json", "--group"], ["validate", "m.model3.json", "--min-moc3-size", "x"], ["rm-motion", "m.model3.json", "-g", "Idle", "-i", "0", "--no"]])
    ,
    ("inspect", [base(), *both("inspect", "m.model3.json"), *both("inspect", "./m.model3.json"), *both("inspect", "textures/a.png")]),
]

IO = {"plain": ["--version"], "json": ["--json", "--version"], "bad": ["nope"]}
