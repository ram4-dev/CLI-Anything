"""Where the comparison tools and cases make their temporary folders.
Uses $TMPDIR when set; otherwise /tmp if it has room and isn't a tmpfs in memory, else the cache on disk.
`mkdtemp(prefix)` retries in the fallback folders if the chosen one fails (quota, full disk)."""
import os, pathlib, shutil, sys, tempfile

MIN_FREE = 512 * 1024 * 1024
_ROOT = None

def _writable_room(p):
    p = pathlib.Path(p)
    try:
        p.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(p).free < MIN_FREE: return False
        probe = p / f".tmpdir-probe-{os.getpid()}"
        try: probe.write_bytes(b"x" * (256 * 1024))
        finally: probe.unlink(missing_ok=True)
        return True
    except OSError: return False

def _is_tmpfs(p):
    if not sys.platform.startswith("linux"): return False
    try:
        p = pathlib.Path(p).resolve()
        best = ""
        for line in pathlib.Path("/proc/mounts").read_text().splitlines():
            parts = line.split()
            if len(parts) < 3: continue
            mnt = parts[1].replace("\\040", " ")
            if (str(p) == mnt or str(p).startswith(mnt.rstrip("/") + "/")) and len(mnt) > len(best):
                best = mnt; kind = parts[2]
        return best and kind == "tmpfs"
    except OSError: return False

def _candidates(include_tmp):
    found = []
    if include_tmp and os.environ.get("TMPDIR"): found.append(os.environ["TMPDIR"])
    else: found.append(tempfile.gettempdir())
    xdg = os.environ.get("XDG_CACHE_HOME") or str(pathlib.Path.home() / ".cache")
    found.append(str(pathlib.Path(xdg) / "cli-anything-blood" / "tmp"))
    found.append(str(pathlib.Path(__file__).resolve().parent.parent / "dist" / "tmp"))
    return found

def _usable(p, allow_tmpfs=True):
    return _writable_room(p) and (allow_tmpfs or not _is_tmpfs(p))

def temp_root():
    global _ROOT
    if _ROOT: return _ROOT
    env = os.environ.get("TMPDIR")
    if env and _usable(env, allow_tmpfs=True): _ROOT = env; return _ROOT
    tmp = tempfile.gettempdir()
    if _usable(tmp, allow_tmpfs=False): _ROOT = tmp; return _ROOT
    for c in _candidates(False)[1:]:
        if _usable(c, allow_tmpfs=False): _ROOT = c; return _ROOT
    _ROOT = tmp if os.access(tmp, os.W_OK) else tempfile.gettempdir()
    return _ROOT

def mkdtemp(prefix, dir=None):
    tries = []
    if dir: tries.append(str(dir))
    else:
        tries.append(temp_root())
        tries.extend(_candidates(False)[1:])
        tries.append(tempfile.gettempdir())
    last = None
    for base in dict.fromkeys(tries):
        try:
            pathlib.Path(base).mkdir(parents=True, exist_ok=True)
            return tempfile.mkdtemp(prefix=prefix, dir=base)
        except OSError as e: last = e
    raise last

if __name__ == "__main__":
    print(temp_root())
