"""Projects are JSON, so most cases leave one behind to compare. Video cases render real clips from synthetic ones."""
import atexit, json, pathlib, re, shutil, subprocess, sys, tempfile
from tmpdir import mkdtemp

V = pathlib.Path(mkdtemp("openscreen-media-")).resolve(); atexit.register(shutil.rmtree, V, True)
FF = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i"]; X = ["-c:v", "libx264", "-pix_fmt", "yuv420p"]
for args in (["testsrc=d=2:s=320x180:r=30", "-f", "lavfi", "-i", "sine=d=2", *X, "-c:a", "aac", "v.mp4"], ["testsrc2=d=1:s=180x240:r=12", *X, "mudo ñ.mp4"], ["sine=d=1", "tono.wav"], ["testsrc=d=1:s=64x64:r=1", "-frames:v", "1", "foto.png"]):
    subprocess.run(FF + args, cwd=V, check=True)
(V / "roto.mp4").write_bytes(b"no soy un video"); (V / "vacio.mp4").write_bytes(b"")
MEDIA = ("sh", f"cp '{V}'/*.* .")

# Bundles are named by the second: two captures in the same one collide, in both versions.
NEXT_SECOND = ("sh", "sleep 1.1")

BINARY = "bytes"
IDS = [r"\b(?:zoom|speed|trim|ann)_[0-9a-f]{8}\b"]
MASKS = [
    (r"session_\d{10}", "session_<TIME>"), (r'"timestamp": \d+\.\d+', '"timestamp": <TIME>'), (r"timestamp: \d+\.\d+", "timestamp: <TIME>"),
    (r"openscreen_export_\w{8}", "openscreen_export_<ID>"),
    # ffmpeg's stderr is cut to its last 500 characters; variable-length parts after the cut (Qavg's digits, addresses) move where it starts, so drop the partial first line.
    (r" @ 0x[0-9a-f]+", " @ <PTR>"), (r'stderr: [^\n]*?(?P<nl>\\n|\n)(?=[^\n"])', r'stderr: <CUT>\g<nl>'), (r"Qavg: [\d.]+|Qavg: nan", "Qavg: <NOISE>"), (r"elapsed=[\d:.]+", "elapsed=<TIME>"), (r"speed= *[\d.e+]+x", "speed=<TIME>"),
    # The folder, the times and the session differ between runs, and these are hashes of them.
    (r"sha256:[0-9a-f]{64}", "<SHA>"), (r"\d{8}T\d{6}Z_[0-9a-f]{8}_", "<TIME>_<SHA>_"),
]

both = lambda *a: [list(a), ["--json", *a]]
P = ["--project", "p.openscreen"]; S = ["-s", *P]
on = lambda *a: [P + list(a), ["--json"] + P + list(a)]
saved = lambda *a: [S + list(a), ["--json"] + S + list(a)]
NEW = ["project", "new", "-o", "p.openscreen"]
region = lambda i, a, b, **k: {"id": i, "startMs": a, "endMs": b, **k}
def file(path="p.openscreen", top=None, **editor): return ("write", path, json.dumps({"version": 2, "editor": editor, **(top or {})}))
def movie(path="v.mp4", **editor): return file(top={"media": {"screenVideoPath": path}}, **editor)
COMMANDS = {"project": "new open save info set-video set", "zoom": "list add remove", "speed": "list add remove", "trim": "list add remove", "crop": "get set", "annotation": "list add-text remove",
            "media": "probe check thumbnail", "export": "presets render", "preview": "recipes capture latest", "session": "status undo redo save list"}
T = ["--start", "100", "--end", "900"]
NEEDS_PROJECT = [["project", "save"], ["project", "info"], ["project", "set-video", "x"], ["project", "set", "padding", "1"], ["crop", "get"], ["crop", "set"], ["export", "render", "o.mp4"], ["preview", "capture"], ["annotation", "add-text", *T, "--text", "x"],
                 *[[k, "list"] for k in ("zoom", "speed", "trim", "annotation")], *[[k, "remove", "x"] for k in ("zoom", "speed", "trim", "annotation")], *[[k, "add", *T] for k in ("zoom", "speed", "trim")]]
READS = [["project", "info"], ["zoom", "list"], ["speed", "list"], ["trim", "list"], ["annotation", "list"], ["crop", "get"], ["session", "status"]]
WRITES = [["zoom", "add", *T], ["speed", "add", *T], ["trim", "add", *T], ["annotation", "add-text", *T, "--text", "x"], ["zoom", "remove", "a"], ["speed", "remove", "a"], ["trim", "remove", "a"], ["annotation", "remove", "a"], ["crop", "set"], ["project", "set", "padding", "3"]]
flat = lambda f, cmds: [s for c in cmds for s in f(*c)]
SETTINGS = [("aspectRatio", "9:16"), ("aspectRatio", "2:1"), ("aspectRatio", "1"), ("wallpaper", "solid_light"), ("wallpaper", "Ñandú 🗺"), ("wallpaper", ""), ("wallpaper", "TRUE"), ("padding", "0"), ("padding", "100"), ("padding", "101"), ("padding", "45.7"), ("padding", "abc"),
            ("padding", "nan"), ("padding", "inf"), ("padding", "1e30"), ("padding", "true"), ("padding", ""), ("padding", "1_0"), ("padding", "1__0"), ("padding", " 7 "), ("borderRadius", "24"), ("borderRadius", "99999999999999999999999"), ("shadowIntensity", "0.35"), ("shadowIntensity", "1.5"),
            ("shadowIntensity", "x y"), ("shadowIntensity", "nan"), ("motionBlurAmount", "1"), ("motionBlurAmount", "2"), ("motionBlurAmount", "false"), ("showBlur", "true"), ("showBlur", "False"), ("exportQuality", "source"), ("exportQuality", "best"), ("exportFormat", "gif"), ("exportFormat", "1.50"),
            ("gifFrameRate", "20"), ("gifFrameRate", "1e2"), ("gifFrameRate", "007"), ("gifLoop", "no"), ("gifSizePreset", "Infinity"), ("webcamLayoutPreset", "it's"), ("webcamMaskShape", "\"c\""), ("cropRegion", "{}"), ("nada", "1"), ("", "")]

CASES = [
    ("help", [["--help"], ["--version"], ["--json", "--version"]] + [[g, "--help"] for g in COMMANDS] + [[g, c, "--help"] for g, l in COMMANDS.items() for c in l.split()]),
    ("usage", [["nope"], ["zoom", "nope"], ["project"], ["project", "open"], ["project", "open", "a", "b"], ["project", "set", "padding"], ["project", "set", "padding", "-5"], ["project", "set", "--", "padding", "-5"], ["zoom", "add"], ["zoom", "add", "--start", "1"], ["zoom", "add", "--start", "uno", "--end", "2"],
        ["zoom", "add", "--start", "1.5", "--end", "2"], ["zoom", "add", *T, "--focus-x", "medio"], ["zoom", "add", *T, "--foco", "1"], ["speed", "add", *T, "--speed", ""], ["annotation", "add-text", *T], ["annotation", "add-text", *T, "--text"], ["media", "thumbnail", "a"], ["media", "thumbnail", "a", "b", "-t", "x"],
        ["--sesion", "x", "session", "status"], ["--project"], ["-x"], ["export", "render"], ["preview", "capture", "--force=1"], ["session", "status", "x"]]),
    ("no project", flat(both, NEEDS_PROJECT) + both("session", "status") + both("preview", "latest")),
    ("new", both("project", "new") + both("project", "new", "-v", "clip ñ.mp4") + both("project", "new", "-v", "", "-o", "") + both("project", "new", "-v", "../x/./y.mp4", "-o", "hondo/de/verdad/p.openscreen") + [["--json", "project", "open", "hondo/de/verdad/p.openscreen"], ["-s", "project", "new", "-o", "otro.openscreen"]]),
    ("open and save", [NEW] + both("project", "open", "p.openscreen") + on("project", "info") + on("project", "save") + on("project", "save", "-o", "copia/á 🗺.openscreen") + on("project", "save", "-o", "") + both("project", "open", "copia/á 🗺.openscreen") + both("project", "open", "{WORK}/p.openscreen")
        + both("project", "open", "nada.openscreen") + both("project", "open", "copia") + both("project", "open", "") + on("project", "save", "-o", "copia") + on("project", "save", "-o", "p.openscreen/x") + on("project", "save", "-o", "/nada/de/x.json")),
    ("read-only file", [NEW, ("sh", "chmod 444 p.openscreen")] + on("project", "save") + saved("project", "set", "padding", "9") + on("project", "info")),
    ("permissions kept", [NEW, ("sh", "chmod 600 p.openscreen; ln -s p.openscreen l")] + [["-s", "--project", "l", "project", "set", "padding", "9"], ("sh", "ls -ld l p.openscreen | awk '{print $1, $9, $10, $11}' > modes.txt")]),
    ("broken files", [("write", "a", ""), ("write", "b", "{"), ("write", "c", "[]"), ("write", "d", "{\"editor\": {},}"), ("write", "e", '{"version": 1}'), ("write", "f", "{\r\n\"a\": 1\r\n\"b\"}"), ("write", "g", "\ufeff{}"), ("write", "h", '"editor"'), ("sh", r"printf '{\"editor\": \"\303(\"}' > i; printf '\377' > j; printf '{\"a\":\"\342\202' > k")] + flat(both, [["project", "open", f] for f in "abcdefghijk"])),
    ("set video", [NEW, MEDIA] + on("project", "set-video", "v.mp4") + on("project", "set-video", "mudo ñ.mp4") + on("project", "set-video", "nada.mp4") + on("project", "set-video", ".") + on("project", "info")),
    ("settings", [NEW] + [["-s", "--json", *P, "project", "set", "--", k, v] for k, v in SETTINGS] + [P + ["project", "set", "--", k, v] for k, v in SETTINGS] + on("project", "info")),
    ("dry run", [NEW] + [["--dry-run", *S, "project", "set", "padding", "9"], ["--dry-run", *S, "zoom", "add", *T], P + ["project", "set", "padding", "8"]] + on("project", "info")),
    ("zoom", [NEW] + saved("zoom", "add", *T) + saved("zoom", "add", "--start", "50", "--end", "60", "--depth", "6", "--focus-x", "0", "--focus-y", "1", "--focus-mode", "auto") + on("zoom", "list") + on("project", "info") + on("session", "status")
        + saved("zoom", "add", *T, "--depth", "7") + saved("zoom", "add", *T, "--depth", "0") + saved("zoom", "add", *T, "--focus-x", "1.01") + saved("zoom", "add", *T, "--focus-y", "nan") + saved("zoom", "add", "--start", "-1", "--end", "5") + saved("zoom", "add", "--start", "5", "--end", "5")
        + saved("zoom", "add", "--start", "9", "--end", "99999999999999999999") + saved("zoom", "add", "--start", "99999999999999999999", "--end", "9") + saved("zoom", "remove", "nada") + [["--json", *P, "zoom", "list"], S + ["zoom", "remove", "{id 1}"], ["--json", *P, "zoom", "list"]]),
    ("speed", [NEW] + saved("speed", "add", *T) + saved("speed", "add", "--start", "0", "--end", "10", "--speed", "2") + saved("speed", "add", *T, "--speed", "3") + saved("speed", "add", *T, "--speed", "-1") + saved("speed", "add", *T, "--speed", "1") + saved("speed", "add", "--start", "9", "--end", "1") + on("speed", "list") + saved("speed", "remove", "ñ")
        + [["--json", *P, "speed", "list"], S + ["speed", "remove", "{id 1}"], P + ["speed", "list"]]),
    ("trim", [NEW] + saved("trim", "add", *T) + saved("trim", "add", "--start", "0", "--end", "1") + saved("trim", "add", "--start", "-5", "--end", "1") + on("trim", "list") + saved("trim", "remove", "") + [["--json", *P, "trim", "list"], P + ["trim", "remove", "{id 1}"], ["--json", *P, "trim", "remove", "{id 1}"], P + ["trim", "list"]]),
    ("crop", [NEW] + on("crop", "get") + saved("crop", "set", "--x", "0.1", "--y", "0.25", "--width", "0.5", "--height", "0.75") + on("crop", "get") + saved("crop", "set") + saved("crop", "set", "--x", "-0.1") + saved("crop", "set", "--height", "1.0001") + saved("crop", "set", "--x", "0.5", "--width", "0.6") + saved("crop", "set", "--x", "0.0005") + saved("crop", "set", "--width", "nan") + on("crop", "get")),
    ("annotations", [NEW] + saved("annotation", "add-text", *T, "--text", "Hola, ¿qué tal? 🗺\n\"dos\"") + saved("annotation", "add-text", "--start", "1", "--end", "2", "--text", "", "--x", "-3", "--y", "1e-7", "--font-size", "-1", "--color", "rojo", "--bg-color", "") + saved("annotation", "add-text", "--start", "2", "--end", "1", "--text", "x")
        + on("annotation", "list") + saved("annotation", "remove", "x") + [["--json", *P, "annotation", "list"], P + ["annotation", "remove", "{id 1}"], P + ["annotation", "list"]]),
    ("hand-made regions", [file(zoomRegions=[region("b", 5, 6, extra=None), region("a", 5.0, 7), region("a", 1, 2), region(3, True, 2)], speedRegions=[region("x", "b", 1), region("y", "a", 1)], trimRegions=[region("t", [2], 0), region("u", [1, 5], 0)], annotationRegions=[], wallpaper={"a": [1], "b": {"c": 1.0}}, padding=1e22, cropRegion=[1, "dos", {"x": []}])] + flat(on, READS)
        + saved("zoom", "remove", "a") + saved("zoom", "remove", "3") + saved("zoom", "add", *T) + on("zoom", "list")),
    ("members of the wrong type", [step for ed in ({k: v for k in ("zoomRegions", "speedRegions", "trimRegions", "annotationRegions")} for v in (None, 5, "ab", {}, {"a": 1}, [1], [None], ["a"], [[]], [{}], [{"id": "a"}], [region("a", 1, 2), region("b", "1", 2)], [region("a", None, 2), region("b", None, 2)]))
        for step in [file(**ed)] + flat(on, READS) + flat(on, WRITES)]),
    ("editor of the wrong type", [step for ed in (None, 7, "texto", [], [1]) for step in [("write", "p.openscreen", json.dumps({"editor": ed, "media": ed}))] + flat(on, READS) + flat(on, WRITES) + on("project", "set-video", "p.openscreen") + on("export", "render", "o.mp4") + on("preview", "capture")]),
    ("sessions", both("session", "list") + [["--session", "uno", "session", "save"], ["--json", "--session", "dos ñ", "session", "save"], NEW, ["--session", "a/b", *P, "session", "save"], ["--session", "../fuera", "session", "save"], ["--session", "tres", *P, "session", "save"], ["session", "save"]] + both("session", "list")
        + [("sh", "cd ../home/.openscreen-cli/sessions; echo '{' > malo.json; echo '{\"b\": 1}' > viejo.json; mkdir carpeta.json; echo 1 > otro.txt; echo '{\"timestamp\": 5}' > .oculto.json")]  # only one without a time: ties come in the order of the disk
        + both("session", "list") + both("--session", "x y", "session", "status") + both("--session", "", "session", "status") + on("session", "status") + on("session", "undo") + on("session", "redo")
        + [("sh", "echo '[1]' > ../home/.openscreen-cli/sessions/lista.json")] + both("session", "list") + [("sh", "printf '\\377' > ../home/.openscreen-cli/sessions/lista.json")] + both("session", "list")),
    ("session times of another type", [("sh", "mkdir -p ../home/.openscreen-cli/sessions; cd ../home/.openscreen-cli/sessions; echo '{\"timestamp\": \"x\"}' > a.json; echo '{\"timestamp\": \"y\"}' > b.json")] + both("session", "list")),
    ("session folder unwritable", [("sh", "touch ../home/.openscreen-cli")] + both("session", "save")),
    ("media", [MEDIA] + flat(both, [["media", c, f] for c in ("probe", "check") for f in ("v.mp4", "mudo ñ.mp4", "foto.png", "tono.wav", "roto.mp4", "vacio.mp4", "nada.mp4", ".", "", "{WORK}/v.mp4")])),
    ("thumbnail", [MEDIA] + both("media", "thumbnail", "v.mp4", "a.jpg") + both("media", "thumbnail", "v.mp4", "b ñ.jpg", "-t", "1.25") + both("media", "thumbnail", "v.mp4", "c.png", "-t", "1") + both("media", "thumbnail", "v.mp4", "tarde.jpg", "-t", "99") + both("media", "thumbnail", "v.mp4", "antes.jpg", "-t", "-1")
        + both("media", "thumbnail", "nada.mp4", "d.jpg") + both("media", "thumbnail", "v.mp4", "no/existe/d.jpg") + both("media", "thumbnail", "roto.mp4", "d.jpg") + both("media", "thumbnail", "v.mp4", "")),
    ("without ffmpeg", [MEDIA, movie(), ("env", {"PATH": "/usr/bin:/bin"})] + both("media", "probe", "v.mp4") + both("media", "check", "v.mp4") + both("media", "check", "nada") + both("media", "thumbnail", "v.mp4", "a.jpg") + on("export", "render", "o.mp4") + both("export", "presets")),
    ("lists of what there is", both("export", "presets") + both("preview", "recipes")),
    ("render plain", [MEDIA, NEW, P + ["project", "set-video", "v.mp4"], ["project", "new", "-v", "v.mp4", "-o", "p.openscreen"]] + [P + ["export", "render", "a.mp4"], ["--json", *P, "export", "render", "b.mp4"]]),
    ("render everything", [MEDIA, ["project", "new", "-v", "v.mp4", "-o", "p.openscreen"], S + ["zoom", "add", "--start", "200", "--end", "900", "--depth", "4", "--focus-x", "0.9", "--focus-y", "0.02"], S + ["speed", "add", "--start", "500", "--end", "1300", "--speed", "0.25"], S + ["trim", "add", "--start", "1300", "--end", "1500"],
        S + ["speed", "add", "--start", "1600", "--end", "1900", "--speed", "2"], S + ["project", "set", "aspectRatio", "1:1"], S + ["project", "set", "padding", "20"], S + ["project", "set", "wallpaper", "gradient_sunset"], S + ["annotation", "add-text", *T, "--text", "Hola"], P + ["export", "render", "todo.mp4"],
        S + ["crop", "set", "--x", "0.1", "--y", "0.2", "--width", "0.6", "--height", "0.7"], S + ["project", "set", "aspectRatio", "9:16"], ["--json", *P, "export", "render", "recorte.mkv"],
        # Matroska files carry random ids: compare what they show.
        ("sh", "ffprobe -v error -show_entries stream=codec_name,width,height,nb_read_frames,r_frame_rate:format=duration -count_frames -of json recorte.mkv > recorte.json; ffmpeg -v error -i recorte.mkv -f framemd5 recorte.md5; rm recorte.mkv")]),
    ("render without sound", [MEDIA, movie("mudo ñ.mp4", speedRegions=[region("s", 0, 500, speed=1.75)], cropRegion={"x": 0, "y": 0.0, "width": 1.0, "height": 1}, aspectRatio="4:3", wallpaper="solid_light", padding=0), P + ["export", "render", "o ñ.mp4"]]),
    ("render odd numbers", [MEDIA, movie(zoomRegions=[region("z", 0, 700, focus={"cx": 0.5, "cy": 7}, depth=9), region("y", 100, 300, focus={"cx": 0, "cy": 0})], speedRegions=[region("s", 1000, 1500, speed=5), region("r", 1500, 1700, speed=0.2), region("q", 1700.5, 9999, speed=True)], trimRegions=[region("t", 1980, 1981), region("u", -5, 20)], cropRegion={"x": "0", "y": False, "width": 0.501, "height": 1, "z": 1}, aspectRatio="7:3", wallpaper=None, padding=True), ["--json", *P, "export", "render", "o.mp4"]]),
    ("render all trimmed", [MEDIA, movie(trimRegions=[region("t", 0, 5000)]), P + ["export", "render", "o.mp4"]]),
    ("render from an older project", [MEDIA, file(top={"videoPath": "mudo ñ.mp4"}), ["--json", *P, "export", "render", "o.mp4"], P + ["preview", "capture", "--recipe", "nada"]]),
    ("render refuses", [MEDIA] + [step for f in (file(), movie("nada.mp4"), movie(""), movie("."), movie(5), movie([1]), movie({"a": 1}), movie(2.5), file(top={"media": None}), file(top={"media": []}), movie("roto.mp4"), movie("tono.wav")) for step in [f] + on("export", "render", "o.mp4")]),
    ("render of broken members", [MEDIA] + [step for ed in (dict(zoomRegions=5), dict(zoomRegions=[1]), dict(zoomRegions=[{}]), dict(speedRegions=[{"startMs": 1}]), dict(speedRegions=[region("a", "0", 1)]), dict(speedRegions=[region("a", 0, 900)]), dict(trimRegions=[region("a", 0, None)]), dict(trimRegions=None), dict(cropRegion=None), dict(cropRegion={}), dict(cropRegion=[]), dict(cropRegion="x"),
        dict(cropRegion={"x": None, "y": 0, "width": 1, "height": 1}), dict(cropRegion={"x": "0.1", "y": 0, "width": 1, "height": 1}), dict(cropRegion={"x": 0, "y": 0, "width": [], "height": 1}), dict(cropRegion={"x": 0, "y": 0, "width": 1, "height": 0}), dict(padding=250), dict(padding="5"), dict(padding=None), dict(padding=float("nan")), dict(padding=float("inf")),
        dict(aspectRatio=[]), dict(aspectRatio={})) for step in [movie(**ed)] + on("export", "render", "o.mp4")]),
    ("render fails halfway", [MEDIA] + [step for ed in (dict(zoomRegions=[region("a", 0, 900)]), dict(zoomRegions=[region("a", 0, 900, focus={"cx": "0", "cy": 0})]), dict(zoomRegions=[region("a", 0, 900, focus=None)]), dict(zoomRegions=[region("a", 900, 1900, depth=[])]), dict(speedRegions=[region("a", 900, 1900, speed="2")]),
        dict(speedRegions=[region("a", 0, 900, speed=0)]), dict(speedRegions=[region("a", 0, 900, speed=None)]), dict(speedRegions=[region("a", 0, 900, speed=float("nan"))]), dict(wallpaper=[]), dict(cropRegion={"x": 0.5, "y": 0, "width": 1, "height": 1}), dict(cropRegion={"x": 0, "y": 0, "width": 0, "height": 1}), dict(padding=249), dict(padding=400)) for step in [movie(**ed)] + on("export", "render", "o.mp4")] + [movie()] + on("export", "render", "no/existe/o.mp4") + on("export", "render", "o.zzz")),
    ("links", [movie("l.mp4"), MEDIA, ("sh", "ln -s v.mp4 l.mp4; ln -s nada roto; mkdir d; ln -s d ld; ln -s p.openscreen lp"), ["-s", "--project", "lp", "zoom", "add", *T], ["project", "open", "ld"], ["project", "open", "roto"], ["media", "probe", "l.mp4"], ["media", "check", "roto"], ["media", "thumbnail", "l.mp4", "ld/a.jpg"],
        ["--session", "x", "--project", "lp", "preview", "capture"], ["--session", "x", "--project", "lp", "preview", "capture"]]),
    ("numbers as Python reads them", [step for n in ("1_000", " 5 ", "+5", "5+", "_1", "1__0", "00012", "-0", "0x5", "\u00a07", "1e3") for step in both("zoom", "add", "--start", n, "--end", "5") + both("media", "thumbnail", "nada", "x", "-t", n)]),
    # The bundle was made by the Python version: finding it means every hash is the same.
    ("preview of the other version", [("call", lambda: shared_bundle())] + both("--session", "comun", "--project", str(V / "comun/p.openscreen"), "preview", "capture") + both("--project", str(V / "comun/p.openscreen"), "preview", "latest")),
    ("preview", [MEDIA, ["project", "new", "-v", "v.mp4", "-o", "demo.v1.openscreen"]] + [["--session", "fija", "--project", "demo.v1.openscreen", *a] for a in (["preview", "capture"], ["--json", "preview", "capture"], ["preview", "latest"], ["--json", "preview", "latest", "--recipe", "quick"], ["preview", "latest", "--recipe", "otra"], ["--json", "preview", "capture", "--root-dir", "aparte/é"], ["--json", "preview", "latest", "--root-dir", "aparte/é"])]
        + [["-s", "--project", "demo.v1.openscreen", "project", "set", "padding", "10"], NEXT_SECOND, ["--json", "--session", "fija", "--project", "demo.v1.openscreen", "preview", "capture"], NEXT_SECOND, ["--session", "fija", "--project", "demo.v1.openscreen", "preview", "capture", "--force"], ["--json", "--project", "demo.v1.openscreen", "preview", "latest"]]),
    ("preview refuses", [NEW, MEDIA, P + ["preview", "capture"], NEXT_SECOND, ["--json", *P, "preview", "capture"]] + on("preview", "capture", "--recipe", "it's") + on("preview", "capture", "--recipe", "") + on("preview", "latest") + both("preview", "latest") + both("preview", "latest", "--root-dir", "x") + [movie("roto.mp4"), P + ["preview", "capture", "--root-dir", "r"], NEXT_SECOND, ["--json", *P, "preview", "capture", "--root-dir", "r"]] + on("preview", "latest", "--root-dir", "r")),
    ("read-only trajectory", [MEDIA, ["project", "new", "-v", "v.mp4", "-o", "p.openscreen"],
        ["--session", "fija", "--project", "p.openscreen", "preview", "capture"],
        ("sh", "chmod 444 .cli-anything/previews/openscreen/quick/trajectory.json"),
        NEXT_SECOND, ["--session", "fija", "--project", "p.openscreen", "preview", "capture", "--force"],
        NEXT_SECOND, ["--json", "--session", "fija", "--project", "p.openscreen", "preview", "capture", "--force"],
        ("sh", "chmod 644 .cli-anything/previews/openscreen/quick/trajectory.json"),
        NEXT_SECOND, ["--session", "fija", "--project", "p.openscreen", "preview", "capture", "--force"]]),
]

def shared_bundle():
    if (V / "comun").exists(): return
    (V / "comun").mkdir(); (V / "comun/p.openscreen").write_text(json.dumps({"editor": {"padding": 5e-7, "ñ": ["🗺", 1.0, None, 10**20]}, "media": {"screenVideoPath": str(V / "v.mp4")}}, ensure_ascii=False))
    harness = pathlib.Path(__file__).resolve().parents[3] / "openscreen/agent-harness"
    subprocess.run([sys.executable, "-B", "-m", "cli_anything.openscreen", "--session", "comun", "--project", V / "comun/p.openscreen", "preview", "capture"], cwd=harness, check=True, capture_output=True)

BAD = [["--project", f, "project", "info"] for f in ("nada", "vacio", "lista", ".")]
CASES += [
    # 66 regions with repeated startMs: equal keys across runs must keep Python's (stable) order.
    ("zoom list with 66 regions and repeated startMs", [file(zoomRegions=[region(f"z{i:02d}", i % 3, 100 + i) for i in range(66)]), *on("zoom", "list")]),
    ("zoom list with mixed startMs", [file(zoomRegions=[region("a", 2, 10), region("b", -1, 10), region("c", 1.5, 10), region("d", None, 10)]), *on("zoom", "list")]),
    # Click reads numbers like Python's `int`/`float`: decimal digits of any script (the maths fonts repeat 0-9 five times), and no control spaces.
    ("numbers in other scripts and control spaces", [step for n in ("\u0661\u0662", "\U0001d7ce", "\U0001d7e2", "\U0001d7f6", "\U0001d7ce\U0001d7d8", "\uff11\uff12", "\x0b5", "\u20285", "\x1c5", "5\x1f") for step in both("zoom", "add", "--start", n, "--end", "5") + both("media", "thumbnail", "nada", "x", "-t", n)]),
    ("the project of --project can't be opened", [("write", "vacio", ""), ("write", "lista", "[]")] + BAD + [["--json", *a] for a in BAD] + [["--project", "nada", "zoom", "nope"]]),
    ("-s saves every change", [MEDIA, file(trimRegions=[region("t", 1, 2)], annotationRegions=[region("a", 1, 2)]), S + ["trim", "remove", "t"], S + ["annotation", "remove", "a"], S + ["project", "set-video", "v.mp4"], P + ["project", "info"]]),
]

def same_words(py, bl):
    """Python's traceback ends in the message Blood prints as an error."""
    text = lambda out, err: json.loads(out)["error"] if out else err.removeprefix("Error: ").rstrip("\n")
    return all(p[1] == b[1] == 1 and p[3].startswith("CRASH ") and p[3].split(": ", 1)[1].rstrip("\n") == text(b[2], b[3]) for p, b in zip(py[0], bl[0]))
def saved_all(py, bl):
    now = json.loads(bl[1]["<WORK>/p.openscreen"]); old = json.loads(py[1]["<WORK>/p.openscreen"])
    return py[0][:3] == bl[0][:3] and old["editor"]["trimRegions"] and old["editor"]["annotationRegions"] and now == {"version": 2, "editor": {"trimRegions": [], "annotationRegions": []}, "media": {"screenVideoPath": "<WORK>/v.mp4"}}
def no_leftovers(py, bl):
    kept = {f: v for f, v in py[1].items() if "openscreen_export_" not in f}
    return py[0] == bl[0] and kept == bl[1] and kept != py[1]
ACCEPTED = {
    "the project of --project can't be opened": ("Python crashes with a traceback; Blood reports the error", same_words),
    "-s saves every change": ("Python forgets to save trim remove, annotation remove and project set-video", saved_all),
    "render fails halfway": ("Python leaves its temporary clips behind", no_leftovers),
}

IO = {"plain": ["export", "presets"], "json": ["--json", "export", "presets"], "bad": ["nope"]}

# Trajectory files the harness owns: a direct, chained or broken link counts as absent and is replaced whole on write.
TRAJ = ".cli-anything/previews/openscreen/quick/trajectory.json"
OS_MARK = "marca-secreta-openscreen-2e7c"
OS_SEED = '{"marca": "marca-secreta-openscreen-2e7c"}'

OS_TRAJ_EXPECTED = """{
  "protocol_version": "preview-trajectory/v1",
  "software": "openscreen",
  "recipe": "quick",
  "session_name": "p-quick",
  "project_path": "<WORK>/p.openscreen",
  "project_name": "p.openscreen",
  "created_at": "<TIME>",
  "updated_at": "<TIME>",
  "step_count": 1,
  "current_step_id": "step-0001",
  "steps": [
    {
      "step_id": "step-0001",
      "step_index": 1,
      "bundle_id": "<TIME>_<SHA>_quick",
      "bundle_dir": "<WORK>/.cli-anything/previews/openscreen/quick/<TIME>_<SHA>_quick",
      "manifest_path": "<WORK>/.cli-anything/previews/openscreen/quick/<TIME>_<SHA>_quick/manifest.json",
      "summary_path": "<WORK>/.cli-anything/previews/openscreen/quick/<TIME>_<SHA>_quick/summary.json",
      "created_at": "<TIME>",
      "status": "ok",
      "cached": false,
      "publish_reason": "capture",
      "command": "cli-anything-openscreen --project <WORK>/p.openscreen preview capture --recipe quick",
      "command_started_at": "<TIME>",
      "command_finished_at": "<TIME>",
      "source_fingerprint": "<SHA>",
      "stage_label": "preview-capture"
    }
  ]
}
"""

def _os_link_steps(kind):
    if kind == "broken":
        setup = 'mkdir -p "$HOME/roto"; rm -f "$HOME/roto/trajectory.json"; target="$HOME/roto/trajectory.json"'
    else:
        setup = 'mkdir -p "$HOME/fuera"; printf \'%s\\n\' \'' + OS_SEED + '\' > "$HOME/fuera/trajectory.json"; chmod 600 "$HOME/fuera/trajectory.json"; touch -t 200101010000 "$HOME/fuera/trajectory.json"; target="$HOME/fuera/trajectory.json"'
        if kind == "chain":
            setup += '; rm -f "$HOME/fuera/mid.json"; ln -s "$HOME/fuera/trajectory.json" "$HOME/fuera/mid.json"; target="$HOME/fuera/mid.json"'
    before = (setup + '; S=' + TRAJ + '; mkdir -p "$(dirname "$S")"; rm -f "$S"; ln -s "$target" "$S"; '
        'meta() { stat -c \'%a %Y\' "$1" 2>/dev/null || stat -f \'%Lp %m\' "$1"; }; '
        'if [ -e "$HOME/fuera/trajectory.json" ]; then cat "$HOME/fuera/trajectory.json" > antes.txt; meta "$HOME/fuera/trajectory.json" > antes-meta.txt; else echo AUSENTE > antes.txt; echo AUSENTE > antes-meta.txt; fi; '
        '(test -L "$S" && echo ENLACE || echo ARCHIVO) > forma-antes.txt')
    after = ('if [ -e "$HOME/fuera/trajectory.json" ]; then cat "$HOME/fuera/trajectory.json" > despues.txt; '
        'meta() { stat -c \'%a %Y\' "$1" 2>/dev/null || stat -f \'%Lp %m\' "$1"; }; meta "$HOME/fuera/trajectory.json" > despues-meta.txt; '
        'else echo AUSENTE > despues.txt; echo AUSENTE > despues-meta.txt; fi; '
        '(test -L ' + TRAJ + ' && echo ENLACE > forma.txt || echo ARCHIVO > forma.txt); '
        'if [ -L ' + TRAJ + ' ]; then echo ENLACE > local.txt; else cat ' + TRAJ + ' > local.txt; fi')
    return [MEDIA,
        ["project", "new", "-v", "v.mp4", "-o", "p.openscreen"],
        ("sh", before),
        ["--session", "fija", "--project", "p.openscreen", "preview", "capture"],
        ("sh", after)]

def _os_fields(text):
    out = {}
    for line in text.splitlines():
        s = line.strip().rstrip(",")
        if ":" not in s: continue
        k, v = s.split(":", 1)
        k = k.strip().strip('"')
        if not k or " " in k: continue
        out.setdefault(k, []).append(v.strip().strip('"'))
    return out

def _os_logs_done(pl, blg):
    return (len(pl) == len(blg) and
        all(pa == ba and pc == 0 for (pa, pc, _, _), (ba, _, _, _) in zip(pl, blg)) and
        all(bc == 0 for _, bc, _, _ in blg))

def _os_link_norm(text):
    out = []
    for line in text.splitlines(keepends=True):
        if re.match(r'^\s*_trajectory_path:', line):
            line = re.sub(r'^(\s*_trajectory_path:)[^\r\n]*', r'\1 <PATH>', line)
        out.append(line)
    return ''.join(out)

def _os_link_check(kind, py, bl):
    (pl, pf), (blg, bf) = py, bl
    logs_ok = len(pl) == len(blg) and all(
        pa == ba and pc == bc and bc == 0 and _os_link_norm(po) == _os_link_norm(bo) and _os_link_norm(pe) == _os_link_norm(be)
        for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, blg))
    bundle_dirs = sorted({k[:-len("/manifest.json")] for k in bf if k.startswith("<WORK>/.cli-anything/previews/openscreen/quick/") and k.endswith("/manifest.json")})
    local_traj = f"<WORK>/{TRAJ}"
    if len(bundle_dirs) != 1: return False
    bdir = bundle_dirs[0]
    for i, (_, _, out, err) in enumerate(blg):
        text = out + err
        if OS_MARK in text or "/home/fuera/" in text or "/home/roto/" in text: return False
        f = _os_fields(text)
        if i == 1:
            if f.get("_manifest_path") != [f"{bdir}/manifest.json"]: return False
            if f.get("_bundle_dir") != [bdir]: return False
            if f.get("_summary_path") != [f"{bdir}/summary.json"]: return False
            if f.get("_trajectory_path") != [local_traj]: return False
            if f.get("trajectory_path") != ["../trajectory.json"]: return False
    target_key = {"direct": "<BOX>/home/fuera/trajectory.json", "chain": "<BOX>/home/fuera/trajectory.json", "broken": "<BOX>/home/roto/trajectory.json"}[kind]
    expected_seed = (OS_SEED + "\n") if kind != "broken" else None
    expected_mark = "AUSENTE\n" if expected_seed is None else expected_seed
    meta_ok = (pf.get("<WORK>/antes.txt") == bf.get("<WORK>/antes.txt") == expected_mark and
        pf.get("<WORK>/antes-meta.txt") == bf.get("<WORK>/antes-meta.txt") and
        pf.get("<WORK>/forma-antes.txt") == bf.get("<WORK>/forma-antes.txt") == "ENLACE\n" and
        bf.get("<WORK>/despues.txt") == expected_mark and bf.get("<WORK>/despues-meta.txt") == bf.get("<WORK>/antes-meta.txt"))
    if kind != "broken":
        meta_ok = meta_ok and bf.get("<WORK>/antes-meta.txt", "").startswith("600 ")
    else:
        meta_ok = meta_ok and bf.get("<WORK>/antes-meta.txt") == "AUSENTE\n"
    blood_keep = (bf.get(target_key) == expected_seed) if kind != "broken" else (target_key not in bf)
    local_key = f"<WORK>/{TRAJ}"
    blood_form = bf.get("<WORK>/forma.txt") == "ARCHIVO\n" and not bf.get(local_key, "").startswith("-> ")
    blood_exact = bf.get(local_key) == OS_TRAJ_EXPECTED and bf.get("<WORK>/local.txt") == OS_TRAJ_EXPECTED
    book = {f"<WORK>/{n}" for n in ("antes.txt", "despues.txt", "antes-meta.txt", "despues-meta.txt", "forma.txt", "forma-antes.txt", "local.txt")}
    mark_ok = not any(OS_MARK in v for k, v in bf.items() if isinstance(v, str) and k.startswith("<WORK>/") and k not in book)
    known = {target_key, local_key} | book
    rest_ok = all(pf.get(f) == bf.get(f) for f in (set(pf) | set(bf)) - known)
    return logs_ok and meta_ok and blood_keep and blood_form and blood_exact and mark_ok and rest_ok

for _kind, _title in (("direct", "preview trajectory direct link"),
                      ("chain", "preview trajectory chained link"),
                      ("broken", "preview trajectory broken link")):
    CASES.append((_title, _os_link_steps(_kind)))
    ACCEPTED[_title] = ("Blood replaces the trajectory link and leaves its target alone",
                        (lambda k: lambda py, bl: _os_link_check(k, py, bl))(_kind))

def _os_folder_steps():
    return [MEDIA,
        ["project", "new", "-v", "v.mp4", "-o", "p/p.openscreen"],
        ("sh", 'mkdir -p disk1/.cli-anything disk2/previews sesiones; ln -s "$PWD/disk1/.cli-anything" p/.cli-anything; ln -s "$PWD/disk2/previews" disk1/.cli-anything/previews; ln -s "$PWD/sesiones" "$HOME/.openscreen-cli"'),
        ["--session", "fija", "--project", "p/p.openscreen", "preview", "capture"],
        ["--session", "fija", "--project", "p/p.openscreen", "preview", "latest"],
        ["--session", "fija", "--project", "p/p.openscreen", "session", "save"]]
CASES.append(("linked preview and session folders", _os_folder_steps()))
CASES.append(("session record path under a file", [
    ("sh", "mkdir -p ../home/.openscreen-cli/sessions; echo '{}' > ../home/.openscreen-cli/sessions/foo.json"),
    ["--session", "foo.json/bar", "session", "save"],
    ["--json", "--session", "foo.json/bar", "session", "save"]]))


# A link in the folder tree is skipped by Blood when it looks for a bundle.
def _os_preview_link_steps(kind):
    q = ".cli-anything/previews/openscreen/quick"
    if kind == "twoloop":
        setup = f'ln -s .. {q}/loop; ln -s .. {q}/loop2'
    elif kind == "single":
        setup = f'mkdir -p .cli-anything/previews/openscreen/otra; mv {q}/*_quick .cli-anything/previews/openscreen/otra/; ln -s .. {q}/loop'
    else:
        setup = f'mkdir -p .cli-anything/previews/openscreen/otra; mv {q}/*_quick .cli-anything/previews/openscreen/otra/; ln -s ../otra {q}/arch'
    return [MEDIA, ["project", "new", "-v", "v.mp4", "-o", "p.openscreen"],
        ["--session", "fija", "--project", "p.openscreen", "preview", "capture"], ("sh", setup),
        ["--session", "fija", "--project", "p.openscreen", "preview", "latest"]]

for _kind, _title in (("twoloop", "preview latest with two links to a parent folder"),
                      ("single", "preview latest with one link to a parent folder"),
                      ("arch", "preview latest with a linked folder next to quick")):
    CASES.append((_title, _os_preview_link_steps(_kind)))

# Session records the harness owns: a direct, chained or broken link counts as absent and is replaced whole on write.
OS_RECORD_MARK = "marca-secreta-openscreen-record-3d6e"
OS_RECORD_SEED = '{"marca": "marca-secreta-openscreen-record-3d6e"}'
OS_RECORD_EXPECTED = """{
  "metadata": {},
  "modified": false,
  "project_path": null,
  "redo_depth": 0,
  "session_id": "fija",
  "timestamp": <TIME>,
  "undo_depth": 0
}"""

def _os_record_steps(kind):
    if kind == "broken":
        setup = 'mkdir -p "$HOME/roto"; rm -f "$HOME/roto/record-fija.json"; target="$HOME/roto/record-fija.json"'
    else:
        setup = 'mkdir -p "$HOME/fuera"; printf \'%s\\n\' \'' + OS_RECORD_SEED + '\' > "$HOME/fuera/record-fija.json"; chmod 600 "$HOME/fuera/record-fija.json"; touch -t 200101010000 "$HOME/fuera/record-fija.json"; target="$HOME/fuera/record-fija.json"'
        if kind == "chain":
            setup += '; rm -f "$HOME/fuera/mid-record.json"; ln -s "$HOME/fuera/record-fija.json" "$HOME/fuera/mid-record.json"; target="$HOME/fuera/mid-record.json"'
    before = (setup + '; R="$HOME/.openscreen-cli/sessions/fija.json"; mkdir -p "$(dirname "$R")"; rm -f "$R"; ln -s "$target" "$R"; '
        'meta() { stat -c \'%a %Y\' "$1" 2>/dev/null || stat -f \'%Lp %m\' "$1"; }; '
        'if [ -e "$HOME/fuera/record-fija.json" ]; then cat "$HOME/fuera/record-fija.json" > antes.txt; meta "$HOME/fuera/record-fija.json" > antes-meta.txt; else echo AUSENTE > antes.txt; echo AUSENTE > antes-meta.txt; fi; '
        '(test -L "$R" && echo ENLACE || echo ARCHIVO) > forma-antes.txt')
    after = ('R="$HOME/.openscreen-cli/sessions/fija.json"; '
        'meta() { stat -c \'%a %Y\' "$1" 2>/dev/null || stat -f \'%Lp %m\' "$1"; }; '
        'if [ -e "$HOME/fuera/record-fija.json" ]; then cat "$HOME/fuera/record-fija.json" > despues.txt; meta "$HOME/fuera/record-fija.json" > despues-meta.txt; else echo AUSENTE > despues.txt; echo AUSENTE > despues-meta.txt; fi; '
        '(test -L "$R" && echo ENLACE > forma.txt || echo ARCHIVO > forma.txt); '
        'if [ -L "$R" ]; then echo ENLACE > local.txt; else cat "$R" > local.txt; fi')
    return [("sh", before),
        ["--session", "fija", "session", "save"],
        ("sh", after)]

def _os_record_check(kind, py, bl):
    (pl, pf), (blg, bf) = py, bl
    logs_ok = len(pl) == len(blg) and all(
        pa == ba and pc == bc and bc == 0 and po == bo and pe == be
        for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, blg))
    target_key = {"direct": "<BOX>/home/fuera/record-fija.json", "chain": "<BOX>/home/fuera/record-fija.json", "broken": "<BOX>/home/roto/record-fija.json"}[kind]
    local_key = "<BOX>/home/.openscreen-cli/sessions/fija.json"
    expected_seed = (OS_RECORD_SEED + "\n") if kind != "broken" else None
    expected_mark = "AUSENTE\n" if expected_seed is None else expected_seed
    text = "".join(out + err for _, _, out, err in blg)
    if OS_RECORD_MARK in text or "/home/fuera/" in text or "/home/roto/" in text: return False
    f = _os_fields(text)
    if f.get("path") != [local_key] or f.get("status") != ["saved"]: return False
    meta_ok = (pf.get("<WORK>/antes.txt") == bf.get("<WORK>/antes.txt") == expected_mark and
        pf.get("<WORK>/antes-meta.txt") == bf.get("<WORK>/antes-meta.txt") and
        pf.get("<WORK>/forma-antes.txt") == bf.get("<WORK>/forma-antes.txt") == "ENLACE\n" and
        bf.get("<WORK>/despues.txt") == expected_mark and bf.get("<WORK>/despues-meta.txt") == bf.get("<WORK>/antes-meta.txt"))
    if kind != "broken":
        meta_ok = meta_ok and bf.get("<WORK>/antes-meta.txt", "").startswith("600 ")
    else:
        meta_ok = meta_ok and bf.get("<WORK>/antes-meta.txt") == "AUSENTE\n"
    blood_keep = (bf.get(target_key) == expected_seed) if kind != "broken" else (target_key not in bf)
    blood_form = bf.get("<WORK>/forma.txt") == "ARCHIVO\n" and not bf.get(local_key, "").startswith("-> ")
    blood_exact = bf.get(local_key) == OS_RECORD_EXPECTED and bf.get("<WORK>/local.txt") == OS_RECORD_EXPECTED
    book = {f"<WORK>/{n}" for n in ("antes.txt", "despues.txt", "antes-meta.txt", "despues-meta.txt", "forma.txt", "forma-antes.txt", "local.txt")}
    mark_ok = not any(OS_RECORD_MARK in v for k, v in bf.items() if isinstance(v, str) and k.startswith("<WORK>/") and k not in book)
    mark_ok = mark_ok and OS_RECORD_MARK not in bf.get(local_key, "")
    known = {target_key, local_key} | book
    rest_ok = all(pf.get(f) == bf.get(f) for f in (set(pf) | set(bf)) - known)
    return logs_ok and meta_ok and blood_keep and blood_form and blood_exact and mark_ok and rest_ok

for _kind, _title in (("direct", "session record direct link"),
                      ("chain", "session record chained link"),
                      ("broken", "session record broken link")):
    CASES.append((_title, _os_record_steps(_kind)))
    ACCEPTED[_title] = ("Blood replaces the session record link and leaves its target alone",
                        (lambda k: lambda py, bl: _os_record_check(k, py, bl))(_kind))
