"""Where the pm2 harness looks for its program, and how the cases keep a pm2 installed on the machine from being run.

The harness (backend.blood and pm2_backend.py) prepends each folder of EXTRA_DIRS that PATH doesn't name, and runs
the first runnable pm2 it finds. Only stat is used here: an installed pm2 is never started."""
import os, stat

EXTRA_DIRS = ("/opt/homebrew/bin", "/usr/local/bin", "/usr/bin")

def runnable(path):
    """What the harness takes for a pm2 it can run: a non-folder whose execute bit this user can use."""
    try:
        st = os.stat(path)
    except OSError:
        return False
    return not stat.S_ISDIR(st.st_mode) and (st.st_mode & 0o111) != 0 and os.access(path, os.X_OK)

def installed_pm2(dirs=None):
    """The pm2 programs installed in `dirs` this user could run, as {realpath: path}. Only stat: never run."""
    return {os.path.realpath(f"{d}/pm2"): f"{d}/pm2"
            for d in (EXTRA_DIRS if dirs is None else dirs) if runnable(f"{d}/pm2")}

def stand_in_path(bin_dir, dirs=None):
    """PATH with the stand-in folder first and every folder the harness adds named after it, so the harness never
    prepends an installed pm2 ahead of the stand-in."""
    dirs = tuple(EXTRA_DIRS if dirs is None else dirs)
    tail = ["/usr/bin", "/bin"]
    for d in dirs:
        if d not in tail: tail.append(d)
    return ":".join([str(bin_dir), *tail])

def command_reaches(path, installed, bin_dir, dirs=None):
    """The pm2 one command of the harness would run with `path` in effect, or None: the search is the one both sides
    do, PATH with the extra folders it doesn't name added in front, empty entries skipped, and the first runnable pm2
    answers. A stand-in of this case answering first makes the command safe; anything else is taken out."""
    aug = path
    for d in (EXTRA_DIRS if dirs is None else dirs):
        if d not in aug: aug = f"{d}:{aug}"
    for d in aug.split(":"):
        if not d: continue
        cand = f"{d}/pm2"
        if not runnable(cand): continue
        if cand.startswith(f"{bin_dir}/"): return None
        return installed.get(os.path.realpath(cand), cand)
    return None

def reaches_installed(steps, installed, bin_dir, dirs=None):
    """The installed pm2 a command of this case would find ahead of this case's stand-ins, or None. Each command is
    judged with the PATH in effect when it runs: every `env` step updates it, and the steps that aren't a command of
    the harness (write, call, sh: tuples) leave it alone. When in doubt, the case is taken out."""
    path = stand_in_path(bin_dir, dirs)
    for step in steps:
        if isinstance(step, tuple):
            if step[0] == "env": path = step[1].get("PATH", path)
            continue
        hit = command_reaches(path, installed, bin_dir, dirs)
        if hit: return hit
    return None

def own_cases(path, installed, out):
    """The io_test own cases. The `missing pm2` ones are left out when this machine has an installed pm2, because the
    harness adds the install folders ahead of any PATH that names none of them, so those checks would run it. Says so
    on `out`. Every other case puts the stand-in first in PATH."""
    own = [
        {"name": "plain normal", "args": ["process", "list"], "env": {"PATH": path}, "exit": 0, "nonempty": True},
        {"name": "plain stdout /dev/full", "args": ["process", "list"], "env": {"PATH": path}, "out": "full", "exit": 120},
        {"name": "plain stdout closed pipe", "args": ["process", "list"], "env": {"PATH": path}, "out": "closed", "exit": 1},
        {"name": "--json normal", "args": ["--json", "process", "list"], "env": {"PATH": path}, "exit": 0, "nonempty": True},
        {"name": "--json stdout /dev/full", "args": ["--json", "process", "list"], "env": {"PATH": path}, "out": "full", "exit": 120},
        {"name": "--json stdout closed pipe", "args": ["--json", "process", "list"], "env": {"PATH": path}, "out": "closed", "exit": 1},
    ]
    if installed:
        hit = next(iter(installed.values()))
        print(f"NOT RUN: io_test 'missing pm2' cases — this machine has a pm2 at {hit}, which the harness finds ahead of "
              "the stand-in; the missing-pm2 checks are not run", file=out, flush=True)
    else:
        own += [
            {"name": "missing pm2 normal", "args": ["process", "list"], "env": {"PATH": "/nonexistent"}, "exit": 1, "contains": "RuntimeError: pm2 not found on this system"},
            {"name": "missing pm2 stderr /dev/full", "args": ["process", "list"], "env": {"PATH": "/nonexistent"}, "err": "full", "exit": 120},
            {"name": "missing pm2 stderr closed pipe", "args": ["process", "list"], "env": {"PATH": "/nonexistent"}, "err": "closed", "exit": 120},
        ]
    own += [
        {"name": "describe missing normal", "args": ["process", "describe", "x"], "env": {"PATH": path}, "exit": 1},
        {"name": "describe missing stderr /dev/full", "args": ["process", "describe", "x"], "env": {"PATH": path}, "err": "full", "exit": 120},
        {"name": "describe missing stderr closed pipe", "args": ["process", "describe", "x"], "env": {"PATH": path}, "err": "closed", "exit": 1},
        {"name": "usage error normal", "args": ["nope"], "env": {"PATH": path}, "exit": 2},
        {"name": "usage error stderr /dev/full", "args": ["nope"], "env": {"PATH": path}, "err": "full", "exit": 120},
        {"name": "usage error stderr closed pipe", "args": ["nope"], "env": {"PATH": path}, "err": "closed", "exit": 120},
    ]
    return own
