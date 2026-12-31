"""OBS scene collections are JSON files; commands edit a project given by --project or opened with project new -o."""
import json
from _checks import interactive_not_ported, answers_describe

BINARY = "head"
COMMON_MASKS = []
MASKS = []
IDS = []

def both(*a): return [list(a), ["--json", *a]]
P = ["--project", "p.json"]
on = lambda *a: [P + list(a), ["--json", *P + list(a)]]
saved = lambda *a: [["--dry-run", *P + list(a)], ["--dry-run", "--json", *P + list(a)]]
NEW = ["project", "new", "-o", "p.json"]
NEWJ = ["--json", *NEW]

def file(path="p.json", **kw): return ("write", path, json.dumps(kw))

CASES = [
    ("help", [["--help"], ["--version"], ["nope"], ["project", "--help"], ["scene", "--help"], ["source", "--help"], ["filter", "--help"], ["audio", "--help"],
        ["transition", "--help"], ["output", "--help"], ["session", "--help"], ["project", "new", "--help"], ["project", "open", "--help"],
        ["scene", "add", "--help"], ["source", "transform", "--help"], ["filter", "add", "--help"], ["audio", "monitor", "--help"],
        ["transition", "add", "--help"], ["output", "settings", "--help"], ["session", "status", "--help"], ["project"], ["scene"], ["source"], ["filter"], ["audio"], ["transition"], ["output"], ["session"]]),
    ("interactive", [[], ["--json"], ["repl"]]),
    ("usage", [["project", "open"], ["project", "open", "a", "b"], ["scene", "remove"], ["scene", "remove", "x"], ["scene", "remove", "1.5"],
        ["source", "add"], ["source", "add", "nope"], ["source", "add", "color", "--scene", "x"], ["source", "add", "color", "--position"],
        ["filter", "add"], ["filter", "add", "nope"], ["filter", "add", "gain", "--source", "x"], ["audio", "add", "--type", "nope"],
        ["audio", "add", "--volume", "x"], ["audio", "volume"], ["audio", "volume", "0", "x"], ["audio", "monitor", "0"], ["audio", "monitor", "0", "nope"],
        ["transition", "add"], ["transition", "add", "nope"], ["transition", "duration", "0"], ["output", "streaming", "--service", "nope"],
        ["output", "recording", "--format", "avi"], ["output", "recording", "--quality", "max"], ["output", "settings", "--width", "x"],
        ["source", "set", "0", "opacity"], ["project", "save", "a", "b"], ["-x"], ["--project"], ["--project", "p.json"]]),
    ("no project", [
        ["project", "info"], ["--json", "project", "info"], ["project", "json"], ["--json", "project", "json"], ["project", "save"], ["--json", "project", "save"],
        ["scene", "list"], ["--json", "scene", "list"], ["scene", "add"], ["--json", "scene", "add", "-n", "x"], ["scene", "remove", "0"], ["--json", "scene", "remove", "0"],
        ["scene", "duplicate", "0"], ["--json", "scene", "duplicate", "0"], ["scene", "set-active", "0"], ["--json", "scene", "set-active", "0"],
        ["source", "list"], ["--json", "source", "list"], ["source", "add", "color"], ["--json", "source", "add", "color"], ["source", "remove", "0"],
        ["source", "duplicate", "0"], ["source", "set", "0", "name", "x"], ["source", "transform", "0"],
        ["filter", "list"], ["--json", "filter", "list"], ["filter", "add", "gain"], ["--json", "filter", "add", "gain"], ["filter", "remove", "0"], ["filter", "set", "0", "db", "1"],
        ["filter", "list-available"], ["--json", "filter", "list-available"], ["filter", "list-available", "-c", "audio"], ["filter", "list-available", "-c", "video"], ["filter", "list-available", "-c", "x"], ["filter", "list-available", "-c", ""],
        ["audio", "list"], ["--json", "audio", "list"], ["audio", "add"], ["--json", "audio", "add"], ["audio", "remove", "0"], ["audio", "volume", "0", "1"], ["audio", "mute", "0"], ["audio", "unmute", "0"], ["audio", "monitor", "0", "none"],
        ["transition", "list"], ["--json", "transition", "list"], ["transition", "add", "fade"], ["--json", "transition", "add", "fade"], ["transition", "remove", "0"], ["transition", "set-active", "0"], ["transition", "duration", "0", "100"],
        ["output", "info"], ["--json", "output", "info"], ["output", "presets"], ["--json", "output", "presets"], ["output", "streaming"], ["--json", "output", "streaming"], ["output", "recording"], ["output", "settings"],
        ["session", "status"], ["--json", "session", "status"], ["session", "undo"], ["--json", "session", "undo"], ["session", "redo"], ["--json", "session", "redo"], ["session", "history"], ["--json", "session", "history"],
        # pre-parse errors win over "no project"
        ["source", "add", "color", "--setting", "sin_igual"], ["--json", "source", "add", "color", "--setting", "sin_igual"],
        ["source", "add", "color", "--position", "1"], ["--json", "source", "add", "color", "--position", "1"],
        ["source", "add", "color", "--size", "1"], ["--json", "source", "add", "color", "--size", "1"],
        ["filter", "add", "gain", "--param", "sin_igual"], ["--json", "filter", "add", "gain", "--param", "sin_igual"],
        ["project", "new", "--width", "0"], ["--json", "project", "new", "--height", "0"], ["project", "new", "--fps", "0"], ["project", "new", "--encoder", "x"],
    ]),
    ("project new open save info json", [NEW] + both("project", "open", "p.json") + [P + ["project", "info"], ["--json", *P, "project", "info"], P + ["project", "json"], ["--json", *P, "project", "json"],
        ["--json", "project", "new", "-n", "Otro2", "-o", "nuevo.json"], ["project", "new", "-n", "Otro ñ 🗺", "--width", "1280", "--height", "720", "--fps", "60", "--encoder", "nvenc", "-o", "q.json"],
        ["--json", "project", "new", "-n", "--width", "0", "-o", "z1.json"], ["project", "new", "-o", "z2.json", "--width", "1"], ["project", "new", "-o", "z3.json", "--height", "-1"],
        ["project", "new", "-o", "z4.json", "--fps", "-2"], ["project", "new", "-o", "z5.json", "--encoder", "svt-av1"], ["project", "new", "-o", "z6.json", "--encoder", ""],
        ["--project", "q.json", "project", "save"], ["--json", "--project", "q.json", "project", "save"], ["--project", "q.json", "project", "save", "copia/á.json"],
        ["--json", "--project", "q.json", "project", "save", ""], ["--project", "q.json", "project", "save", "sub/dir/otro.json"], ["project", "open", "q.json"], ["--json", "project", "open", "nada.json"],
        ["project", "open", "copia"], ["--json", "project", "open", "copia"], ["project", "open", ""], ["--json", "project", "open", ""],
        ["--project", "nada.json", "project", "info"], ["--json", "--project", "nada.json", "project", "info"], ["--project", "", "session", "status"],
        ["--json", "--project", "", "session", "status"], ["--project", "p.json", "session", "status"], ["--json", "--project", "p.json", "session", "status"]]),
    ("scenes", [NEW] + saved("scene", "add") + saved("scene", "add", "-n", "BRB") + saved("scene", "add", "-n", "BRB") + saved("scene", "add", "-n", "") + saved("scene", "add", "-n", "ñ 🗺")
        + saved("scene", "add", "-n", "Scene") + on("scene", "list") + on("project", "info") + saved("scene", "duplicate", "0") + saved("scene", "duplicate", "1") + saved("scene", "duplicate", "99")
        + saved("scene", "duplicate", "-1") + saved("scene", "duplicate", "x") + saved("scene", "set-active", "1") + saved("scene", "set-active", "0") + saved("scene", "set-active", "99")
        + saved("scene", "set-active", "-1") + on("scene", "list") + saved("scene", "remove", "0") + saved("scene", "remove", "0") + saved("scene", "remove", "99") + saved("scene", "remove", "-1")
        + on("scene", "list") + [P + ["project", "json"], ["--json", *P, "project", "json"]]),
    ("scene remove last and active", [NEW, P + ["scene", "remove", "0"], ["--json", "--project", "p.json", "scene", "remove", "0"],
        P + ["scene", "add", "-n", "A"], P + ["scene", "add", "-n", "B"], P + ["scene", "set-active", "2"], P + ["scene", "remove", "0"], on("scene", "list"),
        P + ["scene", "set-active", "1"], P + ["scene", "remove", "1"], on("scene", "list"), P + ["scene", "remove", "0"], on("scene", "list")]),
    ("sources", [NEW] + [saved("source", "add", t, "-n", "s-" + t) for t in ("video_capture", "display_capture", "window_capture", "image", "media", "browser", "text", "color", "audio_input", "audio_output", "group", "scene")]
        + saved("source", "add", "color") + saved("source", "add", "color", "-n", "Color Source") + saved("source", "add", "color", "-n", "")
        + saved("source", "add", "browser", "-n", "Web", "-p", "12.5,-3.5", "--size", "800x600", "-S", "url=http://x/y", "-S", "width=640", "-S", "css=body{}", "-S", "x=1.5", "-S", "y=2", "-S", "z=abc", "-S", "n=1e3")
        + saved("source", "add", "color", "-p", "1,2", "--size", "3x4", "-p", "0,0") + saved("source", "add", "color", "--position", "x,2") + saved("source", "add", "color", "--position", "1,y")
        + saved("source", "add", "color", "--size", "x2") + saved("source", "add", "color", "--size", "2.5x3") + saved("source", "add", "color", "--setting", "a=b=c")
        + saved("source", "add", "color", "--setting", "sin_igual") + saved("source", "add", "color", "--setting", "=v") + saved("source", "add", "color", "--setting", "k=")
        + saved("source", "add", "color", "-p", "1_0, .5") + saved("source", "add", "color", "-p", "nan,1") + saved("source", "add", "color", "-p", "inf,1") + saved("source", "add", "color", "--size", "1_000x-5")
        + saved("source", "add", "color", "--size", "0x10") + saved("source", "add", "color", "--size", "10x0") + saved("source", "add", "color", "--scene", "-1") + saved("source", "add", "color", "--scene", "5")
        + on("source", "list") + on("project", "info") + on("scene", "list")
        + saved("source", "duplicate", "0") + saved("source", "duplicate", "1") + saved("source", "duplicate", "99") + saved("source", "duplicate", "-1")
        + saved("source", "remove", "0") + saved("source", "remove", "99") + saved("source", "remove", "-1") + on("source", "list")
        + [P + ["project", "json"], ["--json", *P, "project", "json"]]),
    ("source set transform", [NEW, P + ["source", "add", "browser", "-n", "Web", "-p", "5,6", "--size", "800x600", "-S", "url=x"]]
        + saved("source", "set", "0", "visible", "False") + saved("source", "set", "0", "visible", "TRUE") + saved("source", "set", "0", "visible", "1")
        + saved("source", "set", "0", "visible", "0") + saved("source", "set", "0", "visible", "yes") + saved("source", "set", "0", "visible", " true ")
        + saved("source", "set", "0", "locked", "yes") + saved("source", "set", "0", "locked", "no") + saved("source", "set", "0", "opacity", "0.5")
        + saved("source", "set", "0", "opacity", "0") + saved("source", "set", "0", "opacity", "1.5") + saved("source", "set", "0", "opacity", "nan")
        + saved("source", "set", "0", "opacity", "x") + saved("source", "set", "0", "rotation", "45.5") + saved("source", "set", "0", "rotation", "nan")
        + saved("source", "set", "0", "rotation", "x") + saved("source", "set", "0", "name", "Nuevo ñ") + saved("source", "set", "0", "nope", "x")
        + saved("source", "set", "99", "name", "x") + saved("source", "set", "-1", "name", "x")
        + saved("source", "transform", "0", "-p", "9,10", "--size", "100x200", "--crop", "1,2,3,4", "-r", "-90.5") + on("source", "list")
        + saved("source", "transform", "0", "--crop", "0,0,0,0") + saved("source", "transform", "0", "--crop", "5,-1,0,0") + saved("source", "transform", "0", "--crop", "1,2")
        + saved("source", "transform", "0", "--crop", "1,2,x,4") + saved("source", "transform", "0", "-p", "1") + saved("source", "transform", "0", "-p", "1,2,3")
        + saved("source", "transform", "0", "--size", "10") + saved("source", "transform", "0", "--size", "10x20x30") + saved("source", "transform", "0", "--size", "0x5")
        + saved("source", "transform", "0", "-r", "nan") + saved("source", "transform", "0", "-r", "inf") + saved("source", "transform", "0", "-r", "-1e3")
        + saved("source", "transform", "99", "-r", "1") + saved("source", "transform", "0") + [P + ["project", "json"]]),
    ("filters", [NEW, P + ["source", "add", "color", "-n", "C"], P + ["source", "add", "color", "-n", "D"], P + ["source", "add", "color", "-n", "E", "-s", "0"]]
        + [saved("filter", "add", t) for t in ("color_correction", "chroma_key", "color_key", "lut", "image_mask", "crop_pad", "scroll", "sharpen", "noise_suppress", "gain", "compressor", "noise_gate", "limiter")]
        + saved("filter", "add", "gain", "-n", "Gain") + saved("filter", "add", "gain", "-n", "Gain") + saved("filter", "add", "gain", "-n", "")
        + saved("filter", "add", "color_correction", "-S", "1", "-p", "gamma=0.5", "-p", "contrast=-1.5", "-p", "brightness=0", "-p", "saturation=2.5", "-p", "hue_shift=-45", "-p", "opacity=0.25")
        + saved("filter", "add", "chroma_key", "-p", "key_color_type=blue", "-p", "similarity=500", "-p", "smoothness=100", "-p", "spill=200")
        + saved("filter", "add", "scroll", "-p", "loop=false", "-p", "loop=yes", "-p", "speed_x=1.25", "-p", "loop=0")
        + saved("filter", "add", "color_correction", "-p", "gamma=x") + saved("filter", "add", "color_correction", "-p", "gamma=4") + saved("filter", "add", "color_correction", "-p", "gamma=nan")
        + saved("filter", "add", "chroma_key", "-p", "similarity=0") + saved("filter", "add", "chroma_key", "-p", "similarity=1.5") + saved("filter", "add", "chroma_key", "-p", "similarity=x")
        + saved("filter", "add", "chroma_key", "-p", "key_color_type=red") + saved("filter", "add", "color_key", "-p", "key_color=1.5") + saved("filter", "add", "color_key", "-p", "key_color=12")
        + saved("filter", "add", "gain", "-p", "nope=1") + saved("filter", "add", "gain", "-p", "sin_igual") + saved("filter", "add", "gain", "-S", "9") + saved("filter", "add", "gain", "-s", "9")
        + on("filter", "list") + on("filter", "list", "-S", "1") + on("filter", "list", "-S", "99") + on("filter", "list", "-s", "9") + on("project", "info")
        + saved("filter", "set", "0", "similarity", "600") + saved("filter", "set", "1", "loop", "false") + saved("filter", "set", "1", "db", "-3.5") + saved("filter", "set", "1", "nope", "1")
        + saved("filter", "set", "1", "db", "x") + saved("filter", "set", "1", "db", "100") + saved("filter", "set", "99", "db", "1") + saved("filter", "set", "-1", "db", "1")
        + saved("filter", "remove", "0") + saved("filter", "remove", "99") + saved("filter", "remove", "-1") + on("filter", "list") + [P + ["project", "json"], ["--json", *P, "project", "json"]]),
    ("audio", [NEW] + saved("audio", "add") + saved("audio", "add", "-n", "Mic", "--type", "output", "-d", "dev0", "-v", "1.5") + saved("audio", "add", "-n", "Mic")
        + saved("audio", "add", "-v", "0") + saved("audio", "add", "-v", "3") + saved("audio", "add", "-v", "3.1") + saved("audio", "add", "-v", "-0.1") + saved("audio", "add", "-v", "nan") + saved("audio", "add", "-v", "x")
        + on("audio", "list") + saved("audio", "volume", "0", "0.5") + saved("audio", "volume", "0", "0") + saved("audio", "volume", "0", "3") + saved("audio", "volume", "0", "4")
        + saved("audio", "volume", "0", "nan") + saved("audio", "volume", "99", "1") + saved("audio", "volume", "99", "4") + saved("audio", "mute", "0") + saved("audio", "unmute", "0")
        + saved("audio", "mute", "99") + saved("audio", "monitor", "0", "monitor_only") + saved("audio", "monitor", "0", "monitor_and_output") + saved("audio", "monitor", "0", "none")
        + saved("audio", "monitor", "99", "none") + saved("audio", "remove", "0") + saved("audio", "remove", "99") + saved("audio", "remove", "-1") + on("audio", "list")
        + [P + ["project", "json"], ["--json", *P, "project", "json"]]),
    ("transitions", [NEW] + [saved("transition", "add", t) for t in ("cut", "fade", "swipe", "slide", "stinger", "fade_to_color", "luma_wipe")]
        + saved("transition", "add", "fade") + saved("transition", "add", "fade", "-n", "Fade") + saved("transition", "add", "fade", "-n", "X", "-d", "0")
        + saved("transition", "add", "fade", "-d", "-1") + saved("transition", "add", "fade", "-n", "Y", "-d", "999") + on("transition", "list") + on("project", "info")
        + saved("transition", "set-active", "1") + saved("transition", "set-active", "99") + saved("transition", "set-active", "-1") + on("transition", "list")
        + saved("transition", "duration", "1", "500") + saved("transition", "duration", "1", "0") + saved("transition", "duration", "1", "-1") + saved("transition", "duration", "99", "1") + saved("transition", "duration", "99", "-1")
        + saved("transition", "remove", "0") + saved("transition", "remove", "99") + saved("transition", "remove", "-1") + on("transition", "list")
        + [P + ["project", "json"], ["--json", *P, "project", "json"]]),
    ("output", [NEW] + saved("output", "streaming") + saved("output", "streaming", "--service", "youtube", "--server", "rtmp://x", "--key", "secreto")
        + saved("output", "streaming", "--service", "custom", "--server", "", "--key", "") + saved("output", "streaming", "--service", "nope")
        + saved("output", "recording") + saved("output", "recording", "--path", "/grab", "--format", "mp4", "--quality", "lossless") + saved("output", "recording", "--format", "avi")
        + saved("output", "recording", "--quality", "x") + saved("output", "recording", "--format", "ts", "--quality", "low")
        + saved("output", "settings", "--preset", "nvenc_quality") + saved("output", "settings", "--preset", "nope") + saved("output", "settings", "--width", "1280", "--height", "720", "--fps", "60", "--video-bitrate", "8000", "--audio-bitrate", "192", "--encoder", "x265")
        + saved("output", "settings", "--width", "0") + saved("output", "settings", "--height", "0") + saved("output", "settings", "--fps", "0") + saved("output", "settings", "--video-bitrate", "99")
        + saved("output", "settings", "--audio-bitrate", "31") + saved("output", "settings", "--encoder", "x") + saved("output", "settings", "--preset", "fast", "--encoder", "nvenc")
        + on("output", "info") + on("output", "presets") + [P + ["project", "json"], ["--json", *P, "project", "json"]]),
    ("session dry run autosave", [NEW, P + ["scene", "add", "-n", "A"], on("session", "status"), on("project", "json"),
        ["--dry-run", *P, "scene", "add", "-n", "B"], ["--dry-run", "--json", *P, "scene", "add", "-n", "C"], on("project", "json"),
        ["--dry-run", *P, "project", "save"], ["--dry-run", *P, "output", "streaming", "--service", "youtube"], on("project", "json"),
        P + ["scene", "list"], P + ["output", "streaming"], on("project", "json"),
        P + ["session", "undo"], ["--json", *P, "session", "undo"], P + ["session", "redo"], ["--json", *P, "session", "redo"], P + ["session", "history"], ["--json", *P, "session", "history"]]),
    ("broken files", [("write", "a", ""), ("write", "b", "{"), ("write", "c", "[]"), ("write", "d", '{"scenes": []}'), ("write", "e", '{"version": "1.0"}'),
        ("write", "f", "{\"version\": 1,}"), ("write", "g", "\ufeff{}"), ("write", "h", '"version scenes"'), ("write", "i", "null"), ("write", "j", "5"),
        ("write", "k", "true"), ("sh", "printf '{\\\"version\\\": \\\"1.0\\\", \\\"scenes\\\": []}\\r\\n' > l; printf '\\303(' > m; printf '\\377' > n"),
        ("write", "o", '{"version": "1.0", "scenes": []}')]
        + [step for f in "abcdefghijklmno" for step in both("project", "open", f)]
        + [step for f in "abcdefghijklmno" for step in both("--project", f, "project", "info")]
        + both("project", "open", ".") + both("project", "open", "no-existe")),
    ("large numbers", [NEW, ["project", "new", "-n", "x", "--width", "9223372036854775808", "--height", "18446744073709551617", "--fps", "999999999999999999999999", "-o", "big.json"],
        ["--json", "project", "new", "-n", "x", "--width", "9223372036854775808", "--height", "18446744073709551617", "--fps", "999999999999999999999999", "-o", "big2.json"]]
        + [("write", "p.json", json.dumps({"version": "1.0", "name": "x", "settings": {}, "scenes": [{"id": 0, "name": "S", "sources": []}], "transitions": [], "audio_sources": []})),
           P + ["scene", "add", "-n", "A"], P + ["scene", "set-active", "0"], P + ["transition", "add", "fade", "-d", "999999999999999999999999"],
           on("project", "json"), P + ["output", "settings", "--width", "100000000000000000000000000000"],
           P + ["source", "add", "color", "--size", "9223372036854775808x3"],
           ("write", "bigint.txt", "0"), ("sh", "python3 -c \"print('1'*4301)\" > /dev/null 2>&1 || true")]
        + both("scene", "remove", "9" * 4301) + both("transition", "duration", "0", "9" * 4301)
        + [P + ["source", "add", "color", "--setting", "a=" + "9" * 4301], P + ["project", "json"], ["--json", *P, "project", "json"]]),
    ("read-only and overwrite", [NEW, ("sh", "chmod 444 p.json; cp p.json other.json; ln -s p.json link.json; ln -s other.json olink.json"),
        P + ["project", "save"], ["--json", *P, "project", "save"], P + ["project", "save", "other.json"], ["--json", *P, "project", "save", "other.json"],
        P + ["project", "save", "link.json"], ["--json", *P, "project", "save", "link.json"], P + ["project", "save", "olink.json"], ["--json", *P, "project", "save", "olink.json"],
        P + ["scene", "add", "-n", "X"], ["--json", *P, "scene", "add", "-n", "Y"],
        ("sh", "chmod 644 p.json; chmod 444 other.json"), ["--dry-run", *P, "scene", "add", "-n", "Z"], ["--dry-run", "--json", *P, "scene", "add", "-n", "W"],
        NEW, ["--json", *NEW], ["project", "new", "-o", "p.json"], ["--json", "project", "new", "-o", "p.json"],
        ["project", "new", "-o", "link.json"], ["--json", "project", "new", "-o", "olink.json"],
        ("sh", "ln -s roto.json brokenlink.json"), ["project", "new", "-o", "brokenlink.json"], ["--json", "project", "new", "-o", "brokenlink.json"]]),
]

def dev_stdout_check(python, blood):
    """kit.save_project cannot write /dev/stdout yet (Pending #118): Python's open(w) writes the project there."""
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or len(pl) != 3: return False
    for i, ((pa, pc, po, pe), (ba, bc, bo, be)) in enumerate(zip(pl, bl)):
        if pa != ba: return False
        if i == 0:
            if (pc, po, pe) != (bc, bo, be): return False
        else:
            if pc != 0 or bc != 1 or pe != "": return False
            if po == "" or '"version": "1.0"' not in po: return False
            if "--json" in pa:
                want = '{"error": "[Errno 2] No such file or directory: \'/dev/stdout\'", "type": "file_not_found"}\n'
                if bo != want or be != "": return False
            else:
                if "Created project: untitled" not in po: return False
                if bo != "" or be != "Error: [Errno 2] No such file or directory: '/dev/stdout'\n": return False
    return pf == bf

def non_utf8_arguments(python, blood):
    """Blood refuses a non-UTF-8 argument with UnicodeDecodeError and leaves the project untouched; Python saves it escaped."""
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 1 or len(bl) != 1 or len(pf) != len(bf): return False
    (_, pc, po, pe) = pl[0]
    (_, bc, bo, be) = bl[0]
    if pc != 0 or pe != "" or "\\udcff" not in po: return False
    if bc != 1 or be != "" or bo != '{"error": "Argument is not valid UTF-8", "type": "UnicodeDecodeError"}\n': return False
    def get(files, name):
        for k, v in files.items():
            if k.endswith("/" + name): return v
        return None
    if get(bf, "p.json") != _mkproj(): return False
    return "\\udcff" in (get(pf, "p.json") or "")

def overwrite_check(python, blood):
    """Blood refuses to overwrite an existing regular file (project new -o and project save to another file),
    leaves it as it was, and keeps saving the project's own file through its links."""
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or len(pl) != 21: return False
    refused = {3, 4, 7, 8, 13, 14, 15, 16, 17, 18, 20}
    for i, ((pa, pc, po, pe), (ba, bc, bo, be)) in enumerate(zip(pl, bl)):
        if pa != ba: return False
        if i in refused:
            name = pa[-1]
            if i in (13, 14, 15, 16, 17, 20):
                if pc != 0 or bc != 1: return False
            else:
                if pc != 1 or "PermissionError" not in pe or po != "": return False
            if "--json" in pa:
                want = '{"error": "Output already exists: %s", "type": "file_exists"}\n' % name
                if bo != want or be != "": return False
            else:
                if bo != "" or be != f"Error: Output already exists: {name}\n": return False
        elif (pc, po, pe) != (bc, bo, be):
            return False
    if set(pf) != set(bf): return False
    return all(pf[k] == bf[k] for k in pf)

def _mkproj(**over):
    base = {"version": "1.0", "name": "P",
        "settings": {"output_width": 1920, "output_height": 1080, "fps": 30, "video_bitrate": 6000, "audio_bitrate": 160, "encoder": "x264"},
        "scenes": [{"id": 0, "name": "S", "sources": []}],
        "transitions": [{"name": "Cut", "type": "cut", "duration": 0}],
        "active_scene": 0, "audio_sources": [],
        "streaming": {"service": "twitch", "server": "auto", "key": ""},
        "recording": {"path": "./recordings/", "format": "mkv", "quality": "high"},
        "metadata": {"created": "x", "modified": "y", "software": "obs-cli 1.0"}}
    base.update(over)
    return json.dumps(base)

READ_CMDS = [("project", "info"), ("project", "json"), ("scene", "list"), ("source", "list"), ("filter", "list"), ("audio", "list"),
    ("transition", "list"), ("output", "info"), ("session", "status")]
MUT_CMDS = [("scene", "add"), ("scene", "remove", "0"), ("scene", "duplicate", "0"), ("scene", "set-active", "0"),
    ("source", "add", "color"), ("source", "remove", "0"), ("source", "duplicate", "0"), ("source", "set", "0", "name", "x"),
    ("source", "set", "0", "visible", "1"), ("source", "set", "0", "opacity", "0.5"),
    ("source", "transform", "0", "-p", "1,2", "--size", "3x4", "--crop", "0,0,0,0", "-r", "1"),
    ("filter", "add", "gain"), ("filter", "set", "0", "db", "1"), ("filter", "remove", "0"),
    ("audio", "add"), ("audio", "remove", "0"), ("audio", "volume", "0", "1"), ("audio", "mute", "0"),
    ("transition", "add", "fade"), ("transition", "remove", "0"), ("transition", "set-active", "0"), ("transition", "duration", "0", "1"),
    ("output", "streaming", "--service", "youtube"), ("output", "recording", "--format", "mp4"), ("output", "settings", "--fps", "30")]

def _broken_steps(texts, cmds):
    steps = []
    for text in texts:
        steps.append(("write", "p.json", text))
        for c in cmds:
            steps.append(["--dry-run", *P, *c])
            steps.append(["--dry-run", "--json", *P, *c])
    return steps

_BROKEN_A = [_mkproj(settings=None), _mkproj(settings=[]), _mkproj(scenes=None), _mkproj(scenes={"a": 1}), _mkproj(scenes=5), _mkproj(scenes="ab"),
    _mkproj(scenes=[1, None, "x", {}, {"id": "a", "name": 5, "sources": None}]), _mkproj(scenes=[{"id": 0, "name": "S", "sources": None}]),
    _mkproj(scenes=[{"id": 0, "name": "S", "sources": "ab"}]), _mkproj(scenes=[{"id": 0, "name": "S", "sources": {"a": 1}}]),
    _mkproj(scenes=[{"id": 0, "name": "S", "sources": [1, None, "x", {}]}])]
_BROKEN_B = [_mkproj(scenes=[{"id": 0, "name": "S", "sources": [{"id": 0, "name": "A", "type": "color", "position": "x", "size": {"width": "12", "height": True}, "crop": {"top": "-1", "bottom": 1.5, "left": False, "right": "x"}, "rotation": "z", "opacity": "x", "filters": None, "settings": None}]}]),
    _mkproj(scenes=[{"id": 0, "name": "S", "sources": [{"id": 0, "name": "A", "type": "color", "filters": {"a": 1}}, {"id": 1, "name": "B", "type": "color", "filters": "ab"}, {"id": 2, "name": "C", "type": "color", "filters": [1, None, {"id": "x", "type": "gain", "params": None}, {"type": "nope"}]}]}]),
    _mkproj(transitions=None), _mkproj(transitions={"a": 1}), _mkproj(transitions=[1, None, {}, {"name": 5, "type": "cut", "duration": "x"}]),
    _mkproj(audio_sources=None), _mkproj(audio_sources=[1, None, {}, {"id": "x", "name": 5, "volume": "x", "muted": 1, "monitor": 2, "type": False}]),
    _mkproj(streaming=None, recording=None), _mkproj(streaming=[], recording=5), _mkproj(streaming={"service": 5, "server": [], "key": 5}, recording={"path": 5, "format": [], "quality": {}}),
    _mkproj(active_scene=1), _mkproj(active_scene=-1), _mkproj(active_scene=1.5), _mkproj(active_scene="0"), _mkproj(active_scene=None), _mkproj(active_scene=True),
    _mkproj(name=5, version=None, metadata=[]), _mkproj(metadata=None), _mkproj(metadata={"created": 1})]

CASES += [
    ("broken project members A", _broken_steps(_BROKEN_A, READ_CMDS)),
    ("broken project members B", _broken_steps(_BROKEN_B, READ_CMDS)),
    ("broken project mutations A", _broken_steps(_BROKEN_A, MUT_CMDS)),
    ("broken project mutations B", _broken_steps(_BROKEN_B, MUT_CMDS)),
    ("autosave failures warn", [NEW, P + ["scene", "add", "-n", "A"],
        ("write", "p.json", _mkproj(metadata=None)), P + ["scene", "add", "-n", "B"], ["--json", *P, "scene", "add", "-n", "C"],
        ("write", "p.json", _mkproj(metadata=[])), P + ["scene", "add", "-n", "D"], ["--json", *P, "scene", "add", "-n", "E"],
        ("write", "p.json", '{"version": "1.0", "name": "x", "settings": {}, "scenes": [{"id": 0, "name": "S", "sources": []}]}'),
        P + ["scene", "add", "-n", "F"], ["--json", *P, "scene", "add", "-n", "G"],
        ("write", "p.json", _mkproj(metadata={"created": 1})), P + ["scene", "add", "-n", "H"], ["--json", *P, "scene", "add", "-n", "I"]]),
    ("paths and devices", [NEW, ("sh", "mkdir copia; ln -s p.json link.json"),
        ["--dry-run", "--project", "p.json", "project", "save", "copia"], ["--dry-run", "--json", "--project", "p.json", "project", "save", "copia"],
        ["--dry-run", "--project", "p.json", "project", "save", "copia/"], ["--dry-run", "--json", "--project", "p.json", "project", "save", "copia/"],
        ["--dry-run", "--project", "p.json", "project", "save", "./p.json"], ["--dry-run", "--json", "--project", "p.json", "project", "save", "sub/../p.json"],
        ["--dry-run", "--project", "p.json", "project", "save", "link.json"], ["--dry-run", "--json", "--project", "p.json", "project", "save", "link.json"],
        ["project", "new", "-o", "~/tilde.json"], ["--json", "project", "new", "-o", "~/tilde2.json"],
        ["project", "new", "-o", "sub/../dos.json"], ["project", "new", "-o", ""], ["--json", "project", "new", "-o", ""],
        ["project", "new", "-o", "/dev/null"], ["--json", "project", "new", "-o", "/dev/null"],
        ["project", "new", "-o", "/dev/full"], ["--json", "project", "new", "-o", "/dev/full"],
        ["--project", "p.json", "project", "save", "/dev/null"], ["--json", "--project", "p.json", "project", "save", "/dev/null"],
        ["--dry-run", "--project", "p.json", "project", "save", "/dev/full"], ["--dry-run", "--json", "--project", "p.json", "project", "save", "/dev/full"],
        ["--project", "p.json", "project", "save", "/dev/stdout"], ["--json", "--project", "p.json", "project", "save", "/dev/stdout"],
        ("sh", "mkfifo tubo; (cat tubo > tubo.out & echo $! > tubo.pid)"),
        ["project", "new", "-o", "tubo"],
        ("sh", "i=0; while [ $i -lt 200 ] && [ \"$(grep -c version tubo.out 2>/dev/null)\" != \"1\" ]; do i=$((i+1)); sleep 0.05; done; kill $(cat tubo.pid) 2>/dev/null || true; rm -f tubo.pid"),
        ["--project", "p.json", "project", "save", "tubo"], ["--json", "--project", "p.json", "project", "save", "tubo"]]),
    ("dev stdout target", [NEW, ["project", "new", "-o", "/dev/stdout"], ["--json", "project", "new", "-o", "/dev/stdout"]]),
    ("--describe", [["--describe"]]),
    ("json huge int", [("write", "p.json", '{"version": "1.0", "scenes": [], "x": ' + "9" * 4301 + '}'), ("write", "q.json", '{"version": "1.0", "scenes": [{"id": 0, "name": "S", "sources": [], "big": -' + "9" * 4301 + '}]}')]
        + both("project", "open", "p.json") + both("--project", "p.json", "project", "info") + both("project", "open", "q.json")
        + [("write", "r.json", '{"version": "1.0", "scenes": [], "x": ' + "9" * 4300 + '}'), ["--project", "r.json", "project", "json"], ["--json", "--project", "r.json", "project", "json"]]),
    ("option forms and empty values", [NEW, P + ["project", "new", "-n", "", "-h", "720", "-w", "1280", "-n", "otra"],
        ["project", "new", "-n", "ñ\n🗺\t\"q\"", "-o", "q.json"], P + ["scene", "add", "--name", ""], P + ["scene", "add", "-n", "x", "-n", "y"],
        P + ["audio", "add", "-n", "", "-d", "", "-v", "0"], P + ["transition", "add", "fade", "-n", ""], P + ["filter", "add", "gain", "-n", ""],
        P + ["source", "add", "color", "-n", "", "-p", "1,2", "--size", "3x4"],
        ("stdin", "texto por stdin\n"), P + ["scene", "list"], ["--json", *P, "scene", "list"],
        ("stdin", None), ["--project", "q.json", "--json", "project", "info"],
        ["--json", P + ["project", "info"]] if False else ["--json", "--project", "q.json", "project", "info"]]),
    ("odd ids", [
        ("write", "p.json", _mkproj(scenes=[{"id": 1.0, "name": "A", "sources": []}, {"id": 0.5, "name": "B", "sources": []}], active_scene=0)),
        P + ["scene", "add", "-n", "C"], P + ["scene", "duplicate", "0"],
        ("write", "p.json", _mkproj(scenes=[{"id": 2.5, "name": "A", "sources": []}])), P + ["scene", "add", "-n", "C"],
        ("write", "p.json", _mkproj(scenes=[{"id": "a", "name": "A", "sources": []}])), P + ["scene", "add", "-n", "C"],
        ("write", "p.json", _mkproj(scenes=[{"id": None, "name": "A", "sources": []}])), P + ["scene", "duplicate", "0"],
        ("write", "p.json", _mkproj(scenes=[{"id": [1], "name": "A", "sources": []}])), P + ["scene", "add", "-n", "C"],
        ("write", "p.json", _mkproj(scenes=[{"id": 0, "name": "S", "sources": [{"id": 1.0, "name": "A"}, {"id": 0.5, "name": "B"}]}])),
        P + ["source", "add", "color", "-n", "C"], P + ["source", "duplicate", "0"],
        ("write", "p.json", _mkproj(scenes=[{"id": 0, "name": "S", "sources": [{"id": "a", "name": "A"}]}])), P + ["source", "add", "color", "-n", "C"],
        ("write", "p.json", _mkproj(scenes=[{"id": 0, "name": "S", "sources": [{"id": None, "name": "A"}]}])), P + ["source", "duplicate", "0"],
        ("write", "p.json", _mkproj(audio_sources=[{"id": 1.0, "name": "A"}, {"id": 0.5, "name": "B"}])), P + ["audio", "add", "-n", "Mic"],
        ("write", "p.json", _mkproj(audio_sources=[{"id": [1], "name": "A"}])), P + ["audio", "add", "-n", "Mic"],
        ("write", "p.json", _mkproj(scenes=[{"id": 0, "name": "S", "sources": [{"id": 0, "name": "A", "type": "color", "filters": [{"id": 1.0, "name": "F"}, {"id": 0.5, "name": "G"}]}]}])), P + ["filter", "add", "gain"],
        ("write", "p.json", _mkproj(scenes=[{"id": 0, "name": "S", "sources": [{"id": 0, "name": "A", "type": "color", "filters": [{"id": None, "name": "F"}]}]}])), P + ["filter", "add", "gain"],
    ]),
    ("source set non-object", [
        ("write", "p.json", _mkproj(scenes=[{"id": 0, "name": "S", "sources": "ab"}])),
        P + ["source", "set", "0", "name", "x"], ["--json", *P, "source", "set", "1", "name", "y"],
        ("write", "p.json", _mkproj(scenes=[{"id": 0, "name": "S", "sources": [1, None, "x", {}]}])),
        P + ["source", "set", "0", "name", "x"], P + ["source", "set", "1", "visible", "1"],
        P + ["source", "set", "2", "opacity", "0.5"], P + ["source", "set", "0", "name", "x"],
    ]),
    ("broken message details", [
        ("write", "p.json", _mkproj(scenes=[{"id": 0, "name": "A", "sources": []}, {"id": 1, "name": "B", "sources": []}], active_scene="x")),
        P + ["scene", "remove", "0"], ["--json", *P, "scene", "remove", "0"],
        ("write", "p.json", _mkproj(scenes=[{"id": 0, "name": "A", "sources": []}, {"id": 1, "name": "B", "sources": []}], active_scene=None)),
        P + ["scene", "remove", "0"],
        ("write", "p.json", _mkproj(scenes=[{"id": 0, "name": 5, "sources": []}])),
        P + ["scene", "duplicate", "0"], ["--json", *P, "scene", "duplicate", "0"],
        ("write", "p.json", _mkproj(scenes=[{"id": 0, "name": "A", "sources": [{"id": 0, "name": "A", "type": "color", "crop": [1]}]}])),
        P + ["source", "transform", "0", "--crop", "1,2,3,4"],
        ("write", "p.json", _mkproj(scenes=[{"id": 0, "name": "A", "sources": [{"id": 0, "name": "A", "type": "color", "crop": [[1], [2]]}]}])),
        P + ["source", "transform", "0", "--crop", "1,2,3,4"],
        ("write", "p.json", _mkproj(scenes=[{"id": 0, "name": "A", "sources": [{"id": 0, "name": "A", "type": "color", "crop": [["top", "5"], ["bottom", 2]]}]}])),
        P + ["source", "transform", "0", "--crop", "1,2,3,4"],
        ("write", "p.json", _mkproj(scenes=[{"id": 0, "name": "A", "sources": [{"id": 0, "name": "A", "type": "color", "crop": [None]}]}])),
        P + ["source", "transform", "0", "--crop", "1,2,3,4"],
        ("write", "p.json", _mkproj(scenes=[{"id": 0, "name": "A", "sources": [{"id": 0, "name": "A", "type": "color", "crop": [{"a": 1}]}]}])),
        P + ["source", "transform", "0", "--crop", "1,2,3,4"],
    ]),
    ("non-UTF-8 arguments", [
        ("write", "p.json", _mkproj()),
        ["--json", *P, "scene", "add", "-n", "A\udcffB"],
    ]),
]

ACCEPTED = {
    "--describe": ("Blood answers --describe with its own description; Python's Click has no such option", answers_describe("cli-anything-obs-studio")),
    "interactive": (
        "Blood refuses the interactive mode and has no repl command",
        interactive_not_ported("cli-anything-obs-studio"),
    ),
    "dev stdout target": ("kit.save_project cannot write /dev/stdout yet (Pending #118); Python writes the project there", dev_stdout_check),
    "read-only and overwrite": (
        "Blood refuses to overwrite existing regular files, and keeps the project's own file working through links",
        overwrite_check,
    ),
    "non-UTF-8 arguments": (
        "Blood refuses non-UTF-8 argument bytes before opening or changing anything; Python saves them escaped",
        non_utf8_arguments,
    ),
}

IO = {"plain": ["output", "presets"], "json": ["--json", "output", "presets"], "bad": ["nope"]}
