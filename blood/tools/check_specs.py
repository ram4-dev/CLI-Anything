"""check_specs.py [NAME...]: generates the spec of harnesses not ported yet and reads it with the kit, comparing every command
with Click. Finds what tools/gen_spec.py or kit/click.blood don't support before somebody starts a port.
  tools/py.sh python tools/check_specs.py [NAME...]"""
import json, os, pathlib, re, subprocess, sys
from py_iso import ensure; ensure()
from entry import NOT_PYTHON, entry, program
root = pathlib.Path(__file__).resolve().parents[2]; bad = 0
names = sys.argv[1:] or sorted(p.parent.name for p in root.glob("*/agent-harness") if p.parent.name not in NOT_PYTHON and not (root / "blood/adapters" / p.parent.name).exists())
for n in names:
    mod, _ = entry(n); prog = program(n); env = {**os.environ, "PYTHONPATH": f"{root / n / 'agent-harness'}", "PYTHONDONTWRITEBYTECODE": "1"}
    p = subprocess.run([sys.executable, str(root / "blood/tools/gen_spec.py"), mod, prog, n.replace("-", "_")], capture_output=True, text=True, env=env)
    if p.returncode: bad += 1; print("✖", n, p.stderr.strip().split("\n")[-1][:200]); continue
    spec = re.search(r'r####"(.*)"####', p.stdout, re.S)[1]; nodes = json.loads(spec)["nodes"]
    q = subprocess.run([str(root / "blood/dist/kitcheck")], input=(json.dumps({"op": "spec", "s": spec}) + "\n").encode(), capture_output=True)
    try: d = json.loads(json.loads(q.stdout)); ok = len(d["commands"]) == sum(not x["group"] for x in nodes)
    except Exception as e: ok = False; d = {"commands": [q.stdout[:200], q.stderr[:200]]}
    odd = sorted({x["ty"] for y in nodes for x in y["params"]} - {"String", "Int", "Float", "Bool", "Choice", "Path", "IntRange", "FloatRange", "Unprocessed"}) + ["prompt"] * any("prompt" in x for y in nodes for x in y["params"]) + ["loose"] * any(y["loose"] for y in nodes)
    print("✔" if ok else "✖", n, len(d["commands"]), "commands", *odd); bad += not ok
    if not ok: print("   ", d["commands"][:2])
sys.exit(bool(bad))
