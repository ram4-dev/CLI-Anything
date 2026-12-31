import json, pathlib, random, re, sys, time
HERE = pathlib.Path(__file__).resolve().parent.parent
BASE = "/usr/bin:/bin"; FAKE = f"{HERE}/fake_blender:{BASE}"; ALL = f"{HERE}/fake_programs:{FAKE}"
PATH = BASE
P = ["--project", "s.json"]; J = ["--json"]
run = lambda *a: P + list(a)
both = lambda *a: [P + list(a), J + P + list(a)]
bare = lambda *a: [list(a), J + list(a)]
NEW = ["scene", "new", "-n", "Escena ñ 🗺", "-o", "s.json"]
wait = lambda s: ("call", lambda: time.sleep(s))
# Whole at once, as an editor saves: the poller may be reading.
replace = lambda text: ("sh", f"printf %s '{text}' > new && mv new s.json")
SHOW = [J + P + ["scene", "json"], run("render", "script", "o.png")]

# Bundle ids, fingerprints and live session names depend on the time and the folder: numbered, so that they must still agree with each other.
IDS = [r"\d{8}T\d{6}Z_[0-9a-f]{8}", r"sha256:[0-9a-f]{64}", r"(?<=-)[0-9a-f]{8}(?=-quick)",
    # Pids get numbered per value, so a process_start_pid that differs from pid gets a different number and parity fails.
    r"(?<=pid: )\d+", r'(?<="pid": )\d+', r'(?<="process_start_pid": )\d+']
# Process ids left in another shape, and the program's own name when the poller starts itself.
MASKS = [(r'(\bpid"?: )\d+', r"\1<PID>"),
    # Blood records the poller's process start time; the value changes per run, the key is accepted separately.
    (r'("process_start":\s*)"[^"]+"', r'\1"<START>"'), (r'(\bprocess_start: )[^\n]+', r'\1<START>'),
    (r'(\s*)"[^"]*python[^"]*",\s*"-m",\s*"cli_anything.blender.blender_cli"', r'\1"<SELF>"'), (r'"[^"]*/dist/cli-anything-blender"', '"<SELF>"')]

GROUPS = {"scene": "new open save info profiles json", "object": "add remove duplicate transform set list get", "material": "create assign set list get",
    "modifier": "list-available info add remove set list", "camera": "add set set-active list", "light": "add set list",
    "animation": "keyframe remove-keyframe frame-range fps list-keyframes", "render": "settings info presets execute script",
    "preview": "recipes capture latest live", "preview live": "start push status stop monitor", "session": "status undo redo history"}
FULL = [NEW, run("object", "add", "cube", "-l", "1,2,3", "-n", "Caja"), run("object", "add", "sphere", "-p", "radius=2.5", "-p", "segments=8"), run("material", "create", "-n", "Rojo", "-c", "1,0,0"),
    run("material", "assign", "0", "0"), run("modifier", "add", "bevel", "-p", "limit_method=ANGLE"), run("camera", "add", "-l", "7,-7,5", "-r", "63,0,45"), run("light", "add", "sun", "-w", "3"),
    run("animation", "keyframe", "0", "1", "location", "0,0,0"), run("render", "settings", "--preset", "eevee_preview")]

def broken():
    ok = {"version": "1.0", "scene": {}, "metadata": {}}
    texts = {"empty": "", "not json": "{\"version\": 1,}", "cut": '{"version": "1.0", "scene": {"fps', "list": "[]", "names": '["version", "scene"]', "number": "5", "text": '"version scene"', "null": "null",
        "no version": '{"scene": {}}', "no metadata": '{"version": 1, "scene": {}}', "bom": "\ufeff{}"}
    for name, change in {"bare": {}, "null parts": {"scene": None, "render": None, "objects": None}, "null lists": {"objects": None, "materials": None, "cameras": None, "lights": None, "collections": None},
        "numbers as items": {"objects": [1], "materials": [None], "cameras": ["x"], "lights": [[]]},
        "nameless": {"objects": [{}, {"parent": 0}], "materials": [{}], "cameras": [{}], "lights": [{}], "collections": [{}]},
        "odd ids": {"objects": [{"id": "a", "name": "A"}, {"id": None, "name": 5}], "materials": [{"id": 1.5, "name": "M"}, {"id": True, "name": "N"}], "cameras": [{"id": 1}, {"id": "x"}], "lights": [{"id": [1]}]},
        "text numbers": {"render": {"resolution_x": "ancho", "resolution_percentage": 33.5, "engine": "OTHER", "output_format": "GIF", "samples": "8"}, "scene": {"frame_start": "a", "fps": None, "frame_current": 0}, "world": {"background_color": [1]}},
        "short vectors": {"objects": [{"id": 0, "name": "A", "location": [1], "rotation": "abc", "scale": None}], "cameras": [{"location": "xyz"}], "lights": [{"color": []}]},
        "odd modifiers": {"objects": [{"id": 0, "name": "A", "modifiers": [{"type": "otro", "params": {}}, {"type": "bevel", "params": {"nope": 1}}, {"name": "x"}], "keyframes": [{"frame": 1}]}]},
        "dicts": {"objects": {"a": 1}, "materials": {}, "cameras": "", "lights": {"b": {}}, "metadata": []}}.items(): texts[name] = json.dumps({**ok, **change})
    ask = [("scene", "info"), ("scene", "json"), ("object", "list"), ("object", "get", "0"), ("object", "add", "cube"), ("object", "remove", "0"), ("object", "duplicate", "0"), ("object", "transform", "0", "-t", "1,1,1", "-s", "2,2,2"),
        ("object", "set", "0", "name", "z"), ("object", "set", "0", "parent", "1"), ("material", "create"), ("material", "assign", "0", "0"), ("material", "list"), ("material", "set", "0", "alpha", "1"), ("camera", "add"), ("camera", "set-active", "0"), ("camera", "list"),
        ("light", "add", "point"), ("light", "list"), ("modifier", "add", "mirror"), ("modifier", "list"), ("modifier", "set", "0", "width", "1"), ("modifier", "set", "1", "width", "1"), ("modifier", "remove", "2"), ("animation", "keyframe", "0", "5", "visible", "yes"),
        ("animation", "remove-keyframe", "0", "1"), ("animation", "list-keyframes", "0"), ("animation", "frame-range", "2", "9"), ("render", "info"), ("render", "settings", "--samples", "3"), ("render", "script", "o"), ("render", "execute", "o.png"),
        ("scene", "save"), ("scene", "save", "otra.json"), ("session", "status"), ("preview", "capture", "--root-dir", "a"), ("preview", "live", "status"), ("preview", "live", "start", "--mode", "manual", "--root-dir", "b"), ("preview", "live", "push", "--root-dir", "c")]
    for name, text in texts.items():
        steps = [("env", {"PATH": FAKE})]
        for a in ask: steps += [("write", "s.json", text), run(*a)]
        yield f"broken project: {name}", steps + [J + P + ["object", "list"], J + ["scene", "open", "s.json"], ["scene", "open", "s.json"]]

def scenario(seed):
    """A long random session on one project. The seed makes it the same on every run."""
    r = random.Random(seed); num = lambda: r.choice(["0", "1", "-2.5", "1e3", "0.1", " 3 ", ".5", "-0", "1e-7", "123456.789", "nan", "inf", "1_0", "x", ""])
    good = lambda: r.choice(["0", "1", "-2.5", "0.1", "33.333", "1e-7", "2"])
    vec = lambda: ",".join((good if r.random() < .9 else num)() for _ in range(3 if r.random() < .93 else r.randrange(1, 6)))
    color = lambda n: ",".join(r.choice(["0", "1", "0.5", "0.123456789"] if r.random() < .95 else ["2", "-1", "a"]) for _ in range(n)); i = lambda: str(r.choice([0, 0, 1, 1, 2, 3, 9, -1])); name = lambda: r.choice(["", "A", "Luz ñ", "🗺 2", "a.b-c d", "2x", "½²x", "A"])
    mods = {"subdivision_surface": ["levels", "render_levels", "use_creases"], "mirror": ["use_axis_x", "merge_threshold"], "array": ["count", "relative_offset_y"], "bevel": ["width", "segments", "limit_method", "angle_limit"], "solidify": ["thickness", "offset"], "decimate": ["ratio", "decimate_type"], "boolean": ["operation", "operand_object", "solver"], "smooth": ["factor", "iterations", "use_x"], "nope": ["x"]}
    val = lambda: r.choice(["1", "2", "0.5", "1.0", "yes", "true", "no", "-1", "99999", "ANGLE", "1.5.2", "", "3.99"])
    def one():
        k = r.randrange(22); m = r.choice(list(mods)); opt = lambda *a: list(a) if r.random() < .5 else []
        return [lambda: ["object", "add", r.choice(["cube", "sphere", "cylinder", "cone", "plane", "torus", "monkey", "empty"]), *opt("-n", name()), *opt("-l", vec()), *opt("-r", vec()), *opt("-s", vec())],
            lambda: ["object", "add", *(t := r.choice([("cube", "size"), ("sphere", "rings"), ("cone", "radius2"), ("torus", "minor_radius"), ("empty", "libre"), ("monkey", "size")]))[:1], "-p", f"{t[1]}={r.choice(["1", "2.5", "-1", "1e5", "007", "3.99"])}", *opt("-c", r.choice(["Collection", "Otra"]))],
            lambda: ["object", "transform", i(), *opt("-t", vec()), *opt("-r", vec()), *opt("-s", vec())], lambda: ["object", "set", i(), r.choice(["location", "rotation", "scale"]), vec()],
            lambda: ["object", "set", i(), r.choice(["name", "visible", "parent", "color"]), r.choice([name(), "True", "0", "1", "none", "None", " 1 ", "x"])], lambda: ["object", "duplicate", i()], lambda: ["object", "remove", i()],
            lambda: ["material", "create", *opt("-n", name()), *opt("-c", color(r.choice([3, 4, 4, 2]))), *opt("--metallic", r.choice(["0.3", "1", "1.1"]))], lambda: ["material", "assign", i(), i()],
            lambda: ["material", "set", i(), r.choice(["color", "emission_color"]), color(r.choice([3, 4, 1]))], lambda: ["material", "set", i(), r.choice(["metallic", "alpha", "emission_strength", "use_backface_culling", "gloss"]), val()],
            lambda: ["modifier", "add", m, "-o", i(), "-p", f"{r.choice(mods[m])}={val()}", *opt("-n", name())], lambda: ["modifier", "add", m, "-o", "0"], lambda: ["modifier", "set", i(), r.choice(mods[m]), val(), "-o", i()], lambda: ["modifier", "remove", i(), "-o", i()],
            lambda: ["camera", "add", *opt("-n", name()), *opt("-l", vec()), *opt("--type", "ORTHO"), *opt("-f", r.choice(["35", "0", "85.5"])), *opt("--active")], lambda: ["camera", "set", i(), r.choice(["focal_length", "clip_start", "clip_end", "sensor_width", "dof_enabled", "dof_aperture", "type", "name", "zoom"]), r.choice([val(), "PANO"])],
            lambda: ["camera", "set-active", i()], lambda: ["light", "add", r.choice(["point", "sun", "spot", "area"]), *opt("-n", name()), *opt("-c", color(3)), *opt("-w", good()), *opt("-r", vec())],
            lambda: ["light", "set", i(), r.choice(["power", "radius", "angle", "spot_size", "size_y", "shape", "name", "watts"]), r.choice([val(), "DISK"])], lambda: ["animation", "keyframe", i(), r.choice(["1", "5", "3", "0", "-4"]), *r.choice([("location", vec()), ("rotation", vec()), ("scale", vec()), ("visible", val()), ("material.alpha", val()), ("nada", "1")]), *opt("-i", "LINEAR")],
            lambda: r.choice([["animation", "remove-keyframe", i(), r.choice(["1", "5"]), *opt("-p", "location")], ["animation", "frame-range", r.choice(["0", "2", "5"]), r.choice(["1", "100"])], ["render", "settings", *opt("-rx", r.choice(["7", "1920", "0"])), *opt("--resolution-percentage", r.choice(["33", "101"])), *opt("--no-denoising"), *opt("--transparent"), *opt("--engine", "EEVEE")]])][k]()
    steps = [NEW] + [run("object", "add", "cube")] * 2
    for n in range(28):
        steps.append((J if n % 2 else []) + run(*one()))
        # Leading "-" in a value would read as an option.
        steps[-1] = [x if not (x.startswith("-") and "," in x) else "0" + x[1:] for x in steps[-1]]
    return steps + SHOW + [run("object", "list"), run("material", "list"), run("camera", "list"), run("light", "list"), run("modifier", "list"), run("render", "info"), run("animation", "list-keyframes", "0")]

LIVE = [("env", {"PATH": FAKE})] + FULL
CASES = [
    ("help", [["--help"]] + [g.split() + ["--help"] for g in GROUPS] + [g.split() + [c, "--help"] for g, cs in GROUPS.items() for c in cs.split()]),
    ("usage", [[g] for g in GROUPS if " " not in g] + [["preview", "live"], ["nope"], ["scene", "nope"], ["object", "add"], ["object", "add", "cubo"], ["object", "add", "cube", "--nme", "x"], ["object", "get", "x"], ["object", "get", "1.5"], ["object", "get", "-1"], ["object", "get", "--", "-1"], ["object", "set", "0", "name"],
        ["scene", "new", "--engine", "cycles"], ["scene", "new", "-rx", "a"], ["scene", "new", "-r", "5"], ["material", "create", "--metallic", "a"], ["material", "create", "--metallic", "1__0"], ["light", "add", "SUN"], ["animation", "keyframe", "0", "1", "location", "1,1,1", "-i", "SINE"], ["preview", "live", "monitor"], ["preview", "live", "start", "--mode", "x"], ["--project"], ["--nope"], ["render", "settings", "--denoising=1"], ["scene", "info", "extra"]]),
    ("no project", bare("scene", "info") + bare("scene", "json") + bare("scene", "save") + bare("scene", "save", "x.json") + bare("object", "list") + bare("object", "get", "0") + bare("object", "add", "cube") + bare("object", "remove", "0") + bare("object", "duplicate", "0") + bare("object", "transform", "0") + bare("object", "set", "0", "name", "x")
        + bare("object", "set", "0", "location", "x") + bare("material", "create") + bare("material", "assign", "0", "0") + bare("material", "set", "0", "color", "1") + bare("material", "list") + bare("material", "get", "0") + bare("modifier", "add", "nope") + bare("modifier", "add", "bevel", "-p", "x") + bare("modifier", "remove", "0") + bare("modifier", "set", "0", "a", "b") + bare("modifier", "list")
        + bare("camera", "add") + bare("camera", "set", "0", "a", "b") + bare("camera", "set-active", "0") + bare("camera", "list") + bare("light", "add", "sun") + bare("light", "set", "0", "a", "b") + bare("light", "list") + bare("animation", "keyframe", "0", "1", "visible", "1") + bare("animation", "remove-keyframe", "0", "1") + bare("animation", "frame-range", "1", "2") + bare("animation", "fps", "5")
        + bare("animation", "list-keyframes", "0") + bare("render", "settings") + bare("render", "info") + bare("render", "execute", "x") + bare("render", "script", "x") + bare("preview", "capture") + bare("preview", "latest") + bare("preview", "live", "start") + bare("preview", "live", "push") + bare("preview", "live", "status") + bare("preview", "live", "stop") + bare("session", "status") + bare("session", "undo") + bare("session", "redo") + bare("session", "history")),
    ("fixed lists", bare("scene", "profiles") + bare("render", "presets") + bare("preview", "recipes") + bare("modifier", "list-available") + bare("modifier", "list-available", "-c", "deform") + bare("modifier", "list-available", "-c", "x")
        + [x for m in ("subdivision_surface", "mirror", "array", "bevel", "solidify", "decimate", "boolean", "smooth", "nope", "") for x in bare("modifier", "info", m)]),
    ("scene new", bare("scene", "new") + [x for p in ("default", "preview", "hd720p", "hd1080p", "4k", "instagram_square", "youtube_short", "product_render", "animation_preview", "print_a4_300dpi", "nope", "") for x in bare("scene", "new", "-p", p, "-rx", "5")]
        + [["scene", "new", "-rx", "0"], ["scene", "new", "-ry", "-5"], ["scene", "new", "--samples", "0"], ["scene", "new", "--fps", "0"], J + ["scene", "new", "--fps", "-1"], ["scene", "new", "-n", "", "-o", "a/b c/ñ.json"], ["--dry-run", "scene", "new", "-o", "seco.json"], ["scene", "new", "-n", "it's \"x\"\n\t\\", "-o", "q.json"], ["--project", "q.json", "scene", "info"], ["scene", "new", "-o", ""],
           ["scene", "new", "-rx", "99999999999999999999", "--samples", "99999999999999999999", "-o", "big.json"], ["--project", "big.json", "render", "info"], ["scene", "new", "-o", "a"], ["scene", "new", "-o", "q.json/x.json"], ["--project", "q.json", "scene", "new", "-n", "otra", "-o", "r.json"]]),
    ("open and save", [NEW] + both("scene", "info") + both("scene", "json") + bare("scene", "open", "s.json") + bare("scene", "open", "no.json") + bare("scene", "open", "") + [["scene", "open", "."]] + both("scene", "save") + both("scene", "save", "copia/ñ 2.json") + [run("scene", "save", "nueva/")] + [["--project", "copia/ñ 2.json", "scene", "info"], run("scene", "save", ""), run("scene", "save", "."), ["--project", "no.json", "scene", "info"],
        J + ["--project", "no.json", "scene", "profiles"], ["--project", ".", "scene", "info"], ["--project", "", "session", "status"], ["--project", "no.json", "nope"], ["--project", "no.json", "scene", "info", "--help"], run("nope"), run("object", "get")] + both("session", "status") + both("session", "undo") + both("session", "redo") + both("session", "history")),
    ("terminal codes in text", [NEW, run("object", "add", "cube", "-n", "\x1b[31mrojo\x1b[0m")] + both("object", "list") + both("object", "set", "0", "\x1b[1mx", "1") + SHOW),
    ("dry run", [NEW, ["--dry-run"] + run("object", "add", "cube"), ["--dry-run", "--json"] + run("material", "create"), run("object", "list"), run("material", "list")]),
    ("objects", [NEW] + [x for t in ("cube", "sphere", "cylinder", "cone", "plane", "torus", "monkey", "empty") for x in both("object", "add", t)] + both("object", "add", "cube", "-n", "Caja ñ 🗺", "-l", "-1,2.5,1e3", "-r", "0,45,-90", "-s", "1,2,0.5", "-p", "size=3", "-c", "Collection")
        + [run("object", "add", "cube", *a) for a in (["-l", "1,2"], ["-r", "1"], ["-s", "1,2,3,4"], ["-l", "a,b,c"], ["-l", ""], ["-l", ","], ["-p", "size"], ["-p", "sise=1"], ["-p", "size=1.5", "-p", "size=007"], ["-p", "size=1e5"], ["-p", "size=1.5.2", "-c", "No"], ["-c", "No"], ["-l", "nan,inf,-inf"])] + [run("object", "add", "empty", "-p", "lo que sea=1.0", "-p", "=x"), run("object", "add", "monkey", "-p", "a=1")]
        + both("object", "list") + both("object", "get", "3") + both("object", "get", "99") + [run("object", "get", "--", "-1"), run("object", "get", "99999999999999999999")] + both("object", "duplicate", "0") + both("object", "duplicate", "0") + [run("object", "duplicate", "99")] + both("object", "remove", "1") + [run("object", "remove", "99")]
        + both("object", "transform", "0", "-t", "1,2,3", "-r", "10,20,30", "-s", "0.1,0.2,0.3") + both("object", "transform", "0", "-t", "0.1,0.2,0.7") + [run("object", "transform", "0"), run("object", "transform", "99", "-t", "1,1,1"), run("object", "transform", "0", "-t", "1,1"), run("object", "transform", "0", "-r", "1"), run("object", "transform", "0", "-s", "1,1,1,1"), run("object", "transform", "0", "-s", "x")]
        + both("object", "set", "0", "name", "Año Nuevo") + both("object", "set", "0", "visible", "no") + both("object", "set", "0", "location", "1,2,3") + both("object", "set", "0", "parent", "2") + [run("object", "set", *a) for a in (["0", "visible", "YES"], ["0", "location", "1,2"], ["0", "rotation", "1"], ["0", "scale", "a"], ["0", "parent", "0"], ["0", "parent", "77"], ["0", "parent", "x"], ["0", "parent", "None"], ["1", "parent", "0"], ["0", "size", "3"], ["99", "name", "x"], ["0", "name", ""])] + SHOW),
    ("empty lists", [NEW] + both("object", "remove", "0") + both("object", "list") + both("object", "get", "0") + both("material", "assign", "0", "0") + both("material", "get", "0") + both("camera", "set-active", "0") + both("camera", "set", "0", "name", "x") + both("light", "set", "0", "name", "x") + both("modifier", "list") + both("modifier", "remove", "0") + both("animation", "list-keyframes", "0") + SHOW),
    ("materials", [NEW, run("object", "add", "cube")] + both("material", "create") + both("material", "create", "-n", "Vidrio ñ", "-c", "0.1,0.2,0.3,0.4", "--metallic", "1", "--roughness", "0", "--specular", "2")
        + [run("material", "create", *a) for a in (["-c", "1,1"], ["-c", "1,1,2"], ["-c", "x"], ["-c", "1,1,1,1,1"], ["-c", "nan,0,0"], ["--metallic", "1.5"], ["--roughness", "-0.1"], ["--specular", "2.01"], ["--metallic", "nan"], ["--metallic", "inf"], ["-n", ""], ["-n", "2 tonos.a-b"], ["-n", "🗺"], ["--metallic", " 0_1.0 "])] + both("material", "list") + both("material", "get", "1") + [run("material", "get", "77")] + both("material", "assign", "1", "0") + [run("material", "assign", "77", "0"), run("material", "assign", "0", "77")]
        + both("material", "set", "0", "color", "1,0.5,0") + both("material", "set", "0", "roughness", "0.25") + both("material", "set", "0", "use_backface_culling", "Yes") + [run("material", "set", *a) for a in (["0", "emission_color", "1,1,0,1"], ["0", "emission_strength", "5"], ["0", "emission_strength", "1000.5"], ["0", "alpha", "2"], ["0", "alpha", "-1e-9"], ["0", "alpha", "x"], ["0", "alpha", ""], ["0", "color", "1,1"], ["0", "color", "1,1,9"], ["0", "color", "rojo"], ["0", "shine", "1"], ["0", "shine", "x"], ["77", "alpha", "1"], ["0", "metallic", "nan"])] + SHOW),
    ("modifiers", [NEW, run("object", "add", "cube"), run("object", "add", "cube")] + [x for m in ("subdivision_surface", "mirror", "array", "bevel", "solidify", "decimate", "boolean", "smooth") for x in both("modifier", "add", m)]
        + both("modifier", "add", "array", "-o", "1", "-n", "Fila ñ", "-p", "count=5", "-p", "relative_offset_x=1.5") + [run("modifier", "add", *a) for a in (["nope"], ["array", "-o", "9"], ["array", "-p", "count=0"], ["array", "-p", "count=2.9"], ["array", "-p", "count=muchos"], ["array", "-p", "count=1e3"], ["array", "-p", "count=99999999999999999999"], ["array", "-p", "count=9999999999999999999999.5"], ["array", "-p", "count=-1.0e999"], ["array", "-p", "count=nan."], ["bevel", "-p", "width=-1"], ["bevel", "-p", "width=101"], ["bevel", "-p", "width=x"],
            ["bevel", "-p", "limit_method=5"], ["mirror", "-p", "use_axis_y=1", "-p", "use_axis_x=1.0", "-p", "use_clip=TRUE"], ["mirror", "-p", "nada=1"], ["mirror", "-p", "sin igual"], ["subdivision_surface", "-p", "use_creases=yes", "-p", "levels=6"], ["boolean", "-p", "operand_object=Cube", "-p", "solver=FAST"], ["bevel", "-p", "limit_method=ANGLE", "-n", ""])]
        + both("modifier", "list") + both("modifier", "list", "-o", "1") + both("modifier", "list", "-o", "9") + both("modifier", "set", "0", "levels", "3") + [run("modifier", "set", *a) for a in (["0", "levels", "7"], ["0", "levels", "-1"], ["0", "levels", "x"], ["0", "nope", "1"], ["77", "levels", "1"], ["0", "levels", "1", "-o", "9"], ["1", "use_clip", "no"], ["2", "count", "4.0"], ["3", "limit_method", "ANGLE"], ["3", "angle_limit", ".5"])]
        + both("modifier", "remove", "1") + both("modifier", "remove", "77") + [run("modifier", "remove", "0", "-o", "9")] + SHOW),
    ("cameras", [NEW] + both("camera", "add") + both("camera", "add", "-n", "Cámara", "-l", "1,2,3", "-r", "10,20,30", "--type", "ORTHO", "-f", "35", "--active") + [run("camera", "add", *a) for a in (["-l", "1"], ["-r", "1,2"], ["-l", "x"], ["-f", "0"], ["-f", "-1"], ["-f", "nan"], ["--type", "PANO"])] + both("camera", "list") + both("camera", "set-active", "0") + [run("camera", "set-active", "9")] + both("camera", "set", "0", "location", "7,-7,5")
        + [run("camera", "set", *a) for a in (["0", "rotation", "1,2,3"], ["0", "location", "1"], ["0", "location", "x"], ["0", "focal_length", "85"], ["0", "focal_length", "0"], ["0", "focal_length", "x"], ["0", "sensor_width", "-1"], ["0", "clip_start", "0"], ["0", "clip_end", "-5"], ["0", "clip_end", "x"], ["0", "type", "PANO"], ["0", "type", "FISH"], ["0", "name", "Año"], ["0", "dof_enabled", "true"], ["0", "dof_focus_distance", "3"], ["0", "dof_aperture", "1.4"], ["0", "zoom", "2"], ["9", "name", "x"])] + SHOW),
    ("lights", [NEW] + [x for t in ("point", "sun", "spot", "area") for x in both("light", "add", t)] + both("light", "add", "area", "-n", "Ventana ñ", "-l", "1,2,3", "-r", "0,0,45", "-c", "1,0.5,0.25", "-w", "0") + [run("light", "add", "sun", *a) for a in (["-l", "1"], ["-r", "1"], ["-c", "1,1"], ["-c", "1,1,2"], ["-c", "x"], ["-w", "-1"], ["-w", "nan"], ["-w", "x"])] + both("light", "list") + both("light", "set", "0", "power", "50")
        + [run("light", "set", *a) for a in (["0", "location", "1,2,3"], ["0", "rotation", "1,2"], ["0", "color", "0,0,1"], ["0", "color", "0,0"], ["0", "color", "0,0,7"], ["0", "power", "-1"], ["0", "power", "x"], ["0", "name", "L"], ["0", "radius", "2"], ["1", "angle", "0.1"], ["2", "spot_size", "1"], ["2", "spot_blend", "x"], ["3", "size", "2"], ["3", "size_y", "3"], ["3", "shape", "DISK"], ["3", "shape", "disk"], ["0", "watts", "1"], ["9", "name", "x"])] + SHOW),
    ("animation", [NEW, run("object", "add", "cube")] + both("animation", "keyframe", "0", "10", "location", "1,2,3") + both("animation", "keyframe", "0", "5", "location", "0,0,0", "-i", "LINEAR") + both("animation", "keyframe", "0", "10", "location", "9,9,9", "-i", "CONSTANT")
        + [run("animation", "keyframe", *a) for a in (["0", "7", "rotation", "0,90,0"], ["0", "7", "scale", "2,2,2"], ["0", "3", "visible", "no"], ["0", "4", "visible", "1"], ["0", "4", "material.alpha", "0.5"], ["0", "4", "material.color", "1,0,0"], ["0", "4", "material.alpha", "x"], ["0", "4", "size", "1"], ["0", "0", "visible", "1"], ["9", "4", "visible", "1"], ["0", "4", "location", "1,2"], ["0", "4", "location", "x"], ["0", "99999999999999999999", "visible", "1"])] + both("animation", "list-keyframes", "0") + both("animation", "list-keyframes", "0", "-p", "location") + [run("animation", "list-keyframes", "0", "-p", "nada"), run("animation", "list-keyframes", "9")]
        + SHOW + both("animation", "remove-keyframe", "0", "10") + both("animation", "remove-keyframe", "0", "7", "-p", "scale") + [run("animation", "remove-keyframe", "0", "7", "-p", "scale"), run("animation", "remove-keyframe", "0", "7", "-p", ""), run("animation", "remove-keyframe", "0", "77"), run("animation", "remove-keyframe", "9", "7")]
        + both("animation", "frame-range", "10", "20") + both("animation", "frame-range", "0", "5") + [run("animation", "frame-range", "5", "2"), run("animation", "frame-range", "--", "-1", "2"), run("animation", "fps", "0"), run("animation", "fps", "--", "-3")] + SHOW),
    ("render", FULL + both("render", "info") + both("render", "settings") + [x for p in ("cycles_default", "cycles_high", "cycles_preview", "eevee_default", "eevee_high", "eevee_preview", "workbench", "nope") for x in both("render", "settings", "--preset", p)]
        + both("render", "settings", "--engine", "CYCLES", "-rx", "333", "-ry", "77", "--resolution-percentage", "33", "--samples", "7", "--no-denoising", "--transparent", "--format", "JPEG", "--output-path", "ñ/out") + both("render", "info") + [run("render", "settings", *a) for a in (["-rx", "0"], ["-ry", "-1"], ["--resolution-percentage", "0"], ["--resolution-percentage", "101"], ["--samples", "0"], ["--format", "GIF"], ["--format", ""], ["--preset", ""], ["--denoising", "--no-transparent"], ["--output-path", ""])]
        + [run("render", "settings", "--format", f) for f in ("OPEN_EXR", "FFMPEG", "PNG")] + both("render", "script", "out.png") + [run("render", "script", *a) for a in (["o.png", "-f", "5"], ["o.png", "-f", "0"], ["o.png", "-a"], ["", "-a"], ["it's \"ñ\" \\ 🗺\n.png"])]
        + both("render", "execute", "salida ñ/o.png") + both("render", "execute", "salida ñ/o.png", "-f", "12") + [("write", "ya.png", "x")] + both("render", "execute", "ya.png") + both("render", "execute", "ya.png", "--overwrite") + both("render", "execute", "ya.png", "-a") + [run("render", "execute", "s.json/x.png"), run("render", "execute", "s.json/x/y.png")] + SHOW),
    ("environment picture", [("write", "s.json", json.dumps({"version": 1, "scene": {"unit_system": "imperial", "unit_scale": 0.01}, "world": {"use_hdri": True, "hdri_path": "/tmp/it's.hdr", "hdri_strength": 2}, "objects": [{"id": 0, "name": "Hija", "parent": 1, "mesh_type": "pyramid"}, {"id": 1.0, "name": "Madre", "visible": False, "material": 3}, {"id": 2, "name": "Suelta", "parent": 9}], "materials": [{"id": 3, "name": "a"}, {"id": 3, "name": "b"}]}))] + SHOW),
    ("fake Blender", LIVE + both("preview", "latest") + both("preview", "capture") + both("preview", "capture") + both("preview", "latest") + both("preview", "latest", "--recipe", "quick") + both("preview", "latest", "--recipe", "otra") + both("preview", "capture", "--recipe", "otra") + [run("object", "add", "cone")] + both("preview", "capture") + [run("preview", "capture", "--force"), run("preview", "capture", "--root-dir", "fuera"), J + P + ["preview", "latest", "--root-dir", "fuera"], ["preview", "latest"], ["preview", "latest", "--root-dir", "fuera"]]),
    ("preview without camera or light", [("env", {"PATH": FAKE}), NEW] + both("preview", "capture") + [run("animation", "frame-range", "0", "9"), run("camera", "add"), run("camera", "add", "--active"), run("scene", "json"), ("write", "t.json", json.dumps({"version": 1, "scene": {"frame_current": 7.9}, "cameras": [{"name": "Sola"}], "lights": [{}]})), J + ["--project", "t.json", "preview", "capture"]]),
    ("Blender missing or failing", FULL + both("preview", "capture") + [("env", {"PATH": FAKE, "FAKE_BLENDER": "fail"})] + both("preview", "capture") + [run("preview", "live", "start", "--mode", "manual"), ("env", {"FAKE_BLENDER": "none"}), run("preview", "capture"), ("env", {"FAKE_BLENDER": "numbered"}), J + P + ["preview", "capture"]]),
    ("live session by hand", LIVE + both("preview", "live", "status") + both("preview", "live", "stop") + both("preview", "live", "start", "--mode", "manual") + both("preview", "live", "status") + [run("object", "add", "cone")] + both("preview", "live", "push") + both("preview", "live", "push", "--poll-ms", "0") + [run("preview", "live", "push", "--recipe", "otra")] + both("preview", "live", "status") + both("preview", "live", "stop") + both("preview", "live", "stop") + both("preview", "live", "status")
        + [J + P + ["preview", "live", "start", "--mode", "manual", "--poll-ms", "900", "--source-poll-ms", "1", "--open"], J + P + ["preview", "live", "start", "--mode", "manual", "--root-dir", "fuera ñ"], run("preview", "live", "status", "--root-dir", "fuera ñ")]),
    ("live session with programs installed", [("env", {"PATH": ALL})] + FULL + [J + P + ["preview", "live", "start", "--open"], wait(.4), run("preview", "live", "status"), J + P + ["preview", "live", "push"], wait(.4), run("preview", "live", "start"), wait(.4)] + both("preview", "live", "stop") + [["preview", "live", "start"]]),
    ("live poller", LIVE + [J + P + ["preview", "live", "start", "--source-poll-ms", "250"], wait(1.2), run("object", "add", "torus"), wait(1.8), J + P + ["preview", "live", "status"], replace("{"), wait(1.2), replace('{"version": 1, "scene": {}, "metadata": {}}'), wait(1.6), J + P + ["preview", "live", "stop"], wait(.6), J + P + ["preview", "live", "status"]]),
    ("monitor", [("env", {"PATH": FAKE})] + bare("preview", "live", "monitor", "--session-dir", "no") + [("write", "v/session.json", '{"status": "stopped", "poller": {"pid": 5}}')] + bare("preview", "live", "monitor", "--session-dir", "v") + [("write", "v/session.json", '{"status": "active", "live_mode": "manual", "n": {"a": 1}}')] + bare("preview", "live", "monitor", "--session-dir", "v") + [("write", "v/session.json", '{"status": 5}'), ["preview", "live", "monitor", "--session-dir", "v"], ("write", "v/session.json", '{'), ["preview", "live", "monitor", "--session-dir", "v"], ("write", "v/session.json", '[1]'), ["preview", "live", "monitor", "--session-dir", "v"]]),
    ("read-only live files", [("env", {"PATH": FAKE}), NEW,
        run("preview", "live", "start", "--mode", "manual", "--root-dir", "root"),
        ("sh", "find root -name session.json -exec chmod 444 {} +"),
        wait(1.02), run("preview", "live", "start", "--mode", "manual", "--root-dir", "root"),
        wait(1.02), run("preview", "live", "push", "--root-dir", "root"),
        wait(1.02), J + P + ["preview", "live", "push", "--root-dir", "root"],
        wait(1.02), run("preview", "live", "stop", "--root-dir", "root"),
        ("sh", "find root -name session.json -exec chmod 644 {} +; find root -name trajectory.json -exec chmod 444 {} +"),
        wait(1.02), run("preview", "live", "push", "--root-dir", "root"),
        wait(1.02), J + P + ["preview", "live", "push", "--root-dir", "root"],
        wait(1.02), run("preview", "live", "status", "--root-dir", "root"),
        ("sh", "find root -name trajectory.json -exec chmod 644 {} +"),
        wait(1.02), run("preview", "live", "stop", "--root-dir", "root")]),
    ("read-only session heartbeat", [
        ("write", "v/session.json", '{"status": "active", "live_mode": "poll", "project_path": "missing.json"}'),
        ("sh", "chmod 444 v/session.json"),
        *bare("preview", "live", "monitor", "--session-dir", "v")]),
    ("text that isn't UTF-8", [x for b in (b"\xff{}", b'{"\xc3(": 1}', b'{"a": "\xe2\x82', b"\xed\xa0\x80", b"\xf0\x9f", b"\xc0\x80", b"\xf4\x90\x80\x80", b"ab\xe2(\xa1") for x in [("write", "s.json", b)] + bare("scene", "open", "s.json") + [run("scene", "info")]]),
    *broken(),
    *((f"random session {n}", scenario(n)) for n in range(10)),
    ("speed is saved", [NEW] + both("animation", "fps", "30") + [run("scene", "info")]),
    ("quotes in names", [NEW, run("object", "add", "cube", "-n", "O'Brien"), run("material", "create", "-n", "a\\b"), run("object", "add", "cube", "-p", "size=grande"), run("object", "add", "cube", "-p", "size=a=b"), run("camera", "add", "-n", "'); print('hola"), run("render", "script", "o.png"), ("write", "t.json", '{"version": 1, "scene": {}, "lights": [{"name": ["n"]}]}'), ["--project", "t.json", "render", "script", "o.png"]]),
    ("only material keyframes", [NEW, run("object", "add", "cube"), run("animation", "keyframe", "0", "1", "material.alpha", "0.5"), run("render", "script", "o.png")]),
]
def apart(steps):
    """A bundle's id has the second it was made in: Python refuses the same scene twice in one second because its folder
    exists (Blood gives the second one its own folder), so what makes bundles waits for the next second to compare."""
    for s in steps:
        if s[0] not in ("write", "env", "call", "sh") and "preview" in s and {"capture", "start", "push"} & set(s) and "--help" not in s: yield wait(1.02)
        yield s
CASES = [(t, list(apart(steps)) if t in ("fake Blender", "preview without camera or light", "Blender missing or failing", "live session by hand", "broken project: bare", "broken project: no metadata", "broken project: null lists", "broken project: odd modifiers", "broken project: nameless", "broken project: text numbers") else steps) for t, steps in CASES]

def as_python(change):
    """The difference is the one meant when undoing it, in every output of Blood, gives Python's."""
    def check(python, blood):
        undo = lambda log: [(a, code, change(out), err) for a, code, out, err in log]
        return undo(blood[0]) == python[0] and blood[1] == python[1]
    return check
def raw_names(s):
    for ours, theirs in {"'a\\\\b'": "'a\\b'", '"O\'Brien"': "'O'Brien'", "size='grande'": "size=grande", "size='a=b'": "size=a=b", """"'); print('hola\"""": "''); print('hola'", """"['n']\"""": "'['n']'"}.items(): s = s.replace(ours, theirs)
    return s
def speed_saved(python, blood):
    (pl, pf), (bl, bf) = python, blood; p, b = json.loads(pf["<WORK>/s.json"]), json.loads(bf["<WORK>/s.json"]); was = p["scene"].pop("fps"), b["scene"].pop("fps")
    return was == (24, 30) and p == b and pl[:2] == bl[:2] and bl[2][2] == pl[2][2].replace('"old_fps": 24', '"old_fps": 30') and bl[3][2] == pl[3][2].replace("fps: 24", "fps: 30")
def strip_extra_start(text):
    removed = 0
    text, n = re.subn(r'(?m)^[ \t]*(?:process_start: <START>|process_start_pid: (?:<id \d+>|<PID>))\n?', '', text)
    removed += n
    for field, value in (("process_start", r'"<START>"'), ("process_start_pid", r'(?:<id \d+>|<PID>)')):
        text, n = re.subn(r'\n[ \t]*"' + field + r'":\s*' + value + r',', '', text)
        removed += n
        text, n = re.subn(r',\n[ \t]*"' + field + r'":\s*' + value, '', text)
        removed += n
    return text, removed

def marker_pid_matches(text):
    """Every process_start_pid in a Blood output/file must carry the same number as its preceding pid."""
    current = None
    for line in text.splitlines():
        m = re.match(r'^\s*"?(pid|process_start_pid)"?:\s*([^,}\n]+)', line)
        if not m: continue
        key, value = m.group(1), m.group(2).strip()
        if key == "pid": current = value
        elif current is None or value != current:
            return False
    return True

def only_extra_start(python, blood):
    """Blood has `process_start`/`process_start_pid` in its poller records and outputs, with matching pid, and removing
    just those keys makes both sides equal."""
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl): return False
    if any(not marker_pid_matches(bo) or not marker_pid_matches(be) for _, _, bo, be in bl): return False
    if any(not marker_pid_matches(v) for v in bf.values()): return False
    removed = 0
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa != ba or pc != bc or pe != be: return False
        pn, pr = strip_extra_start(po)
        bn, br = strip_extra_start(bo)
        if pr or pn != bn: return False
        removed += br
    if set(pf) != set(bf): return False
    for key in pf:
        pn, pr = strip_extra_start(pf[key])
        bn, br = strip_extra_start(bf[key])
        if pr or pn != bn: return False
        removed += br
    return removed > 0

EXTRA_START = ("Blood records the poller's process start (process_start, process_start_pid); Python doesn't", only_extra_start)
CASES.append(("save with a trailing slash", [NEW, ("write", "x.json", "x"), ("write", "dir/x", "x"),
    *both("scene", "save", "missing/"), *both("scene", "save", "x.json/"), *both("scene", "save", "dir/")]))

ACCEPTED = {
    "speed is saved": ("Python answers that the speed changed but never saves it", speed_saved),
    "quotes in names": ("Python pastes names raw: a quote breaks the script or runs code", as_python(raw_names)),
    "only material keyframes": ("Python writes an empty `if` block, a syntax error", as_python(lambda s: s.replace("if obj:\n    pass\n", "if obj:\n"))),
    "live session with programs installed": EXTRA_START,
    "live poller": EXTRA_START,
}

def trailing_slash_linux(python, blood):
    """On Linux, only `scene save x.json/` over an existing file differs: Python raises NotADirectoryError and
    Blood IsADirectoryError. Everything else in the case, including the files left, matches."""
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or pf != bf: return False
    seen = 0
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa != ba or pc != bc or po != bo: return False
        if pa[-2:] == ["save", "x.json/"]:
            if pe != "CRASH NotADirectoryError: [Errno 20] Not a directory: 'x.json/'\n": return False
            if be != "CRASH IsADirectoryError: [Errno 21] Is a directory: 'x.json/'\n": return False
            seen += 1
        elif pe != be: return False
    return seen == 2

if sys.platform != "darwin":
    ACCEPTED["save with a trailing slash"] = ("On Linux, saving to an existing `x.json/` gives Python NotADirectoryError and Blood IsADirectoryError; the other saves and files match", trailing_slash_linux)

IO = {"plain": ["render", "presets"], "json": ["--json", "render", "presets"], "bad": ["nope"]}

# Session and trajectory files the harness owns: a direct, chained or broken link counts as absent and is replaced whole on write.
BL_MARK = "marca-secreta-blender-8c41"
BL_SEED = '{"marca": "marca-secreta-blender-8c41"}'
BL_SESSION_SEED = '{"protocol_version": "preview-live/v1", "software": "blender", "recipe": "quick", "status": "active", "live_mode": "manual", "poller": {"running": false}}'

BL_START_TRAJ = """{
  "protocol_version": "preview-trajectory/v1",
  "software": "blender",
  "recipe": "quick",
  "session_name": "s-<id>-quick",
  "project_path": "s.json",
  "project_name": "s.json",
  "created_at": "<TIME>",
  "updated_at": "<TIME>",
  "step_count": 1,
  "current_step_id": "step-0001",
  "steps": [
    {
      "step_id": "step-0001",
      "step_index": 1,
      "bundle_id": "<id>_quick",
      "bundle_dir": "<WORK>/root/blender/quick/<id>_quick",
      "manifest_path": "<WORK>/root/blender/quick/<id>_quick/manifest.json",
      "summary_path": "<WORK>/root/blender/quick/<id>_quick/summary.json",
      "created_at": "<TIME>",
      "status": "partial",
      "cached": true,
      "publish_reason": "live-start",
      "command": "cli-anything-blender --project s.json preview live start --recipe quick",
      "command_started_at": "<TIME>",
      "command_finished_at": "<TIME>",
      "source_fingerprint": "<id>"
    }
  ]
}
"""
BL_PUSH_TRAJ = """{
  "protocol_version": "preview-trajectory/v1",
  "software": "blender",
  "recipe": "quick",
  "session_name": "s-<id>-quick",
  "project_path": "s.json",
  "project_name": "s.json",
  "created_at": "<TIME>",
  "updated_at": "<TIME>",
  "step_count": 1,
  "current_step_id": "step-0001",
  "steps": [
    {
      "step_id": "step-0001",
      "step_index": 1,
      "bundle_id": "<id>_quick",
      "bundle_dir": "<WORK>/root/blender/quick/<id>_quick",
      "manifest_path": "<WORK>/root/blender/quick/<id>_quick/manifest.json",
      "summary_path": "<WORK>/root/blender/quick/<id>_quick/summary.json",
      "created_at": "<TIME>",
      "status": "partial",
      "cached": true,
      "publish_reason": "manual-push",
      "command": "cli-anything-blender --project s.json preview live push --recipe quick",
      "command_started_at": "<TIME>",
      "command_finished_at": "<TIME>",
      "source_fingerprint": "<id>"
    }
  ]
}
"""
BL_START_SESSION = """{
  "protocol_version": "preview-live/v1",
  "software": "blender",
  "recipe": "quick",
  "status": "active",
  "live_mode": "manual",
  "session_name": "s-<id>-quick",
  "project_path": "s.json",
  "project_name": "s.json",
  "created_at": "<TIME>",
  "updated_at": "<TIME>",
  "refresh_hint_ms": 1500,
  "source_poll_ms": 500,
  "preview_root_dir": "root",
  "current_link": "current",
  "current_bundle_id": "<id>_quick",
  "current_bundle_dir": "<WORK>/root/blender/quick/<id>_quick",
  "current_manifest_path": "<WORK>/root/blender/quick/<id>_quick/manifest.json",
  "current_summary_path": "<WORK>/root/blender/quick/<id>_quick/summary.json",
  "current_cached": true,
  "bundle_count": 1,
  "history": [
    {
      "step_id": "step-0001",
      "step_index": 1,
      "bundle_id": "<id>_quick",
      "bundle_dir": "<WORK>/root/blender/quick/<id>_quick",
      "manifest_path": "<WORK>/root/blender/quick/<id>_quick/manifest.json",
      "summary_path": "<WORK>/root/blender/quick/<id>_quick/summary.json",
      "created_at": "<TIME>",
      "status": "partial",
      "cached": true,
      "publish_reason": "live-start",
      "command": "cli-anything-blender --project s.json preview live start --recipe quick",
      "command_started_at": "<TIME>",
      "command_finished_at": "<TIME>",
      "source_fingerprint": "<id>"
    }
  ],
  "trajectory_path": "trajectory.json",
  "trajectory_protocol_version": "preview-trajectory/v1",
  "trajectory_step_count": 1,
  "current_step_id": "step-0001",
  "latest_command": "cli-anything-blender --project s.json preview live start --recipe quick",
  "latest_publish_reason": "live-start",
  "source_state": {
    "source_type": "project-file",
    "project_path": "s.json",
    "project_name": "Escena ñ 🗺",
    "last_seen_fingerprint": "<id>",
    "last_rendered_fingerprint": "<id>",
    "last_rendered_at": "<TIME>",
    "last_publish_reason": "live-start"
  },
  "poller": {
    "running": false
  },
  "publish_command": "cli-anything-blender --project s.json preview live push --recipe quick --root-dir root",
  "watch_command": "cli-hub previews watch <WORK>/root/blender/live/s-<id>-quick --open --poll-ms 1500",
  "inspect_command": "cli-hub previews inspect <WORK>/root/blender/live/s-<id>-quick",
  "html_command": "cli-hub previews html <WORK>/root/blender/live/s-<id>-quick",
  "start_command": "cli-anything-blender --project s.json preview live start --recipe quick --mode manual --source-poll-ms 500 --root-dir root",
  "monitor_command": "cli-anything-blender preview live monitor --session-dir <WORK>/root/blender/live/s-<id>-quick"
}
"""
BL_PUSH_SESSION = BL_START_SESSION.replace('"live-start"', '"manual-push"').replace('"command": "cli-anything-blender --project s.json preview live start --recipe quick"', '"command": "cli-anything-blender --project s.json preview live push --recipe quick"').replace('"latest_command": "cli-anything-blender --project s.json preview live start --recipe quick"', '"latest_command": "cli-anything-blender --project s.json preview live push --recipe quick"')
BL_STOP_SESSION = """{
  "protocol_version": "preview-live/v1",
  "software": "blender",
  "recipe": "quick",
  "status": "stopped",
  "live_mode": "manual",
  "poller": {
    "running": false,
    "stopped_at": "<TIME>",
    "last_exit_reason": "manual-stop",
    "terminated": false
  },
  "stopped_at": "<TIME>"
}
"""

def _bl_link_ops():
    return [("start", True, True), ("status", False, True), ("push", True, True), ("stop", False, True)]

def _bl_link_setup(op, kind, sp, tp):
    tdir = '"$HOME/roto"' if kind == "broken" else '"$HOME/fuera"'
    seed_target = ''
    if kind == "broken":
        seed_target = 'mkdir -p "$HOME/roto"; rm -f "$HOME/roto/session.json" "$HOME/roto/trajectory.json"; '
    else:
        seed_target = ('mkdir -p "$HOME/fuera"; '
            'printf \'%s\\n\' \'' + BL_SEED + '\' > "$HOME/fuera/session.json"; '
            'printf \'%s\\n\' \'' + BL_SEED + '\' > "$HOME/fuera/trajectory.json"; '
            'chmod 600 "$HOME/fuera/session.json" "$HOME/fuera/trajectory.json"; '
            'touch -t 200101010000 "$HOME/fuera/session.json" "$HOME/fuera/trajectory.json"; ')
    def link_one(name, wanted, seed_regular):
        if not wanted:
            return 'rm -f "$S/' + name + '"; printf \'%s\\n\' \'' + seed_regular + '\' > "$S/' + name + '"; '
        if kind == "direct":
            return 'rm -f "$S/' + name + '"; ln -s "$HOME/fuera/' + name + '" "$S/' + name + '"; '
        if kind == "chain":
            mid = name.replace('.json', '-mid.json')
            return ('rm -f "$S/' + name + '" "$HOME/fuera/' + mid + '"; ln -s "$HOME/fuera/' + name + '" "$HOME/fuera/' + mid + '"; '
                'ln -s "$HOME/fuera/' + mid + '" "$S/' + name + '"; ')
        return 'rm -f "$S/' + name + '"; ln -s "$HOME/roto/' + name + '" "$S/' + name + '"; '
    forms = ''
    for name in ("session.json", "trajectory.json"):
        forms += ('if [ -L "$S/' + name + '" ]; then echo ENLACE > ' + op + '-' + name.split('.')[0] + '-forma-antes.txt; '
            'elif [ -e "$S/' + name + '" ]; then echo ARCHIVO > ' + op + '-' + name.split('.')[0] + '-forma-antes.txt; '
            'else echo AUSENTE > ' + op + '-' + name.split('.')[0] + '-forma-antes.txt; fi; ')
    snaps = ('meta() { stat -c \'%a %Y\' "$1" 2>/dev/null || stat -f \'%Lp %m\' "$1"; }; '
        'if [ -e ' + tdir + '/session.json ]; then cat ' + tdir + '/session.json > ' + op + '-session.json-antes.txt; meta ' + tdir + '/session.json > ' + op + '-session.json-antes-meta.txt; else echo AUSENTE > ' + op + '-session.json-antes.txt; echo AUSENTE > ' + op + '-session.json-antes-meta.txt; fi; '
        'if [ -e ' + tdir + '/trajectory.json ]; then cat ' + tdir + '/trajectory.json > ' + op + '-trajectory.json-antes.txt; meta ' + tdir + '/trajectory.json > ' + op + '-trajectory.json-antes-meta.txt; else echo AUSENTE > ' + op + '-trajectory.json-antes.txt; echo AUSENTE > ' + op + '-trajectory.json-antes-meta.txt; fi; ')
    script = ('T=' + tdir + '; S=$(ls -d root/blender/live/* | head -1); ' + seed_target +
        link_one('session.json', sp, BL_SESSION_SEED) + link_one('trajectory.json', tp, BL_SESSION_SEED) + forms + snaps)
    return ("sh", script)

def _bl_link_after(op, kind):
    tdir = '"$HOME/roto"' if kind == "broken" else '"$HOME/fuera"'
    script = ('T=' + tdir + '; S=$(ls -d root/blender/live/* | head -1); '
        'meta() { stat -c \'%a %Y\' "$1" 2>/dev/null || stat -f \'%Lp %m\' "$1"; }; '
        'if [ -e ' + tdir + '/session.json ]; then cat ' + tdir + '/session.json > ' + op + '-session.json-despues.txt; meta ' + tdir + '/session.json > ' + op + '-session.json-despues-meta.txt; else echo AUSENTE > ' + op + '-session.json-despues.txt; echo AUSENTE > ' + op + '-session.json-despues-meta.txt; fi; '
        'if [ -e ' + tdir + '/trajectory.json ]; then cat ' + tdir + '/trajectory.json > ' + op + '-trajectory.json-despues.txt; meta ' + tdir + '/trajectory.json > ' + op + '-trajectory.json-despues-meta.txt; else echo AUSENTE > ' + op + '-trajectory.json-despues.txt; echo AUSENTE > ' + op + '-trajectory.json-despues-meta.txt; fi; '
        'for n in session trajectory; do '
        'if [ -L "$S/$n.json" ]; then echo ENLACE > ' + op + '-$n-forma-despues.txt; echo ENLACE > ' + op + '-$n-contenido-despues.txt; '
        'elif [ -e "$S/$n.json" ]; then echo ARCHIVO > ' + op + '-$n-forma-despues.txt; cat "$S/$n.json" > ' + op + '-$n-contenido-despues.txt; '
        'else echo AUSENTE > ' + op + '-$n-forma-despues.txt; echo AUSENTE > ' + op + '-$n-contenido-despues.txt; fi; done')
    return ("sh", script)

def _bl_link_steps(kind):
    steps = [("env", {"PATH": FAKE}), NEW, run("preview", "live", "start", "--mode", "manual", "--root-dir", "root")]
    for op, sp, tp in _bl_link_ops():
        steps.append(_bl_link_setup(op, kind, sp, tp))
        if op == "start":
            steps.append(wait(1.02))
            steps.append(run("preview", "live", "start", "--mode", "manual", "--root-dir", "root"))
        elif op == "status":
            steps.append(run("preview", "live", "status", "--root-dir", "root"))
        elif op == "push":
            steps.append(wait(1.02))
            steps.append(run("preview", "live", "push", "--root-dir", "root"))
        else:
            steps.append(run("preview", "live", "stop", "--root-dir", "root"))
        steps.append(_bl_link_after(op, kind))
    return steps

def _bl_norm_id(text):
    return re.sub(r'<id \d+>', '<id>', text)

def _blood_fields(text):
    out = {}
    for line in text.splitlines():
        s = line.strip().rstrip(",")
        if ":" not in s: continue
        k, v = s.split(":", 1)
        k = k.strip().strip('"')
        if not k or " " in k: continue
        out.setdefault(k, []).append(v.strip().strip('"'))
    return out

def _blood_logs_done(pl, blg):
    return (len(pl) == len(blg) and
        all(pa == ba and pc == 0 for (pa, pc, _, _), (ba, _, _, _) in zip(pl, blg)) and
        all(bc == 0 for _, bc, _, _ in blg))

def _blood_preview_paths(blg, bf, mark):
    session_dirs = sorted({k[:-len("/session.json")] for k in bf if k.startswith("<WORK>/root/blender/live/") and k.endswith("/session.json")})
    bundle_dirs = sorted({k[:-len("/manifest.json")] for k in bf if k.startswith("<WORK>/root/blender/quick/") and k.endswith("/manifest.json")})
    if len(session_dirs) != 1 or not bundle_dirs: return False
    sdir = session_dirs[0]
    manifests = {f"{d}/manifest.json" for d in bundle_dirs}
    summaries = {f"{d}/summary.json" for d in bundle_dirs}
    dirs = set(bundle_dirs)
    for i, (_, rc, out, err) in enumerate(blg):
        if rc != 0: return False
        text = out + err
        if mark in text or "/home/fuera/" in text or "/home/roto/" in text: return False
        f = _blood_fields(text)
        for v in f.get("_session_dir", []):
            if v != sdir: return False
        for v in f.get("_session_path", []):
            if v != f"{sdir}/session.json": return False
        for v in f.get("_trajectory_path", []):
            if v != f"{sdir}/trajectory.json": return False
        for v in f.get("trajectory_path", []):
            if v != "trajectory.json": return False
        for key in ("manifest_path", "current_manifest_path", "_manifest_path"):
            for v in f.get(key, []):
                if v not in manifests: return False
        for key in ("bundle_dir", "current_bundle_dir", "_bundle_dir"):
            for v in f.get(key, []):
                if v not in dirs: return False
        for key in ("summary_path", "current_summary_path", "_summary_path"):
            for v in f.get(key, []):
                if v != "summary.json" and v not in summaries: return False
        if i >= 1 and (f.get("_session_dir") != [sdir] or f.get("_session_path") != [f"{sdir}/session.json"]):
            return False
    return True

# What is left out of the comparison, by variant and step (the first preview live start is init-start):
#   step         direct / chain                         broken
#   new          -                                      -
#   init-start   -                                      -
#   start        trajectory_path, _session_path,         trajectory_path, _session_path,
#                _trajectory_path                       _trajectory_path
#   status       _trajectory_path (Blood may omit it)   -
#   push         trajectory_path, _session_path,         trajectory_path, _session_path,
#                _trajectory_path                       _trajectory_path
#   stop         _trajectory_path (Blood may omit it)   -
# Only the value of a listed field is replaced by <LINK>; every other line is compared.
BL_LINK_FIELDS = ("trajectory_path", "_session_path", "_trajectory_path")

def _bl_link_plan(kind, step):
    if step in ("new", "init-start"): return (), False
    if step in ("start", "push"): return BL_LINK_FIELDS, False
    if kind != "broken" and step in ("status", "stop"): return ("_trajectory_path",), True
    return (), False

def _bl_link_norm(text, fields=()):
    out = []
    for l in text.splitlines(keepends=True):
        for field in fields:
            if re.match(r'^\s*' + re.escape(field) + r':', l):
                l = re.sub(r'^(\s*' + re.escape(field) + r':)[^\r\n]*', r'\1 <LINK>', l)
                break
        out.append(l)
    return ''.join(out)

def _bl_field_lines(text, field):
    return sum(1 for l in text.splitlines() if re.match(r'^\s*' + re.escape(field) + r':', l))

def _bl_drop_one_field_line(text, field):
    out, dropped = [], False
    for l in text.splitlines(keepends=True):
        if not dropped and re.match(r'^\s*' + re.escape(field) + r':', l):
            dropped = True; continue
        out.append(l)
    return ''.join(out)

def _bl_summary_parts(text):
    lines, blocks, current = [], [], None
    for l in text.splitlines(keepends=True):
        if current is not None:
            if l.startswith('  '):
                current.append(l); continue
            blocks.append(''.join(current)); current = None
        if l.strip() == 'trajectory_summary:':
            current = [l]; continue
        lines.append(l)
    if current is not None: blocks.append(''.join(current))
    return ''.join(lines), blocks

BL_EMPTY_SUMMARY = 'trajectory_summary:\n  step_count: 0\n  recent_steps:\n'

def _bl_link_pair_ok(kind, step, po, pe, bo, be):
    fields, may_miss = _bl_link_plan(kind, step)
    for stdout, ptext, btext in ((True, po, bo), (False, pe, be)):
        pnorm = _bl_link_norm(ptext, fields)
        bnorm = _bl_link_norm(btext, fields)
        if may_miss and stdout:
            if _bl_field_lines(pnorm, "_trajectory_path") != 1: return False
            blood_count = _bl_field_lines(bnorm, "_trajectory_path")
            if blood_count not in (0, 1): return False
            if blood_count == 0:
                # The omitted line may go, but the rest of Python's output keeps its line endings.
                dropped = next(l for l in pnorm.splitlines(keepends=True) if re.match(r'^\s*_trajectory_path:', l))
                if not dropped.endswith('\n'): return False
                pnorm = _bl_drop_one_field_line(pnorm, "_trajectory_path")
        pbase, psum = _bl_summary_parts(pnorm)
        bbase, bsum = _bl_summary_parts(bnorm)
        if pbase != bbase: return False
        if psum != bsum and not (not bsum and all(s == BL_EMPTY_SUMMARY for s in psum)): return False
    return True

def _bl_link_check(kind, py, bl):
    (pl, pf), (blg, bf) = py, bl
    steps = ["new", "init-start"] + [op for op, _, _ in _bl_link_ops()]
    logs_ok = len(pl) == len(blg) == len(steps) and all(
        pa == ba and pc == bc and bc == 0 and _bl_link_pair_ok(kind, step, po, pe, bo, be)
        for step, (pa, pc, po, pe), (ba, bc, bo, be) in zip(steps, pl, blg))
    blood_log_clean = all(BL_MARK not in po and BL_MARK not in pe for _, _, po, pe in blg)
    if not _blood_preview_paths(blg, bf, BL_MARK): return False
    # Blood's outputs of both preview live start runs and of push must carry each path field exactly once, with its value.
    if len(blg) != len(steps): return False
    session_dirs = sorted({k[:-len("/session.json")] for k in bf if k.startswith("<WORK>/root/blender/live/") and k.endswith("/session.json")})
    if len(session_dirs) != 1: return False
    expected_fields = {"trajectory_path": "trajectory.json", "_trajectory_path": f"{session_dirs[0]}/trajectory.json"}
    for step, (_, _, out, _) in zip(steps, blg):
        if step in ("init-start", "start", "push"):
            fields = _blood_fields(out)
            if any(fields.get(key) != [value] for key, value in expected_fields.items()): return False
    expected_seed = (BL_SEED + "\n") if kind != "broken" else "AUSENTE\n"
    expected_local = {
        "start": (BL_START_SESSION, BL_START_TRAJ),
        "push": (BL_PUSH_SESSION, BL_PUSH_TRAJ),
        "status": (BL_SESSION_SEED + "\n", "ENLACE\n"),
        "stop": (BL_STOP_SESSION, "ENLACE\n"),
    }
    local_keys = {f for f in (set(pf) | set(bf)) if '/root/blender/live/' in f and (f.endswith('/session.json') or f.endswith('/trajectory.json'))}
    known = set(local_keys)
    expected_traj_link = {"direct": "<BOX>/home/fuera/trajectory.json", "chain": "<BOX>/home/fuera/trajectory-mid.json", "broken": "<BOX>/home/roto/trajectory.json"}[kind]
    ok = logs_ok and blood_log_clean
    for f in local_keys:
        if f.endswith('/session.json'):
            ok = ok and _bl_norm_id(bf.get(f, "")) == BL_STOP_SESSION
            if kind == "broken":
                ok = ok and _bl_norm_id(pf.get(f, "")) == BL_STOP_SESSION
        elif f.endswith('/trajectory.json'):
            ok = ok and pf.get(f) == bf.get(f) == "-> " + expected_traj_link
    for op, sp, tp in _bl_link_ops():
        for name in ("session", "trajectory"):
            tag = f"{op}-{name}.json"
            tkey = ("<BOX>/home/roto/" if kind == "broken" else "<BOX>/home/fuera/") + name + ".json"
            known.add(tkey)
            for sfx in ("antes.txt", "despues.txt", "antes-meta.txt", "despues-meta.txt"):
                known.add(f"<WORK>/{tag}-{sfx}")
            ok = ok and pf.get(f"<WORK>/{tag}-antes.txt") == bf.get(f"<WORK>/{tag}-antes.txt") == expected_seed
            ok = ok and bf.get(f"<WORK>/{tag}-despues.txt") == expected_seed
            before_meta = bf.get(f"<WORK>/{tag}-antes-meta.txt")
            ok = ok and pf.get(f"<WORK>/{tag}-antes-meta.txt") == before_meta
            ok = ok and before_meta is not None and bf.get(f"<WORK>/{tag}-despues-meta.txt") == before_meta
            if op in ("status", "stop"):
                ok = ok and pf.get(f"<WORK>/{tag}-despues.txt") == expected_seed
                ok = ok and pf.get(f"<WORK>/{tag}-despues-meta.txt") == before_meta
            if kind != "broken":
                ok = ok and before_meta.startswith("600 ")
                ok = ok and pf.get(tkey) == bf.get(tkey) == BL_SEED + "\n"
            else:
                ok = ok and before_meta == "AUSENTE\n" and tkey not in pf and tkey not in bf
        for name, linked in (("session", sp), ("trajectory", tp)):
            for sfx in ("forma-antes.txt", "forma-despues.txt", "contenido-despues.txt"):
                known.add(f"<WORK>/{op}-{name}-{sfx}")
            before_form = bf.get(f"<WORK>/{op}-{name}-forma-antes.txt")
            after_form = bf.get(f"<WORK>/{op}-{name}-forma-despues.txt")
            ok = ok and pf.get(f"<WORK>/{op}-{name}-forma-antes.txt") == before_form
            ok = ok and before_form == ("ENLACE\n" if linked else "ARCHIVO\n")
            expected_form = "ENLACE\n" if (name == "trajectory" and op in ("status", "stop")) else "ARCHIVO\n"
            ok = ok and after_form == expected_form
            if op in ("status", "stop"):
                ok = ok and pf.get(f"<WORK>/{op}-{name}-forma-despues.txt") == after_form
            content = bf.get(f"<WORK>/{op}-{name}-contenido-despues.txt", "")
            expected_content = expected_local[op][0 if name == "session" else 1]
            ok = ok and BL_MARK not in content and _bl_norm_id(content) == expected_content
            if op == "status" or (op == "stop" and (name == "trajectory" or kind == "broken")):
                ok = ok and pf.get(f"<WORK>/{op}-{name}-contenido-despues.txt") == content
    mark_ok = not any(BL_MARK in v for k, v in bf.items() if isinstance(v, str) and k.startswith("<WORK>/") and k not in known)
    rest_ok = all(pf.get(f) == bf.get(f) for f in (set(pf) | set(bf)) - known)
    return ok and mark_ok and rest_ok

for _kind, _title in (("direct", "live session direct links"),
                      ("chain", "live session chained links"),
                      ("broken", "live session broken links")):
    CASES.append((_title, _bl_link_steps(_kind)))
    ACCEPTED[_title] = ("Blood treats session and trajectory links as absent and replaces them whole on write",
                        (lambda k: lambda py, bl: _bl_link_check(k, py, bl))(_kind))

def _bl_folder_steps():
    return [("env", {"PATH": FAKE}),
        ["scene", "new", "-n", "Escena", "-o", "p1/s.json"],
        ("sh", 'mkdir -p disk1/.cli-anything disk2/previews; ln -s "$PWD/disk1/.cli-anything" p1/.cli-anything; ln -s "$PWD/disk2/previews" disk1/.cli-anything/previews'),
        wait(1.02),
        ["--project", "p1/s.json", "preview", "capture"],
        wait(1.02),
        ["--project", "p1/s.json", "preview", "live", "start", "--mode", "manual"],
        ("sh", 'S=$(ls -d disk2/previews/blender/live/* | head -1); mkdir -p real-session; mv "$S" real-session/sesion; ln -s "$PWD/real-session/sesion" "$S"; test -L "$S"'),
        ["--project", "p1/s.json", "preview", "live", "status"],
        ["--project", "p1/s.json", "object", "add", "cone"],
        wait(1.02),
        ["--project", "p1/s.json", "preview", "live", "push"],
        ["--project", "p1/s.json", "preview", "live", "status"],
        ["--project", "p1/s.json", "preview", "live", "stop"],
        ["--project", "p1/s.json", "preview", "live", "status"],
        ["--project", "p1/s.json", "preview", "latest"]]
def _bl_strip_traj(text):
    t = re.sub(r'("trajectory_path": )"[^"]*"', r'\1"<TRAJ>"', str(text))
    return re.sub(r'(?m)^(\s*trajectory_path: ).*$', r'\1<TRAJ>', t)

def _bl_folder_check(py, bl):
    (pl, pf), (blg, bf) = py, bl
    logs_ok = len(pl) == len(blg) and all(
        pa == ba and pc == bc and bc == 0 and _bl_strip_traj(po) == _bl_strip_traj(bo) and _bl_strip_traj(pe) == _bl_strip_traj(be)
        for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, blg))
    files_ok = set(pf) == set(bf) and all(_bl_strip_traj(pf[k]) == _bl_strip_traj(bf[k]) for k in pf)
    seen_log = 0
    for _, _, out, err in blg:
        for line in (out + err).splitlines():
            s = line.strip()
            if s.startswith("trajectory_path:"):
                if s != "trajectory_path: trajectory.json": return False
                seen_log += 1
    seen_file = 0
    for k, v in bf.items():
        if not isinstance(v, str) or not k.startswith("<WORK>/"): continue
        for line in v.splitlines():
            if '"trajectory_path"' in line:
                if '"trajectory_path": "trajectory.json"' not in line: return False
                seen_file += 1
    session_path = "<WORK>/real-session/sesion/session.json"
    traj_path = "<WORK>/real-session/sesion/trajectory.json"
    if session_path not in bf or traj_path not in bf: return False
    try:
        session = json.loads(bf[session_path])
        traj = json.loads(bf[traj_path])
    except Exception:
        return False
    if session.get("trajectory_path") != "trajectory.json" or session.get("status") != "stopped": return False
    if traj.get("software") != "blender" or traj.get("recipe") != "quick": return False
    return logs_ok and files_ok and seen_log >= 6 and seen_file >= 1

CASES.append(("linked preview folders and live session", _bl_folder_steps()))
CASES.append(("live status with a file as root", [("write", "notes.txt", "x")] + bare("preview", "live", "status", "--root-dir", "notes.txt")))


# A link in the folder tree is skipped by Blood when it looks for a bundle.
def _bl_preview_link_steps(kind):
    q = ".cli-anything/previews/blender/quick"
    if kind == "twoloop":
        setup = f'ln -s .. {q}/loop; ln -s .. {q}/loop2'
    elif kind == "single":
        setup = f'mkdir -p .cli-anything/previews/blender/otra; mv {q}/*_quick .cli-anything/previews/blender/otra/; ln -s .. {q}/loop'
    else:
        setup = f'mkdir -p .cli-anything/previews/blender/otra; mv {q}/*_quick .cli-anything/previews/blender/otra/; ln -s ../otra {q}/arch'
    return [("env", {"PATH": FAKE}), NEW, run("camera", "add"), run("light", "add", "sun"), run("preview", "capture"), ("sh", setup), run("preview", "latest")]

for _kind, _title in (("twoloop", "preview latest with two links to a parent folder"),
                      ("single", "preview latest with one link to a parent folder"),
                      ("arch", "preview latest with a linked folder next to quick")):
    CASES.append((_title, _bl_preview_link_steps(_kind)))
ACCEPTED["linked preview folders and live session"] = ("Blood stores trajectory_path as trajectory.json", _bl_folder_check)

# Poller logs the harness owns: a direct, chained or broken link is replaced by an own file before the poller starts.
BL_LOG_MARK = "marca-secreta-blender-log-5a18"
BL_LOG_SEED = '{"marca": "marca-secreta-blender-log-5a18"}'

def _bl_log_steps(kind):
    if kind == "broken":
        setup = 'mkdir -p "$HOME/roto"; rm -f "$HOME/roto/poller-log.json"; target="$HOME/roto/poller-log.json"'
    else:
        setup = 'mkdir -p "$HOME/fuera"; printf \'%s\\n\' \'' + BL_LOG_SEED + '\' > "$HOME/fuera/poller-log.json"; chmod 600 "$HOME/fuera/poller-log.json"; touch -t 200101010000 "$HOME/fuera/poller-log.json"; target="$HOME/fuera/poller-log.json"'
        if kind == "chain":
            setup += '; rm -f "$HOME/fuera/poller-log-mid.json"; ln -s "$HOME/fuera/poller-log.json" "$HOME/fuera/poller-log-mid.json"; target="$HOME/fuera/poller-log-mid.json"'
    before = (setup + '; S=$(ls -d root/blender/live/* | head -1); rm -f "$S/poller.log"; ln -s "$target" "$S/poller.log"; '
        'meta() { stat -c \'%a %Y\' "$1" 2>/dev/null || stat -f \'%Lp %m\' "$1"; }; '
        'if [ -e "$HOME/fuera/poller-log.json" ]; then cat "$HOME/fuera/poller-log.json" > log-antes.txt; meta "$HOME/fuera/poller-log.json" > log-antes-meta.txt; else echo AUSENTE > log-antes.txt; echo AUSENTE > log-antes-meta.txt; fi; '
        '(test -L "$S/poller.log" && echo ENLACE || echo ARCHIVO) > log-forma-antes.txt')
    after = ('S=$(ls -d root/blender/live/* | head -1); '
        'meta() { stat -c \'%a %Y\' "$1" 2>/dev/null || stat -f \'%Lp %m\' "$1"; }; '
        'if [ -e "$HOME/fuera/poller-log.json" ]; then cat "$HOME/fuera/poller-log.json" > log-despues.txt; meta "$HOME/fuera/poller-log.json" > log-despues-meta.txt; else echo AUSENTE > log-despues.txt; echo AUSENTE > log-despues-meta.txt; fi; '
        'if [ -L "$S/poller.log" ]; then echo ENLACE > log-forma-despues.txt; echo ENLACE > log-local.txt; else echo ARCHIVO > log-forma-despues.txt; cat "$S/poller.log" > log-local.txt; fi')
    return [("env", {"PATH": FAKE}), NEW,
        run("preview", "live", "start", "--mode", "manual", "--root-dir", "root"),
        ("sh", before),
        wait(1.02),
        J + P + ["preview", "live", "start", "--source-poll-ms", "250", "--root-dir", "root"],
        wait(0.9),
        J + P + ["preview", "live", "stop", "--root-dir", "root"],
        wait(0.4),
        ("sh", after)]

def _bl_log_check(kind, py, bl):
    (pl, pf), (blg, bf) = py, bl
    def strip(text):
        return strip_extra_start(text)[0]
    logs_ok = len(pl) == len(blg) and all(
        pa == ba and pc == bc and bc == 0 and strip(po) == strip(bo) and strip(pe) == strip(be)
        for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, blg))
    if not _blood_preview_paths(blg, bf, BL_LOG_MARK): return False
    target_key = ("<BOX>/home/roto/poller-log.json" if kind == "broken" else "<BOX>/home/fuera/poller-log.json")
    expected_seed = (BL_LOG_SEED + "\n") if kind != "broken" else "AUSENTE\n"
    meta_ok = (pf.get("<WORK>/log-antes.txt") == bf.get("<WORK>/log-antes.txt") == expected_seed and
        pf.get("<WORK>/log-antes-meta.txt") == bf.get("<WORK>/log-antes-meta.txt") and
        bf.get("<WORK>/log-despues.txt") == expected_seed and bf.get("<WORK>/log-despues-meta.txt") == bf.get("<WORK>/log-antes-meta.txt"))
    if kind != "broken":
        meta_ok = meta_ok and bf.get("<WORK>/log-antes-meta.txt", "").startswith("600 ")
        meta_ok = meta_ok and bf.get(target_key) == BL_LOG_SEED + "\n"
    else:
        meta_ok = meta_ok and bf.get("<WORK>/log-antes-meta.txt") == "AUSENTE\n" and target_key not in bf
    session_dirs = sorted({k[:-len("/session.json")] for k in bf if k.startswith("<WORK>/root/blender/live/") and k.endswith("/session.json")})
    if len(session_dirs) != 1: return False
    def start_markers_once(text):
        found = re.findall(r'(?m)^\s*"?(process_start|process_start_pid)"?\s*:', text)
        return found.count("process_start") == 1 and found.count("process_start_pid") == 1
    # Blood writes both markers in stdout of the JSON stop and in session.json: each must be there once.
    markers_ok = (start_markers_once("".join(out for _, _, out, _ in blg)) and
        start_markers_once(bf.get(f"{session_dirs[0]}/session.json", "")))
    log_key = f"{session_dirs[0]}/poller.log"
    log_keys_b = sorted(k for k in bf if k.endswith("/poller.log"))
    log_keys_p = sorted(k for k in pf if k.endswith("/poller.log"))
    log_ok = log_keys_b == [log_key] and log_keys_p == log_keys_b and bf.get(log_key) == ""
    form_ok = bf.get("<WORK>/log-forma-antes.txt") == pf.get("<WORK>/log-forma-antes.txt") == "ENLACE\n" and bf.get("<WORK>/log-forma-despues.txt") == "ARCHIVO\n" and bf.get("<WORK>/log-local.txt") == ""
    book = {f"<WORK>/{n}" for n in ("log-antes.txt", "log-despues.txt", "log-antes-meta.txt", "log-despues-meta.txt", "log-forma-antes.txt", "log-forma-despues.txt", "log-local.txt")}
    doc_keys = {f"<WORK>/root/blender/live/s-<id {i}>-quick/poller.log" for i in range(1, 10)}
    known = book | {target_key} | set(log_keys_b) | (doc_keys & (set(pf) | set(bf)))
    mark_ok = not any(BL_LOG_MARK in v for k, v in bf.items() if isinstance(v, str) and k.startswith("<WORK>/") and k not in book and k not in log_keys_b)
    rest_ok = all(strip(pf.get(f, "")) == strip(bf.get(f, "")) for f in (set(pf) | set(bf)) - known)
    return logs_ok and meta_ok and markers_ok and log_ok and form_ok and mark_ok and rest_ok

for _kind, _title in (("direct", "poller log direct link"),
                      ("chain", "poller log chained link"),
                      ("broken", "poller log broken link")):
    CASES.append((_title, _bl_log_steps(_kind)))
    ACCEPTED[_title] = ("Blood replaces the poller log link with its own file",
                        (lambda k: lambda py, bl: _bl_log_check(k, py, bl))(_kind))
