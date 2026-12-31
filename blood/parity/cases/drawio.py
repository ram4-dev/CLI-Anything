import atexit, json, pathlib, re, shutil, sys
from tmpdir import mkdtemp
from _checks import interactive_not_ported
from _drawio import without_app
# Stand-ins for the app. They note how they were called in the working folder.
FAKES = pathlib.Path(mkdtemp("drawio-fakes-")); atexit.register(shutil.rmtree, FAKES)
# A PATH with no program at all, for cases that expect the app not to be installed.
EMPTY = FAKES / "empty"; EMPTY.mkdir()
NO_APP = ("env", {"PATH": str(EMPTY)})
IDS = [r"\b(?:v|e|diagram)_\d{15,}"]
MASKS = [(r"session_\d{10}\b", "session_<NOW>"), (r'(timestamp"?: )\d{10}\.\d+', r"\1<NOW>"), (r"tmp[a-z0-9_]{8}\.drawio", "tmp<RANDOM>.drawio"), (re.escape(str(FAKES)), "<FAKES>")]

both = lambda *a: [list(a), ["--json", *a]]
on = lambda f, *a: [["--project", f, *a], ["--json", "--project", f, *a]]
p = lambda *a: on("d.drawio", *a)
one = lambda *a: ["--project", "d.drawio", *a]
js = lambda *a: ["--json", "--project", "d.drawio", *a]
see = one("project", "xml")

# As the app writes it: a wrapped shape, a connector label, a compressed page, a comment, references, no indentation.
REAL = '''<?xml version="1.0" encoding="UTF-8"?>
<!-- made by hand -->
<mxfile host="Electron" modified="2024-05-01T10:00:00.000Z" agent="5.0 (Macintosh)" version="24.2.5" type="device" pages="2"><diagram id="abc" name="Página 1 &amp; más"><mxGraphModel dx="1114.5" dy="775" grid="0" gridSize="10" pageWidth="827" pageHeight="1169" math="0" shadow="0"><root><mxCell id="0" /><mxCell id="1" parent="0" /><mxCell id="a" value="&lt;b&gt;Año&lt;/b&gt;&lt;br&gt;🗺&#10;x" style="rounded=1; html=1;;fillColor=#fff;ellipse;fillColor=#000" vertex="1" parent="1"><mxGeometry x="-40.5" y="1e2" width="120" height="60" as="geometry" /></mxCell><object label="Obj" id="o1" owner="me"><mxCell style="text" vertex="1" parent="1"><mxGeometry width="10" height="10" as="geometry"/></mxCell></object><object label="In" id="o2"><mxCell id="deep" style="a=b" vertex="1" parent="1"/></object><mxCell id="b" vertex="1" parent="1"/><mxCell id="e1" value="" edge="1" parent="1" source="a" target="b"><mxGeometry relative="1" as="geometry"><Array as="points"><mxPoint x="1" y="2"/></Array></mxGeometry></mxCell><mxCell id="e2" edge="1" source="ghost" target="b" parent="1"/><mxCell id="g" parent="1"/>text<!-- c --></root></mxGraphModel></diagram><diagram name="Two">  </diagram></mxfile>'''
ONE = REAL.split('<diagram name="Two">')[0] + "</mxfile>"
page = lambda cells: f'<mxfile><diagram><mxGraphModel><root>{cells}</root></mxGraphModel></diagram></mxfile>'
TIMEOUT = 20
BROKEN = {
    "empty": "", "blank": " \n ", "text": "hello world", "json": '{"a": 1}', "cut": ONE[:900], "tag": ONE[:700] + "<", "mismatch": ONE.replace("</root>", "</rot>"),
    "ampersand": page("<mxCell id='a' value='a & b'/>"), "less": page("<mxCell id='a' value='a < b'/>"), "nbsp": page("\n<mxCell id='a'/>&nbsp;"), "twice": page("<mxCell id='é' id='b'/>"),
    "control": page("<mxCell id='\x01'/>"), "after": ONE + "\n<x/>", "charref": page("&#0;"), "prefix": page("<x:a/>"), "entity": "<!DOCTYPE a [<!ENTITY b 'c'>]>" + ONE[40:], "cdata": "<a><![CDATA[x", "comment": "<a><!-- x -- y --></a>",
    "late": "\n" + ONE, "bytes": ONE.encode()[:300] + b"\xff" + ONE.encode()[300:], "encoding": ONE.replace("UTF-8", "klingon"), "binary": b"\x89PNG\r\n\x1a\n\0\0", "crlf": ONE[:600].replace("><", ">\r\n<") + "<",
}
SHAPED = {"no pages": "<mxfile/>", "other root": "<svg><g/></svg>", "no model": "<mxfile><diagram>7V1bc6M4</diagram></mxfile>", "no root": "<mxfile><diagram><mxGraphModel/></diagram></mxfile>", "bad number": page("<mxCell id='a' vertex='1'><mxGeometry x='wide' y='1_0' width=' 5 ' height='-Infinity'/></mxCell>")}

def fake(name, body, program="draw.io", mode=0o755):
    f = FAKES / name / program; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(body); f.chmod(mode)
    return ("env", {"PATH": f"{FAKES / name}:/usr/bin:/bin"})
NOTE = '#!/bin/sh\nfor a in "$@"; do echo "[$a]"; done >> calls.txt\n'
works = fake("works", NOTE + 'cat "$2" > drawn.xml; cp "$2" "$4"\n')
second = fake("second", NOTE + 'echo "$0" >> calls.txt; echo x > "$4"\n', "drawio")
fails = fake("fails", "#!/bin/sh\nprintf 'line 1\\r\\nbad ñ\\n' >&2; exit 3\n")
long = fake("long", "#!/bin/sh\ni=0; while [ $i -lt 200 ]; do printf 'ñ%s ' $i; i=$((i+1)); done; exit 0\n")
killed = fake("killed", "#!/bin/sh\nkill -9 $$\n")
pretends = fake("pretends", "#!/bin/sh\necho 'codec not installed' >&2; exit 1\n")
exits126 = fake("exits126", "#!/bin/sh\necho 'cannot execute binary file' >&2; exit 126\n")
not_program = fake("format", "\0\0garbage")
not_executable = fake("plain", NOTE, mode=0o644)
not_executable = ("env", {"PATH": f"{FAKES / 'plain'}:{EMPTY}"})  # nothing else on PATH can be found either

CASES = [
    ("help everywhere", [["--help"], *[[*g.split(), "--help"] for g in ("project", "shape", "connect", "page", "export", "session", "project new", "project open", "project save", "project info", "project xml", "project presets", "shape add", "shape remove", "shape list", "shape label", "shape move", "shape resize", "shape style", "shape info", "shape types", "connect add", "connect remove", "connect label", "connect style", "connect list", "connect styles", "page add", "page remove", "page rename", "page list", "export render", "export formats", "session status", "session undo", "session redo", "session save-state", "session list")]]),
    ("usage errors", [["project"], ["nope"], ["shape", "nope"], ["shape", "remove"], ["shape", "move", "a"], ["shape", "move", "a", "--x", "1"], ["shape", "move", "a", "--x", "wide", "--y", "1"], ["shape", "add", "a", "b"], ["shape", "add", "--page", "1.5"], ["shape", "add", "--lable", "x"], ["project", "new", "--preset", "A4"], ["connect", "add", "a"], ["connect", "add", "a", "b", "--style", "zigzag"],
        ["page", "remove", "-1"], ["page", "remove", "x"], ["page", "rename", "0"], ["export", "render"], ["export", "render", "x", "-f", "gif"], ["export", "render", "x", "--crop=1"], ["session", "list", "extra"], ["--project"], ["-z"], ["project", "save", "a", "b"], ["project", "new", "--width", "1+"], ["project", "new", "--width", "++1"], ["project", "new", "--width", "1__0"], ["shape", "add", "--x", ""]]),
    ("tables", both("project", "presets") + both("shape", "types") + both("connect", "styles") + both("export", "formats")),
    ("without a project", [s for c in (["project", "save"], ["project", "save", "x.drawio"], ["project", "info"], ["project", "xml"], ["shape", "add"], ["shape", "remove", "a"], ["shape", "list"], ["shape", "label", "a", "b"], ["shape", "move", "a", "--x", "1", "--y", "2"], ["shape", "resize", "a", "-w", "1", "-h", "2"], ["shape", "style", "a", "b", "c"], ["shape", "info", "a"], ["connect", "add", "a", "b"], ["connect", "remove", "a"], ["connect", "label", "a", "b"], ["connect", "style", "a", "b", "c"], ["connect", "list"], ["page", "add"], ["page", "remove", "0"], ["page", "rename", "0", "x"], ["page", "list"], ["export", "render", "x.png"]) for s in both(*c)]
        + [["--project", "", "project", "info"], ["--session", "", "session", "status"]]),
    ("new projects", both("project", "new") + [["project", "new", "--preset", x, "-o", f"{x.replace(':', '_')}.drawio"] for x in ("letter", "a4", "a3", "16:9", "4:3", "square", "custom")]
        + [["--json", "project", "new", "--width", "300", "-o", "deep/er/ñ 🗺.drawio"], ["project", "new", "--width", "0", "--height", "-5", "--output", "z.drawio"], ["project", "new", "--width", " +1_000 ", "--height", "99999999999999999999999", "-o", "./deep/../big.drawio"], ["project", "new", "-o", ""], ["project", "new", "-o", "z.drawio", "--preset", "a4"]]),
    ("places that can't be written", [("write", "file", "x"), ("write", "dir/x", "x"), ("write", "real.drawio", ONE)] + both("project", "new", "-o", "dir") + both("project", "new", "-o", "file/x.drawio") + both("project", "new", "-o", "file/a/b/x.drawio") + both("project", "new", "-o", "/nope/x.drawio") + both("project", "new", "-o", "dir/") + on("real.drawio", "project", "save", "dir") + on("real.drawio", "export", "render", "dir", "-f", "xml", "--overwrite")),
    ("a diagram from start to end", [["project", "new", "-o", "d.drawio"], one("shape", "add", "rounded", "--label", "Start"), js("shape", "add", "diamond", "-l", "¿Seguir?", "--x", "-20.5", "--y", "1e3"), one("connect", "add", "{id 2}", "{id 3}", "-l", "sí"), js("connect", "add", "{id 3}", "{id 2}", "--style", "curved"), see,
        *p("shape", "list"), *p("connect", "list"), *p("project", "info"), *p("session", "status"), one("shape", "move", "{id 2}", "--x", "5", "--y", "6"), js("shape", "resize", "{id 3}", "-w", "7.25", "-h", "8"), one("shape", "style", "{id 2}", "fillColor", "#ff0000"), js("connect", "style", "{id 4}", "endArrow", ""), one("connect", "label", "{id 5}", "vuelta"), one("shape", "info", "{id 2}"),
        js("page", "add", "--name", "Otra"), one("shape", "add", "note", "--page", "1"), one("page", "rename", "1", "Notas"), *p("page", "list"), see, one("connect", "remove", "{id 4}"), one("shape", "remove", "{id 2}"), see, js("page", "remove", "0"), *p("project", "info")]),
    ("shape add", [["project", "new", "-o", "d.drawio"], *[one("shape", "add", t, "--id", t) for t in ("rectangle", "rounded", "ellipse", "diamond", "triangle", "hexagon", "cylinder", "cloud", "parallelogram", "process", "document", "callout", "note", "actor", "text")],
        *p("shape", "add", "--id", "k"), one("shape", "add", "star", "--id", "raw"), js("shape", "add", "a=1;b", "--id", "raw2"), one("shape", "add", "", "--id", ""), js("shape", "add", "--id", ""), one("shape", "add", "--id", "é🗺", "-l", "<b>\"q\" & 'r'</b>\n\ttab ñ"), one("shape", "add", "--id", "0"),
        js("shape", "add", "--id", "n", "--x", "nan", "--y", "-inf", "-w", "1e400", "-h", "-0"), one("shape", "add", "--id", "m", "--x", ".5", "--y", "5.", "-w", "1_0.2_5", "-h", " 1E-7 "), js("shape", "add", "--id", "big", "--x", "123456789012345678901234", "--y", "0.1", "-w0.30000000000000004"), see, *p("shape", "list")]),
    ("shapes of a file of the app", [("write", "d.drawio", ONE), *p("shape", "list"), *p("shape", "info", "a"), *p("shape", "info", "1"), *p("shape", "info", "g"), *p("shape", "info", "deep"), *p("shape", "info", "e1"), *p("connect", "list"), *p("page", "list"), *p("project", "info"), *p("project", "open", "d.drawio"), see, *p("session", "status")]),
    ("changing shapes", [("write", "d.drawio", ONE), *p("shape", "label", "a", "nuevo & <ñ>"), *p("shape", "label", "deep", ""), *p("shape", "move", "a", "--x", "1", "--y", "-2.5"), *p("shape", "resize", "a", "--width", "0", "--height", "1e16"), *p("shape", "style", "a", "fillColor", "red"), *p("shape", "style", "deep", "new", "x=y"), *p("shape", "style", "g", "", ""), *p("shape", "style", "a", "rounded", ""), *p("shape", "label", "1", "layer"), see]),
    ("changing one that isn't there", [("write", "d.drawio", ONE), *p("shape", "label", "no", "x"), ("write", "d.drawio", ONE), *p("shape", "move", "no", "--x", "1", "--y", "2"), *p("shape", "move", "b", "--x", "1", "--y", "2"), *p("shape", "resize", "no", "-w", "1", "-h", "2"), *p("shape", "resize", "b", "-w", "1", "-h", "2"), *p("shape", "remove", "no"), *p("shape", "info", "no"), *p("shape", "style", "no", "a", "b"), *p("connect", "label", "no", "x"), *p("connect", "style", "no", "a", "b"), *p("connect", "remove", "no"), *p("shape", "remove", "deep"), *p("shape", "remove", "")]),
    ("removing a missing shape drops its connectors", [("write", "d.drawio", ONE), one("shape", "remove", "ghost"), one("connect", "list")]),
    ("style of a missing shape leaves the file alone", [("write", "d.drawio", ONE), one("shape", "style", "no", "a", "b"), one("shape", "add", "--id", "a"), one("connect", "add", "a", "no"), one("project", "info")]),
    ("connectors", [("write", "d.drawio", ONE), *[one("connect", "add", "a", "b", "--style", s, "--id", s) for s in ("straight", "orthogonal", "curved", "entity-relation")], *p("connect", "add", "no", "b"), *p("connect", "add", "a", "no"), *p("connect", "add", "a", "b", "--id", "e1"), *p("connect", "add", "a", "a", "--id", ""), one("connect", "add", "deep", "1", "--label", "é"), *p("connect", "label", "e1", "nuevo"), *p("connect", "style", "e1", "strokeColor", "#0f0"), *p("connect", "list"), js("connect", "remove", "e1"), one("shape", "remove", "b"), *p("connect", "list"), one("connect", "remove", "a"), see]),
    ("pages", [["project", "new", "-o", "d.drawio"], *p("page", "remove", "0"), *p("page", "add"), one("page", "add", "--name", "", "--width", "5", "--height", "-6"), js("page", "add", "--name", "é 🗺 \"&\"", "--width", "99999999999999999999"), *p("page", "list"), *p("page", "rename", "9", "x"), one("page", "rename", "2", ""), one("page", "rename", "--", "-1", "last"), one("page", "rename", "--", "-9", "x"), *p("page", "remove", "7"), one("page", "remove", "--", "-2"), one("page", "remove", "--", "-9"), one("page", "remove", "99999999999999999999"), js("page", "remove", "--", "-99999999999999999999"), js("page", "remove", "1"), *p("page", "list"), see]),
    ("commands on other pages", [["project", "new", "-o", "d.drawio"], one("page", "add"), one("shape", "add", "--id", "a", "--page", "1"), one("shape", "add", "--id", "b", "--page", "-1"), one("shape", "add", "--id", "a"), one("connect", "add", "a", "b", "--id", "e", "--page", "1"), *p("shape", "list", "--page", "1"), *p("shape", "list"), *p("connect", "list", "--page", "-1"), *p("shape", "info", "b"), *p("shape", "info", "b", "--page", "1"),
        *[s for c in (["shape", "add"], ["shape", "add", "--id", "q"], ["shape", "list"], ["shape", "info", "a"], ["shape", "remove", "a"], ["shape", "label", "a", "x"], ["shape", "move", "a", "--x", "1", "--y", "1"], ["shape", "resize", "a", "-w", "1", "-h", "1"], ["shape", "style", "a", "b", "c"], ["connect", "add", "a", "b"], ["connect", "list"], ["connect", "remove", "e"], ["connect", "label", "e", "x"], ["connect", "style", "e", "b", "c"]) for s in p(*c, "--page", "2")], one("shape", "list", "--page", "-3"), one("shape", "list", "--page", "99999999999999999999"), one("connect", "remove", "e", "--page", "1"), one("shape", "remove", "a", "--page", "1"), see]),
    ("a compressed page", [("write", "d.drawio", REAL), *p("page", "list"), *p("project", "info"), *p("project", "open", "d.drawio"), *p("shape", "list"), *p("shape", "list", "--page", "1"), *p("page", "add", "--name", "kept"), *p("page", "rename", "1", "é"), *p("page", "remove", "1"), *p("session", "status")]),
    ("saving elsewhere", [("write", "d.drawio", ONE), *p("project", "save"), one("project", "save", "copy/one.drawio"), js("project", "save", "{WORK}/copy//./two.drawio"), one("project", "save", ""), js("project", "new", "-o", "third.drawio"), one("project", "new"), one("project", "open", "third.drawio"), ("write", "sub/d.drawio", ONE), ["--project", "sub/../sub/d.drawio", "shape", "label", "a", "x"]]),
    ("dry run", [("write", "d.drawio", ONE), ["--dry-run", *one("shape", "add", "--id", "z")], ["--dry-run", *js("shape", "remove", "a")], ["--dry-run", *one("page", "add")], ["--dry-run", *one("shape", "remove", "no")], ["--dry-run", *one("project", "save", "saved.drawio")], one("project", "info")]),
    ("opening what isn't there", [("write", "dir/x", "x")] + both("project", "open", "no.drawio") + both("project", "open", "dir") + both("project", "open", "") + both("project", "open", "/dev/null") + both("project", "open", "dir/x/y")),
    ("opening broken files", [("write", f"{n}.drawio", t) for n, t in BROKEN.items()] + [s for n in BROKEN for s in both("project", "open", f"{n}.drawio")]),
    ("files of another shape", [("write", f"{n}.drawio", t) for n, t in SHAPED.items()] + [s for n in SHAPED for s in both("project", "open", f"{n}.drawio")] + [s for n in SHAPED for c in (["project", "info"], ["session", "status"], ["shape", "list"], ["shape", "add", "--id", "z"], ["page", "list"], ["page", "remove", "0"], ["page", "rename", "0", "x"], ["page", "add"], ["project", "xml"]) for s in on(f"{n}.drawio", *c)]),
    ("other encodings", [("write", "l1.drawio", page("<mxCell id='a' value='ñ' vertex='1'/>").join(["<?xml version='1.0' encoding='ISO-8859-1'?>", ""]).encode("latin-1")), ("write", "u16.drawio", ("<?xml version='1.0' encoding='UTF-16'?>" + page("<mxCell id='a' value='ñ🗺' vertex='1'/>")).encode("utf-16")), ("write", "bom.drawio", "\ufeff" + ONE)] + [s for f in ("l1", "u16", "bom") for s in on(f + ".drawio", "shape", "label", "a", "ñ2") + on(f + ".drawio", "shape", "list")]),
    ("namespaces and mixed text", [("write", "d.drawio", '<m:mxfile xmlns:m="urn:m" xmlns="urn:d" xml:lang="es"><diagram a="1"/> t </m:mxfile>'), *p("project", "xml"), *p("project", "save"), *p("shape", "list")]),
    ("export as xml", [("write", "d.drawio", ONE), *p("export", "render", "out/x.xml", "-f", "xml"), one("export", "render", "out/x.xml", "-f", "xml", "--overwrite"), js("export", "render", "", "-f", "xml"), one("export", "render", "d.drawio", "--format", "xml", "--overwrite", "--page", "7", "--scale", "2")]),
    ("export without the app", [NO_APP, ("write", "d.drawio", ONE), one("export", "render", "a.png"), js("export", "render", "b/c.d.png", "-f", "svg"), js("export", "render", "noext", "-f", "pdf"), one("export", "render", ".hidden", "-f", "vsdx"), one("export", "render", "d.png"), ("write", "there.png", "x"), *p("export", "render", "there.png"), one("export", "render", "there.png", "--overwrite"), one("export", "render", "", "--overwrite"), one("export", "render", "dir/", "--overwrite"), ("write", "file", "x"), *p("export", "render", "file/x.png"), not_executable, one("export", "render", "e.png")]),
    ("export with the app", [works, ("write", "d.drawio", ONE), one("export", "render", "a.png"), js("export", "render", "b/a.svg", "-f", "svg", "--page", "2", "--scale", "1.5", "--width", "800", "--height", "-1", "--transparent", "--crop"), *p("export", "render", "a.png"), one("export", "render", "a.png", "--overwrite", "--scale", "1e-7", "--page", "0"), js("export", "render", "ñ 🗺/x.pdf", "--format", "pdf", "--scale", "3"), one("export", "render", "v.vsdx", "-f", "vsdx"), second, one("export", "render", "second.png")]),
    ("the app fails", [("write", "d.drawio", ONE), ("write", "file", "x"), fails, *p("export", "render", "a.png"), long, *p("export", "render", "a.png"), killed, *p("export", "render", "a.png"), pretends, one("export", "render", "a.png"), js("export", "render", "b.png"), works, *p("export", "render", "file/a.png"), *p("export", "render", "file/b/a.png")]),
    ("undo and redo", both("session", "undo") + both("session", "redo") + [("write", "d.drawio", ONE), one("shape", "add", "--id", "z"), *p("session", "undo"), *p("session", "redo"), *p("session", "status")]),
    ("session records", both("session", "status") + both("session", "list") + [("write", "d.drawio", ONE), ["--session", "uno", "session", "save-state"], ["--json", "--session", "dos ñ", "--project", "d.drawio", "session", "save-state"], ["--session", "uno", "session", "status"], ["--session", "a//./b/../c", "session", "save-state"], ["--session", "{WORK}/abs", "session", "save-state"], ["--session", "x" * 260, "session", "save-state"], ["--session", "uno", "--project", "d.drawio", "session", "save-state"], *both("session", "list"), ["session", "save-state"]]),
    ("session records of others", [("write", "../home/.drawio-cli/sessions/" + n, t) for n, t in {"a.json": '{"timestamp": 5, "x": [1, {"y": null}], "z": {"w": 1.0}}', "b.json": '{"timestamp": 7.5, "ñ": "é", "big": 123456789012345678901}', "c.json": "{broken", "d.txt": "{}", "e.json/x": "", "f.json": "", ".g.json": '{"timestamp": 9}', "h.json": "{}"}.items()] + both("session", "list")),
    ("a home that can't be used", [("write", "../home/.drawio-cli", "x")] + both("session", "list") + both("session", "save-state")),
    # Accepted differences, one thing each.
    ("--project that isn't there", on("no.drawio", "project", "info") + on("no.drawio", "nope")),
    ("--project that is broken", [("write", "json.drawio", '{"a": 1}')] + on("json.drawio", "project", "info")),
    ("one bad session record", [("write", "../home/.drawio-cli/sessions/a.json", "[1]"), ("write", "../home/.drawio-cli/sessions/b.json", '{"timestamp": 1}')] + both("session", "list")),
    ("export without the app over another diagram", [NO_APP, ("write", "d.drawio", ONE), ("write", "other.drawio", "<mxfile/>"), *p("export", "render", "other.png")]),
    ("an app that isn't a program", [("write", "d.drawio", ONE), not_program, *p("export", "render", "z.png")]),
    ("an app that exits 126 saying it cannot execute binary file", [("write", "d.drawio", ONE), exits126, one("export", "render", "z.png"), js("export", "render", "z2.png")]),
    ("interactive mode", [[], ["repl"]]),
]
CASES = without_app(CASES)
def only_steps(python, blood, changed, n, files_same=True):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != n or len(bl) != n or (files_same and pf != bf): return False
    return all(a[0] == b[0] and (i in changed or a == b) for i, (a, b) in enumerate(zip(pl, bl)))

NOT_FOUND = "Project file not found: <WORK>/no.drawio"
def missing_project(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if not only_steps(python, blood, {0, 1}, 4): return False
    return pl[0][1:] == (1, "", f"CRASH FileNotFoundError: {NOT_FOUND}\n") and bl[0][1:] == (1, "", f"Error: {NOT_FOUND}\n") \
        and pl[1][1:] == (1, "", f"CRASH FileNotFoundError: {NOT_FOUND}\n") \
        and bl[1][1:] == (1, '{"error": "%s", "type": "file_not_found"}\n' % NOT_FOUND, "")

def broken_project(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if not only_steps(python, blood, {0, 1}, 2): return False
    msg = "not well-formed (invalid token): line 1, column 0"
    return pl[0][1:] == (1, "", f"CRASH xml.etree.ElementTree.ParseError: {msg}\n") and bl[0][1:] == (1, "", f"Unexpected error: {msg}\n") \
        and pl[1][1:] == (1, "", f"CRASH xml.etree.ElementTree.ParseError: {msg}\n") \
        and bl[1][1:] == (1, '{"error": "%s", "type": "unexpected"}\n' % msg, "")

def bad_session_record(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if not only_steps(python, blood, {0, 1}, 2): return False
    return pl[0][1:] == (1, "", "Unexpected error: 'list' object has no attribute 'get'\n") \
        and bl[0][1:] == (0, "Sessions (1):\n[0]\n  timestamp: 1\n", "") \
        and pl[1][1:] == (1, '{"error": "\'list\' object has no attribute \'get\'", "type": "unexpected"}\n', "") \
        and bl[1][1:] == (0, '[\n  {\n    "timestamp": 1\n  }\n]\n', "")

def fallback_over_diagram(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if not only_steps(python, blood, {0, 1}, 2, files_same=False): return False
    hint = "draw.io desktop app is not installed. Install it with:\n  macOS:   brew install --cask drawio\n  Linux:   snap install drawio\n  Windows: winget install JGraph.Draw"
    expected = {"action": "export_fallback", "drawio_file": "<WORK>/other.drawio", "target_output": "other.png", "target_format": "png",
                "note": "draw.io CLI not found. Open the .drawio file in draw.io to export manually.", "install_hint": hint}
    plain = "Exported to: <WORK>/other.drawio\naction: export_fallback\ndrawio_file: <WORK>/other.drawio\ntarget_output: other.png\ntarget_format: png\n" \
            f"note: {expected['note']}\ninstall_hint: {hint}\n"
    if pl[0][1:] != (0, plain, "") or bl[0][1:] != (1, "", "Error: Output file already exists: <WORK>/other.drawio. Use --overwrite to replace.\n"): return False
    if pl[1][1:] != (0, json.dumps(expected, indent=2, ensure_ascii=False) + "\n", "") \
        or bl[1][1:] != (1, '{"error": "Output file already exists: <WORK>/other.drawio. Use --overwrite to replace.", "type": "file_exists"}\n', ""): return False
    if pf.keys() != bf.keys() or pf["<WORK>/d.drawio"] != bf["<WORK>/d.drawio"] or "<!-- made by hand -->" not in bf["<WORK>/d.drawio"] or bf["<WORK>/other.drawio"] != "<mxfile/>": return False
    pother = pf["<WORK>/other.drawio"]
    if not (pother.startswith("<?xml version='1.0' encoding='utf-8'?>\n<mxfile") and 'name="Página 1 &amp; más"' in pother and "<mxGraphModel" in pother): return False
    return {k: v for k, v in pf.items() if k != "<WORK>/other.drawio"} == {k: v for k, v in bf.items() if k != "<WORK>/other.drawio"}

def not_a_program(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 2 or len(bl) != 2 or pf != bf or any(a[0] != b[0] for a, b in zip(pl, bl)): return False
    if pl == bl: return True
    def unblood(step): return step[:2] + tuple(x.replace("Unknown error 8", "Exec format error") if isinstance(x, str) else x for x in step[2:])
    return [unblood(b) for b in bl] == pl and any("Unknown error 8" in x for b in bl for x in b[2:] if isinstance(x, str))

ACCEPTED = {
    "--project that isn't there": ("Python prints a traceback, even with --json", missing_project),
    "--project that is broken": ("Python prints a traceback, even with --json", broken_project),
    "one bad session record": ("Python lists nothing if one record is damaged", bad_session_record),
    "export without the app over another diagram": ("Python overwrites the other diagram", fallback_over_diagram),
    "interactive mode": ("not ported", interactive_not_ported("cli-anything-drawio")),
}
if sys.platform != "darwin":
    # On macOS Blood reports Python's exact ENOEXEC error (see the adapter), so there is no difference to accept.
    ACCEPTED["an app that isn't a program"] = ("Blood hands it to sh, which fails with other words", not_a_program)

IO = {"plain": ["export", "formats"], "json": ["--json", "export", "formats"], "bad": ["nope"]}
