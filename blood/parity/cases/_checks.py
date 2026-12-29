"""Checks ready to use in ACCEPTED for differences every port shares: the interactive mode that isn't ported and
`--describe`, which Blood answers and Python's Click doesn't have."""
import json

def interactive_not_ported(prog):
    """Python opens its REPL: with stdin at /dev/null, on Linux it prints its banner and Goodbye! and leaves 0; on
    macOS prompt_toolkit crashes in selectors.register, so the banner is printed and it leaves 1 with that OSError.
    Blood refuses with kit.no_repl and leaves 2, writes nothing on stdout, and doesn't have a `repl` command any more."""
    refusal = f"Error: interactive mode is not available in this build. Run '{prog} --help' for the commands.\n"
    warning = "Warning: Input is not a terminal (fd=0).\n"
    macos_crash = "CRASH OSError: [Errno 22] Invalid argument\n"
    def python_ok(code, out, err):
        banner = "cli-anything" in out and "Type help for commands, quit to exit" in out
        if code == 0 and banner and "Goodbye!" in out and err in ("", warning): return True
        return code == 1 and banner and "Goodbye!" not in out and err == macos_crash
    def check(python, blood):
        (pl, pf), (bl, bf) = python, blood
        if len(pl) != len(bl) or pf != bf: return False
        for (pargs, pcode, pout, perr), (bargs, bcode, bout, berr) in zip(pl, bl):
            if pargs != bargs or not python_ok(pcode, pout, perr): return False
            if bcode != 2 or bout != "": return False
            if bargs and bargs[-1] == "repl":
                if f"No such command 'repl'" not in berr: return False
            elif berr != refusal: return False
        return True
    return check

def answers_describe(prog, commands=None):
    """Python has no --describe: exit 2 with Click's `No such option: --describe` and its usage on stderr. Blood
    answers its own description on stdout as JSON and leaves 0. `commands` pins the command paths in order."""
    def check(python, blood):
        (pl, pf), (bl, bf) = python, blood
        if len(pl) != 1 or len(bl) != 1 or pf != bf: return False
        (pargs, pcode, pout, perr), (bargs, bcode, bout, berr) = pl[0], bl[0]
        if pargs != ["--describe"] or bargs != ["--describe"]: return False
        if pcode != 2 or pout != "" or "No such option: --describe" not in perr or f"Usage: {prog}" not in perr: return False
        if bcode != 0 or berr != "" or not bout.endswith("\n"): return False
        try: answer = json.loads(bout)
        except ValueError: return False
        if answer.get("mechanism") != "--describe" or answer.get("distribution") != prog: return False
        paths = [c.get("path") for c in answer.get("commands", [])]
        if not paths or (commands is not None and paths != list(commands)): return False
        return True
    return check
