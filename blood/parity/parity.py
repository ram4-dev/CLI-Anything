#!/usr/bin/env python3
"""Runs the same commands through the Python harness and the Blood port and compares stdout, stderr, exit code and
every file they leave. Each case is a list of steps run in one fresh folder per implementation.

  parity.py NAME [-k TEXT] [-v] [-j N]   cases come from cases/NAME.py: a list CASES of (title, [steps])
A step is a list of arguments, or ("write", path, text), ("env", {..}) or ("stdin", text) for the following steps,
("sh", command) in the case's folder, or ("call", function). ("stdin", None) goes back to no input (DEVNULL).
Values that change on every run are masked by the module's MASKS [(regex, replacement)], applied to both sides.
Generated ids that other places refer to are matched by its IDS [regex] instead: the first one seen in a case becomes
"<id 1>" wherever it appears, and a later step can use it as "{id 1}".
ACCEPTED {title: (reason, check)} names cases that differ on purpose; check(python, blood) gets the (log, files) of
each side and must say whether the difference is exactly the one meant. BINARY = "bytes" compares binary files whole.
SERIAL = True ignores -j: for cases that share one stand-in server and reset it.
TRACEBACKS = True keeps the tracebacks in stderr, for the checks to judge, instead of only their last line.
-j runs that many cases at once: only for modules without a shared server that remembers things, and its times are inflated."""
import argparse, atexit, concurrent.futures, difflib, importlib.util, os, pathlib, re, shutil, subprocess, sys, tempfile, time

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(HERE.parent / "tools"))
from py_iso import ensure
_extra = HERE.parent / "adapters" / sys.argv[1] / "requirements.txt" if len(sys.argv) > 1 else None
ensure(_extra if _extra and _extra.exists() else None)
from entry import entry
COMMON = [(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?(Z|[+-]\d\d:\d\d)?", "<TIME>")]
# Known and accepted: the interactive mode is not ported, so the root help differs.
def drop_repl(s): return re.sub(r"\n\n\n+", "\n\n", "\n".join(l for l in s.split("\n") if not l.startswith("  repl ") and "REPL" not in l))

def load(name):
    sys.path.insert(0, str(HERE / "cases"))
    spec = importlib.util.spec_from_file_location(name, HERE / "cases" / f"{name}.py"); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m

def main():
    a = argparse.ArgumentParser(); a.add_argument("name"); a.add_argument("-k", default=""); a.add_argument("-v", action="store_true"); a.add_argument("-j", type=int, default=1); a.add_argument("--time", action="store_true"); a = a.parse_args()
    m = load(a.name); mod, start = entry(a.name)
    bad = [t for t, v in getattr(m, "ACCEPTED", {}).items() if not (isinstance(v, tuple) and len(v) == 2 and isinstance(v[0], str) and callable(v[1]))]
    if bad: sys.exit(f"ACCEPTED in parity/cases/{a.name}.py must be (reason, check) with a callable check, not just text: {', '.join(map(repr, bad))}")
    harness = REPO / a.name / "agent-harness"
    # Start Python like the installed command: a console script (its entry point) in a temp bin folder, so
    # sys.path[0] is that folder and not the case's working folder, and the harness sits where an editable
    # install puts it (after the standard paths); see console_script below.
    install_root = pathlib.Path(tempfile.mkdtemp(prefix="parity-install-"))
    atexit.register(shutil.rmtree, install_root, True)
    boot = install_root / "boot"; boot.mkdir()
    bindir = install_root / "bin"; bindir.mkdir()
    script = bindir / f"cli-anything-{a.name}"
    script.write_text(f"#!{sys.executable}\nimport re, sys\nfrom {mod} import {start}\nif __name__ == '__main__':\n    sys.argv[0] = re.sub(r'(-script\\.pyw|\\.exe)?$', '', sys.argv[0])\n    sys.exit({start}())\n")
    script.chmod(0o755)
    (boot / "sitecustomize.py").write_text(
        "import os, site, sys\n"
        f"boot = {str(boot)!r}\n"
        "sys.path[:] = [p for p in sys.path if os.path.abspath(p or os.curdir) != os.path.abspath(boot)]\n"
        f"site.addsitedir({str(harness)!r})\n")
    impls = {
        "python": [sys.executable, str(script)],
        "blood": [str(HERE.parent / "dist" / f"cli-anything-{a.name}")],
    }
    failed = steps = 0; spent = {"python": 0.0, "blood": 0.0}; covered = set()
    def one(case):
        nonlocal failed, steps
        title, script = case; seen = {}; said = []
        for impl, cmd in impls.items():
            box = pathlib.Path(tempfile.mkdtemp(prefix="parity-", dir="/tmp")).resolve(); work = box / "work"; home = box / "home"; work.mkdir(); home.mkdir()
            env = {"PATH": getattr(m, "PATH", "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin"), "HOME": str(home), "TMPDIR": str(box), "LANG": "en_US.UTF-8", "PYTHONIOENCODING": "utf-8", "COLUMNS": "80",
                   "PYTHONPATH": str(boot) if impl == "python" else "", "PYTHONDONTWRITEBYTECODE": "1", **getattr(m, "ENV", {})}
            ids = {}
            def mask(s):
                for pat in getattr(m, "IDS", []): s = re.sub(pat, lambda x: ids.setdefault(x[0], f"<id {len(ids) + 1}>"), s)
                s = s.replace(str(work), "<WORK>").replace(str(box), "<BOX>").replace(str(harness), "<HARNESS>").replace(str(install_root), "<VENV>")
                for pat, to in COMMON + getattr(m, "MASKS", []): s = re.sub(pat, to, s)
                return drop_repl(s)
            log = []; stdin_text = None
            def stdinkw():
                if stdin_text is None: return {"stdin": subprocess.DEVNULL}
                return {"input": stdin_text if isinstance(stdin_text, bytes) else stdin_text.encode()}
            for step in script:
                kind = step[0] if step else None
                if kind == "write": (work / step[1]).parent.mkdir(parents=True, exist_ok=True); (work / step[1]).write_bytes(step[2] if isinstance(step[2], bytes) else step[2].encode()); continue
                if kind == "call": step[1](); continue
                if kind == "sh": subprocess.run(step[1], shell=True, cwd=work, env=env, check=True, **stdinkw()); continue
                if kind == "env": env.update(step[1]); continue
                if kind == "stdin": stdin_text = step[1]; continue
                args = [str(x).replace("{WORK}", str(work)) for x in step]
                for real, name in ids.items(): args = [x.replace("{" + name[1:-1] + "}", real) for x in args]
                t = time.perf_counter()
                p = subprocess.run(cmd + args, cwd=work, env=env, capture_output=True, timeout=getattr(m, "TIMEOUT", 300), **stdinkw())
                spent[impl] += time.perf_counter() - t
                err = p.stderr.decode("utf8", "replace")
                # A Python traceback is a crash, not a contract: only its last line counts.
                if "Traceback (most recent call last)" in err and not getattr(m, "TRACEBACKS", False): err = "CRASH " + err.strip().split("\n")[-1] + "\n"
                log.append((list(map(mask, args)), p.returncode, mask(p.stdout.decode("utf8", "replace")), mask(err)))
                covered.add(" ".join(x for x in step if re.fullmatch(r"[a-z][a-z0-9-]*", str(x)))[:40])
            files = {}; seen_names = {}
            for f in sorted(box.rglob("*")):
                name = mask(str(f))
                # Masking can make two names equal: number them, or only the last would be compared.
                if f.is_file() or f.is_symlink(): seen_names[name] = n = seen_names.get(name, 0) + 1; name += f" ({n})" * (n > 1)
                if f.is_symlink(): files[name] = "-> " + mask(os.readlink(f))
                elif f.is_file() and "/Library/Caches" not in str(f):
                    b = f.read_bytes()
                    try: files[name] = mask(b.decode())
                    except UnicodeDecodeError: files[name] = f"<binary {b[:4]!r}>" if getattr(m, "BINARY", "head") == "head" else b
            seen[impl] = (log, files); shutil.rmtree(box)
        (pl, pf), (bl, bf) = seen["python"], seen["blood"]; problems = []
        for (args, *p), (_, *b) in zip(pl, bl):
            steps += 1
            for label, x, y in zip(("exit", "stdout", "stderr"), p, b):
                if x != y: problems.append((args, label, x, y))
        for f in sorted(set(pf) | set(bf)):
            if pf.get(f) != bf.get(f): problems.append((["file", f], "content", pf.get(f, "<missing>"), bf.get(f, "<missing>")))
        accepted = getattr(m, "ACCEPTED", {}).get(title); check = None
        if isinstance(accepted, tuple): accepted, check = accepted
        if check and not (problems and check(seen["python"], seen["blood"])): problems.append((["accepted"], "difference", accepted, "another one, or none")); accepted = None
        if problems and not accepted:
            failed += 1; said.append(f"✖ {title}")
            for args, label, x, y in problems[: None if a.v else 4]:
                said.append(f"    {' '.join(map(str, args))[:200]} · {label}")
                d = list(difflib.unified_diff(str(x).splitlines(), str(y).splitlines(), "python", "blood", lineterm="", n=1))[2:]
                said.append("\n".join("      " + l[:220] for l in d[: 60 if a.v else 14]))
        elif problems: said.append(f"≈ {title}: {accepted}")
        else: said.append(f"✔ {title}")
        print("\n".join(said), flush=True)
    with concurrent.futures.ThreadPoolExecutor(1 if getattr(m, "SERIAL", False) else a.j) as pool: list(pool.map(one, [c for c in m.CASES if a.k in c[0]]))
    total = len([1 for t, _ in m.CASES if a.k in t])
    print(f"{total - failed}/{total} cases, {steps} commands compared" + (f"; python {spent['python']/max(steps,1)*1000:.0f} ms, blood {spent['blood']/max(steps,1)*1000:.0f} ms per command" if steps else ""))
    sys.exit(bool(failed))
main()
