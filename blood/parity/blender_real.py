#!/usr/bin/env python3
"""Renders the same small scene with real Blender through the Python harness and the Blood port, and compares pixels;
then checks that each one finds the preview bundles the other made. Needs `blender` on PATH:
  tools/py.sh python parity/blender_real.py"""
import json, os, pathlib, shutil, subprocess, sys, tempfile, time
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / 'tools')); from py_iso import ensure; ensure()
ROOT = pathlib.Path(__file__).resolve().parent.parent; BLENDER = shutil.which("blender") or sys.exit("no blender on PATH")
box = pathlib.Path(tempfile.mkdtemp(prefix="blender-real-", dir="/tmp")).resolve(); (box / "home").mkdir()
env = {"PATH": f"{pathlib.Path(BLENDER).parent}:/usr/bin:/bin", "HOME": str(box / "home"), "TMPDIR": str(box), "LANG": "en_US.UTF-8", "PYTHONPATH": str(ROOT.parent / "blender/agent-harness"), "PYTHONDONTWRITEBYTECODE": "1"}
CLI = {"python": [sys.executable, "-m", "cli_anything.blender.blender_cli"], "blood": [str(ROOT / "dist/cli-anything-blender")]}
def cli(impl, *args, project="s.json"):
    p = subprocess.run(CLI[impl] + ["--json", "--project", project, *args], cwd=box, env=env, capture_output=True, text=True)
    if p.returncode: sys.exit(f"{impl} {args}: {p.stdout}{p.stderr}")
    return json.loads(p.stdout)
def pixels(path):
    """Size and compressed pixels: the other chunks hold the date and the render time."""
    b = pathlib.Path(path).read_bytes(); at, out = 8, []
    while at < len(b):
        n = int.from_bytes(b[at:at + 4], "big"); kind = b[at + 4:at + 8]
        if kind in (b"IHDR", b"IDAT"): out.append(b[at + 8:at + 8 + n])
        at += n + 12
    return b"".join(out)
def check(what, ok): print("✔" if ok else "✖", what); failed.append(what) if not ok else None
failed = []
def build(impl, project):
    subprocess.run(CLI[impl] + ["scene", "new", "-n", "Real", "-rx", "160", "-ry", "120", "--engine", "EEVEE", "--samples", "8", "-o", project], cwd=box, env=env, check=True, capture_output=True)
    for a in ("object add plane -s 8,8,1", "object add monkey -n Mona -l 0,0,1.2 -r 0,0,30", "object add torus -l 2,1,0.5", "material create -n Rojo -c 0.8,0.05,0.05 --roughness 0.3", "material assign 0 1", "modifier add subdivision_surface -o 1 -p render_levels=1",
              "modifier add bevel -o 2 -p width=0.02", "light add sun -r 40,0,30 -w 3", "camera add -l 6.5,-6.5,4.75 -r 63,0,46 -f 45 --active", "animation keyframe 1 1 location 0,0,1.2", "animation keyframe 1 20 location 0,0,3"): cli(impl, *a.split(), project=project)
def picture(impl, project, name, *extra):
    r = cli(impl, "render", "execute", name, *extra, project=project); shutil.move(r["script_path"], box / f"{name}.py")
    p = subprocess.run([BLENDER, "--background", "--python-exit-code", "9", "--python", str(box / f"{name}.py")], env=env, capture_output=True, text=True)
    if p.returncode: sys.exit(f"Blender refused the script of {impl}:\n{p.stdout[-1500:]}{p.stderr[-1500:]}")
    return pixels(box / name)
for impl in CLI: build(impl, f"{impl}.json")
a, b = picture("python", "python.json", "python.png"), picture("blood", "blood.json", "blood.png")
check(f"same pixels ({len(a)} bytes)", a == b and len(a) > 5000)
check("another frame looks different and equal in both", (c := picture("python", "python.json", "python10.png", "-f", "10")) != a and c == picture("blood", "blood.json", "blood10.png", "-f", "10"))
shutil.copy(box / "blood.json", box / "s.json")
for first, second in (("python", "blood"), ("blood", "python")):
    made = cli(first, "preview", "capture", "--root-dir", first); found = cli(second, "preview", "capture", "--root-dir", first)
    check(f"{second} reuses the preview {first} made", not made["cached"] and found["cached"] and {k: v for k, v in made.items() if k != "cached"} == {k: v for k, v in found.items() if k != "cached"})
    live = [cli(i, "preview", "live", "start", "--mode", "manual", "--root-dir", first)["_session_dir"] for i in (first, second)]
    check("both name the live session alike", live[0] == live[1]); check("the second continues its history", cli(first, "preview", "live", "status", "--root-dir", first)["trajectory_step_count"] == 2)
p, q = (sorted((box / i / "blender/quick").glob("*/artifacts/*.png")) for i in CLI)
check("same preview pixels", len(p) == 2 and [pixels(x) for x in p] == [pixels(x) for x in q])
cli("blood", "object", "add", "cube", "-n", "O'Brien \\ ñ", "-l", "-2,0,1"); cli("blood", "animation", "keyframe", "3", "1", "material.alpha", "0.5")
check("Blood renders names with quotes, which break the Python script", picture("blood", "s.json", "quote.png") != a)
if "--keep" in sys.argv: print(box)
else: shutil.rmtree(box)
sys.exit(bool(failed))
