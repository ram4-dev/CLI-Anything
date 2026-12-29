"""The pm2 binary is a stand-in, parity/fake_pm2.py, found as `pm2` in PATH; it answers jlist from pm2-state.json in
the working folder, which the cases write."""
import atexit, json, os, pathlib, shutil, stat, sys, tempfile

BIN = pathlib.Path(tempfile.mkdtemp(prefix="fake-pm2-", dir="/tmp"))
atexit.register(shutil.rmtree, BIN)
FAKE = pathlib.Path(__file__).resolve().parent.parent / "fake_pm2.py"
(BIN / "pm2").write_text(f'#!/bin/sh\nexec "{sys.executable}" -I "{FAKE}" "$@"\n')
(BIN / "pm2").chmod(0o755)
# Two folders with something called pm2 that can't be run.
for name, make in (("denied", lambda p: p.write_text("#!/bin/sh\nexit 0\n")), ("folder", lambda p: p.mkdir())):
    (BIN / name).mkdir()
    make(BIN / name / "pm2")
# Folders whose pm2 can be found but not started, and ones whose output isn't UTF-8.
for name, body, mode in (
    ("noexec", b"#!/bin/sh\necho hi\n", 0o644),
    ("badelf", b"\x7fELFjunk\n", 0o755),
    ("badshebang", b"#!/nonexistent/interp\n", 0o755),
    ("badout", b'#!/bin/sh\nprintf "abc\\377def"\n', 0o755),
    ("baderr", b'#!/bin/sh\nprintf ok; printf "\\376" >&2\n', 0o755),
    ("cut2", b'#!/bin/sh\nprintf "abc\\303"\n', 0o755),
    ("cut3", b'#!/bin/sh\nprintf "a\\341\\200"\n', 0o755),
    ("cut4", b'#!/bin/sh\nprintf "\\360\\237\\230"\n', 0o755),
    ("cutcont", b'#!/bin/sh\nprintf "\\341\\200x"\n', 0o755),
    ("notaprog", b"just text\n", 0o755),
    ("machojunk", b"\xcf\xfa\xed\xfejunk\n", 0o755),
    ("fatjunk", b"\xca\xfe\xba\xbejunk\n", 0o755),
    ("thin32cut", b"\xcd\xfa\xed\xfe" + b"\x00" * 12, 0o755),
    ("emptypm2", b"", 0o755),
    ("bang", b"#!\n", 0o755),
    ("silent", b"#!/bin/sh\nexit 0\n", 0o755),
    ("fails", b"#!/bin/sh\necho boom >&2\nexit 3\n", 0o755),
):
    (BIN / name).mkdir()
    (BIN / name / "pm2").write_bytes(body)
    (BIN / name / "pm2").chmod(mode)
(BIN / "bangto").mkdir()
(BIN / "bangto" / "pm2").write_bytes(b"#!" + str(BIN / "noexec" / "pm2").encode() + b"\necho hi\n")
(BIN / "bangto" / "pm2").chmod(0o755)
(BIN / "owner").mkdir()
(BIN / "owner" / "pm2").write_text("#!/bin/sh\necho from-owner\n")
(BIN / "owner" / "pm2").chmod(0o610)
(BIN / "dangling").mkdir()
(BIN / "dangling" / "pm2").symlink_to("/nonexistent/interp")
# An empty folder: only the machine's own /usr/bin and /bin remain.
EMPTY = BIN / "empty"
EMPTY.mkdir()
PATH = f"{BIN}:/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin"
both = lambda *a: [list(a), ["--json", *a]]

MASKS = [(r'"pm_uptime": \d{10,}', '"pm_uptime": <UPTIME>')]
SOLO = '[{"pm_id": 3, "name": "añ 🙂", "monit": {"cpu": 1e2, "memory": 1024}, "pm2_env": {"status": "online", "restart_time": 7, "pm_uptime": 0}}]'

CASES = [
    ("help", [["--help"], ["process", "--help"], ["process", "list", "--help"], ["--json", "--help"], ["--help", "--json"]]),
    ("usage", [["nope"], ["repl"], ["process"], ["process", "--json"], ["process", "list", "x"], ["process", "list", "--json"], ["--json", "process"]]),
    ("interactive", [[], ["--json"], ["--json", "--json"]]),
    ("process list", both("process", "list")),
    ("process list answers", [
        ("write", "pm2-state.json", "[]\n"), *both("process", "list"),
        ("write", "pm2-state.json", '{"not": "a list"}\n'), *both("process", "list"),
        ("write", "pm2-state.json", "not json\n"), *both("process", "list"),
        ("write", "pm2-state.json", '[1, "x"]\n'), *both("process", "list"),
        ("write", "pm2-state.json", '[{"name": "solo"}]\n'), *both("process", "list"),
        ("write", "pm2-state.json", '[{}]\n'), *both("process", "list"),
        ("write", "pm2-state.json", SOLO + "\n"), *both("process", "list"),
        ("write", "pm2-state.json", '[{"pm_id": 1, "name": "x", "monit": {"cpu": NaN, "memory": 1023.9}, "pm2_env": {"status": "online", "restart_time": 1, "pm_uptime": 0}}]\n'), *both("process", "list"),
        ("write", "pm2-state.json", '[{"pm_id": 1, "name": "y", "monit": {"cpu": 0, "memory": 0}, "pm2_env": {"status": "online", "restart_time": 0, "pm_uptime": 9000000000000}}]\n'), *both("process", "list"),
        ("write", "pm2-state.json", '[{"pm_id": 1, "name": "nan", "monit": {"cpu": 0, "memory": 0}, "pm2_env": {"status": "online", "restart_time": 0, "pm_uptime": NaN}}]\n'), *both("process", "list"),
        ("write", "pm2-state.json", '[{"pm_id": 1, "name": "inf", "monit": {"cpu": 0, "memory": 0}, "pm2_env": {"status": "online", "restart_time": 0, "pm_uptime": Infinity}}]\n'), *both("process", "list"),
        ("write", "pm2-state.json", '[{"pm_id": 1, "name": "ninf", "monit": {"cpu": 0, "memory": 0}, "pm2_env": {"status": "online", "restart_time": 0, "pm_uptime": -Infinity}}]\n'), *both("process", "list"),
        ("write", "pm2-state.json", '[{"pm_id": 1, "name": "big", "monit": {"cpu": 0, "memory": 0}, "pm2_env": {"status": "online", "restart_time": 0, "pm_uptime": 1e30}}]\n'), *both("process", "list"),
        ("write", "pm2-state.json", '[{"pm_id": 1, "name": "frac", "monit": {"cpu": 0, "memory": 0}, "pm2_env": {"status": "online", "restart_time": 0, "pm_uptime": 1699999874999.9}}]\n'), *both("process", "list"),
        ("write", "pm2-state.json", '[{"pm_id": 1, "name": "x", "monit": {"cpu": 1, "memory": 1048576}, "pm2_env": {"status": "online", "restart_time": 1, "pm_uptime": 5}}]\n'), *both("process", "list"),
    ]),
    ("uptime floats past 2^53 follow Python's division", [
        *[step for v in ("-1e20", "-1e25", "-1e30", "-1e31", "-1e100", "-1e17", "-123456.789", "-1.152921504606847e18", "-9e15", "-1e300", "-5e-324", "1e-300", "-1e16", "-1e15", "-1e12", "-1e10", "-0.5")
          for step in (
            ("write", "pm2-state.json", '[{"pm_id": 1, "name": "u", "monit": {"cpu": 0, "memory": 0}, "pm2_env": {"status": "online", "restart_time": 0, "pm_uptime": %s}}]\n' % v),
            *both("process", "list"),
            *both("process", "describe", "u"))],
    ]),
    ("without pm2", [
        ("env", {"PATH": str(EMPTY)}), ["process", "list"], ["--json", "process", "list"],
        ("env", {"PATH": f"{BIN}/folder:{BIN}/denied:{EMPTY}"}), ["process", "list"],
        ("env", {"PATH": ""}), ["process", "list"],
        ("env", {"PATH": f"{BIN}/denied"}), ["process", "list"],
        ("env", {"PATH": f"{BIN}/folder"}), ["process", "list"],
    ]),
    ("process describe", [
        *both("process", "describe", "api"), *both("process", "describe", "1"), *both("process", "describe", "ñandú 🗺️"),
        *both("process", "describe", "nope"), *both("process", "describe", ""), *both("process", "describe", "0"),
        ("write", "pm2-state.json", '[{"pm_id": 2, "name": "solo", "pid": null, "monit": {"cpu": 0.5, "memory": 2048}, "pm2_env": {"status": "errored", "restart_time": 2, "pm_uptime": 0}}]\n'),
        *both("process", "describe", "solo"), *both("process", "describe", "2"),
        ("write", "pm2-state.json", '[{"name": "sinid"}]\n'), *both("process", "describe", "sinid"),
    ]),
    ("process metrics", [
        *both("process", "metrics"),
        ("write", "pm2-state.json", "[]\n"), *both("process", "metrics"),
        ("write", "pm2-state.json", SOLO + "\n"), *both("process", "metrics"),
        ("write", "pm2-state.json", '[{"name": "m", "monit": {"memory": 1048576}}]\n'), *both("process", "metrics"),
    ]),
    ("lifecycle", [
        *both("lifecycle", "start", "app.js"),
        *both("lifecycle", "start", "app.js", "--name", "api2"),
        *both("lifecycle", "start", "app.js", "--name", ""),
        *both("lifecycle", "start", ""),
        *both("lifecycle", "restart", "api"), *both("lifecycle", "restart", "1"), *both("lifecycle", "restart", "nope"),
        *both("lifecycle", "stop", "api"), *both("lifecycle", "stop", "ñandú 🗺️"), *both("lifecycle", "stop", "missing"),
        *both("lifecycle", "delete", "api2"), *both("lifecycle", "delete", "1"), *both("lifecycle", "delete", "missing"),
        *both("lifecycle", "start", "--name", "x"), *both("lifecycle", "stop"),
        ["lifecycle", "restart", "api", "--json"],
    ]),
    ("logs", [
        *both("logs", "view", "api"), *both("logs", "view", "api", "--lines", "3"), *both("logs", "view", "api", "--lines", "0"),
        *both("logs", "view", "api", "--lines", "-2"), *both("logs", "view", "nologs"), *both("logs", "view", "badlogs"),
        *both("logs", "view", "api", "--lines", "x"), *both("logs", "view", "api", "--lines", "1.5"), *both("logs", "view", "api", "--lines"),
        *both("logs", "view", "api", "--lines", "99999999999999999999"), *both("logs", "view", "api", "--lines", "9223372036854775808"),
        *both("logs", "view", "api", "--lines", "-99999999999999999999"), *both("logs", "view", "api", "--lines", "007"),
        *both("logs", "view", "ñandú 🗺️", "--lines", "1"), *both("logs", "view"),
        *both("logs", "flush"), *both("logs", "flush", "api"), *both("logs", "flush", "a", "b"),
    ]),
    ("system", [
        *both("system", "version"), *both("system", "save"), *both("system", "startup"),
        ("write", "pm2-state.json", "[]\n"), *both("system", "save"),
        ("env", {"PATH": "/nonexistent"}), *both("system", "version"), *both("system", "save"), *both("system", "startup"),
        ("env", {"PATH": f"{BIN}:/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin"}),
    ]),
    ("logs flush with an empty name", [
        ("write", "pm2-state.json", '[{"name": "a", "pm_id": 0}, {"name": "b", "pm_id": 1}]\n'),
        *both("logs", "flush", ""), *both("logs", "flush", " "), *both("logs", "flush", "api"), *both("logs", "flush"),
        ["system", "save"],
    ]),
    ("the environment reaches pm2", [
        ("env", {"PM2_CASE": "ñ 🗺️", "BLOOD_EXTRA": "7"}), *both("system", "version"), *both("lifecycle", "start", "app.js"),
    ]),
    ("a pm2 only its group may run", [("env", {"PATH": f"{BIN}/owner"}), ["process", "list"], ["--json", "process", "list"], ["system", "version"]]),
    ("a pm2 that can't start", [
        *[step for name in ("noexec", "badelf", "badshebang", "dangling") for step in (
            ("env", {"PATH": f"{BIN}/{name}"}), ["process", "list"], ["--json", "process", "list"], ["system", "version"])],
    ]),
    ("a pm2 that can't be read", [
        ("env", {"PATH": f"{BIN}/badout"}), *both("process", "list"), *both("system", "version"),
        ("env", {"PATH": f"{BIN}/baderr"}), *both("process", "list"),
    ]),
    ("a pm2 cut in the middle of a character", [
        *[step for name in ("cut2", "cut3", "cut4", "cutcont") for step in (
            ("env", {"PATH": f"{BIN}/{name}"}), ["process", "list"], ["--json", "process", "list"], ["system", "version"])],
    ]),
    ("a pm2 that isn't a program", [
        *[step for name in ("notaprog", "emptypm2", "bang", "machojunk", "fatjunk", "thin32cut") for step in (
            ("env", {"PATH": f"{BIN}/{name}"}), ["process", "list"], ["--json", "process", "list"], ["system", "version"])],
    ]),
    ("a script whose interpreter isn't executable", [
        ("env", {"PATH": f"{BIN}/bangto"}), ["process", "list"], ["--json", "process", "list"], ["system", "version"],
    ]),
    ("a pm2 that says nothing or fails", [
        ("env", {"PATH": f"{BIN}/silent"}), *both("process", "list"), *both("system", "version"), *both("system", "save"),
        ("env", {"PATH": f"{BIN}/fails"}), *both("process", "list"), *both("lifecycle", "restart", "x"), *both("logs", "view", "x"), *both("system", "version"), *both("system", "save"), *both("system", "startup"),
    ]),
    ("--describe", [["--describe"]]),
]

def only_interactive(python, blood):
    """Python opens the REPL when there is no command and leaves 0; Blood refuses with kit.no_repl and leaves 2."""
    (plog, pfiles), (blog, bfiles) = python, blood
    if len(plog) != 3 or len(blog) != 3 or pfiles != bfiles:
        return False
    for (pargs, pcode, pout, perr), (bargs, bcode, bout, berr) in zip(plog, blog):
        if pargs != bargs or pargs not in ([], ["--json"], ["--json", "--json"]):
            return False
        if pcode != 0 or "cli-anything · Pm2" not in pout or "Goodbye!" not in pout:
            return False
        if bcode != 2 or bout != "" or berr != "Error: interactive mode is not available in this build. Run 'cli-anything-pm2 --help' for the commands.\n":
            return False
    return True

def only_describe(python, blood):
    """Python has no --describe and leaves 2 with its usage on stderr; Blood answers its own description."""
    (plog, pfiles), (blog, bfiles) = python, blood
    if len(plog) != 1 or len(blog) != 1 or pfiles != bfiles:
        return False
    (pargs, pcode, pout, perr), (bargs, bcode, bout, berr) = plog[0], blog[0]
    if pargs != ["--describe"] or bargs != ["--describe"]:
        return False
    if pcode != 2 or pout != "" or "No such option: --describe" not in perr or "Usage: cli-anything-pm2" not in perr:
        return False
    if bcode != 0 or berr != "" or not bout.endswith("\n"):
        return False
    try:
        answer = json.loads(bout)
    except ValueError:
        return False
    return answer.get("mechanism") == "--describe" and answer.get("distribution") == "cli-anything-pm2" \
        and [c["path"] for c in answer.get("commands", [])] == [
            "lifecycle delete", "lifecycle restart", "lifecycle start", "lifecycle stop",
            "logs flush", "logs view", "process describe", "process list", "process metrics",
            "system save", "system startup", "system version",
        ]

def empty_flush(python, blood):
    """Python's `if name:` reads `logs flush ""` as flushing every process; Blood refuses the empty name and flushes none.
    The other flushes, `logs flush api` and `logs flush`, are the same on both sides, and nothing else differs."""
    (plog, pfiles), (blog, bfiles) = python, blood
    if len(plog) != 9 or len(blog) != 9 or not pfiles.keys() == bfiles.keys():
        return False
    refusal = "Error: logs flush needs a process name; run 'cli-anything-pm2 logs flush' without one to flush every process.\n"
    # Steps: 0 = flush "" plain, 1 = its --json; 2-3 = flush " ", 4-5 = flush api, 6-7 = flush, 8 = save: the rest agree.
    for i in range(9):
        (pargs, pcode, pout, perr), (bargs, bcode, bout, berr) = plog[i], blog[i]
        if pargs != bargs:
            return False
        if i in (0, 1):
            flushed = "[OK] Flushed logs for all processes\n" if i == 0 else '{\n  "action": "flush",\n  "process": "all",'
            if pcode != 0 or perr != "" or not pout.startswith(flushed):
                return False
            if bcode != 1 or bout != "" or berr != refusal:
                return False
        elif (pcode, pout, perr) != (bcode, bout, berr):
            return False
    # Python's dump.pm2 has the saved list after flushing; Blood's has it only if the last `logs flush` wrote it:
    # both saved after `logs flush` (no name), so the files must be the same.
    for name in sorted(pfiles):
        if pfiles[name] != bfiles[name]:
            return False
    return True

ACCEPTED = {
    "interactive": ("Blood refuses the interactive mode (kit.no_repl, exit 2) where Python opens the REPL", only_interactive),
    "--describe": ("Blood answers its own description; Python has no such option", only_describe),
    "logs flush with an empty name": ("Python's `if name:` flushes every process for an empty name; Blood refuses it and flushes nothing", empty_flush)
}

# The folders the harness adds ahead of PATH (backend.blood's EXTRA_PATH_DIRS and Python's _EXTRA_PATH_DIRS). A pm2
# installed in one of them is found before this file's stand-in whenever PATH doesn't already name that folder, so a
# case whose PATH would reach it is taken out before it runs, for both sides. Only stat is used: the installed pm2 is
# never started.
EXTRA_DIRS = ("/opt/homebrew/bin", "/usr/local/bin", "/usr/bin")

def installed_pm2():
    """The pm2 files in EXTRA_DIRS this machine can run, looked up without starting them: real path -> path."""
    found = {}
    for d in EXTRA_DIRS:
        cand = f"{d}/pm2"
        try:
            st = os.stat(cand)
        except OSError:
            continue
        if not stat.S_ISDIR(st.st_mode) and (st.st_mode & 0o111) != 0 and os.access(cand, os.X_OK):
            found[os.path.realpath(cand)] = cand
    return found

def runnable(cand):
    """What the harness takes for a pm2 it can run: a file (or link to one), not a folder, whose execute bit it can use."""
    try:
        st = os.stat(cand)
    except OSError:
        return False
    return not stat.S_ISDIR(st.st_mode) and (st.st_mode & 0o111) != 0 and os.access(cand, os.X_OK)

def reaches_installed(steps, installed):
    """The installed pm2 a command of this case would find, or None. The search is the one both sides do: the extra
    folders PATH doesn't name come first, then PATH's own folders (an empty entry is no folder), and the first pm2
    that can run answers, this file's stand-ins included."""
    path = PATH
    for step in steps:
        if not step: continue
        if step[0] == "env":
            if "PATH" in step[1]: path = step[1]["PATH"]
            continue
        if isinstance(step[0], str) and step[0] in ("write", "call", "sh"): continue   # no command of the harness
        aug = path
        for d in EXTRA_DIRS:
            if d not in aug: aug = f"{d}:{aug}"
        for d in aug.split(":"):
            if d == "": continue   # skipped here, or the working folder for Python; never an install folder
            cand = f"{d}/pm2"
            real = os.path.realpath(cand)
            if real in installed: return installed[real]
            if str(BIN) + "/" in cand and runnable(cand): return None   # a stand-in of this file answers first
    return None

installed = installed_pm2()
for title, steps in list(CASES):
    hit = reaches_installed(steps, installed) if installed else None
    if hit:
        CASES.remove((title, steps))
        print(f"NOT RUN: {title} — this machine has a pm2 at {hit}, found ahead of the stand-in by the case's PATH; it is "
              "not run, neither with Python nor with Blood", file=sys.stderr, flush=True)
