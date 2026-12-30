"""draw.io is found on PATH or, on macOS, at the app bundle path. A case that expects no app must not run an installed
one: it searches a PATH with only an empty folder, and is left out when the app file exists, since PATH cannot hide
that one. Only stat is used: the app is never started."""
import os, sys

MAC_APP = "/Applications/draw.io.app/Contents/MacOS/draw.io"
NO_APP_PREFIX = "export without the app"

def app_file(mac_app=None):
    """The installed app file at the macOS path, or None. Only stat: never started."""
    p = MAC_APP if mac_app is None else mac_app
    return p if os.path.isfile(p) else None

def without_app(cases, mac_app=None, out=None):
    """Leave out the cases that expect no draw.io app when one is installed at the macOS app path, saying so."""
    hit = app_file(mac_app)
    if not hit: return list(cases)
    kept = []
    for title, steps in cases:
        if title.startswith(NO_APP_PREFIX):
            print(f"NOT RUN: {title} — this machine has a draw.io app at {hit}, which the harness finds ahead of PATH; "
                  "the case is not run, neither with Python nor with Blood", file=(sys.stderr if out is None else out), flush=True)
        else:
            kept.append((title, steps))
    return kept
