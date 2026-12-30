"""Turn a Click CLI into the spec the Blood kit interprets: parameters, types, and the help, usage and error
texts Click would print (at its non-terminal width). Run with a Python that can import the adapter:
  gen_spec.py package.module[:cli] prog-name blood_namespace > spec.blood"""
import importlib, json, os, sys
from py_iso import ensure; ensure(pythonpath=os.environ.get("PYTHONPATH"))
os.environ["COLUMNS"] = "80"; os.environ.pop("PYTHONPATH_EXTRA", None)
import click
# Click lists the help option names out of a set, so `-h` and `--help` swap places with PYTHONHASHSEED. Keep the
# order the command declares (context_settings' help_option_names, default ["--help"]), without names it uses itself.
def _ordered_help_option_names(self, ctx):
    used = {o for p in self.params for o in (*p.opts, *p.secondary_opts)}
    return [n for n in dict.fromkeys(ctx.help_option_names) if n not in used]
click.Command.get_help_option_names = _ordered_help_option_names

mod, _, attr = sys.argv[1].partition(":"); prog, ns = sys.argv[2], sys.argv[3]
module = importlib.import_module(mod)
if attr: cli = getattr(module, attr)
else:  # `cli`, or the one command that isn't part of another
    own = [v for v in vars(module).values() if isinstance(v, click.Command)]
    inside = {id(c) for v in own if isinstance(v, click.Group) for c in v.commands.values()}
    top = list({id(v): v for v in own if id(v) not in inside}.values())
    cli = vars(module).get("cli") if isinstance(vars(module).get("cli"), click.Command) else top[0] if len(top) == 1 else sys.exit(f"which command is the root? {[v.name for v in top]}")

def default(p, ctx):
    d = p.get_default(ctx)
    if d is None or type(d).__name__ == "Sentinel" or "UNSET" in repr(d): return None
    if isinstance(d, (list, tuple)): return list(d)
    return d if isinstance(d, (str, int, float, bool)) else str(d)

def missing(p, ctx):
    try: click.MissingParameter
    finally: pass
    return click.MissingParameter(ctx=ctx, param=p).format_message()

def param(p, ctx):
    t, opt = p.type, isinstance(p, click.Option)
    d = {"name": p.name, "kind": p.param_type_name, "opts": list(p.opts) if opt else [], "off": list(p.secondary_opts) if opt else [],
         "flag": next((o for o in p.opts if o.startswith("--")), p.opts[0]), "ty": type(t).__name__.replace("ParamType", ""),
         "required": p.required, "default": default(p, ctx), "multiple": p.multiple, "nargs": p.nargs,
         "is_flag": bool(opt and p.is_flag), "count": bool(opt and p.count), "help": getattr(p, "help", None),
         "hint": p.get_error_hint(ctx), "missing": missing(p, ctx),
         "envvar": p.envvar if isinstance(p.envvar, str) else None}
    if opt and p.is_flag and p.flag_value not in (True, False, None) and "UNSET" not in repr(p.flag_value): d["flag_value"] = str(p.flag_value)
    if opt and p.prompt: d["prompt"] = str(p.prompt)
    if isinstance(t, click.Choice):
        d["choices"] = [str(c) for c in t.choices]; d["case_sensitive"] = t.case_sensitive
    if isinstance(t, (click.IntRange, click.FloatRange)):
        d["range"] = {"min": None if t.min is None else float(t.min), "max": None if t.max is None else float(t.max), "min_open": t.min_open, "max_open": t.max_open, "text": t._describe_range()}
    if isinstance(t, click.Path):
        d["path"] = {"exists": t.exists, "file": t.file_okay, "dir": t.dir_okay, "label": t.name.title() if hasattr(t, "name") else "Path"}
    d["default"] = None if d["default"] is None else json.dumps(d["default"], ensure_ascii=False)  # JSON text: its type varies
    return {k: v for k, v in d.items() if v is not None}

nodes = []
def walk(cmd, path, parent):
    # The command's context_settings (help_option_names, ignore_unknown_options, allow_extra_args...) are part of the spec.
    ctx = click.Context(cmd, info_name=path[-1] if path else prog, parent=parent, **cmd.context_settings)
    group = isinstance(cmd, click.Group)
    nodes.append({"path": " ".join(path), "group": group, "hidden": cmd.hidden, "help": (cmd.help or "").strip(),
                  "help_text": cmd.get_help(ctx), "usage": cmd.get_usage(ctx),
                  "no_args": bool(cmd.no_args_is_help), "alone": bool(group and cmd.invoke_without_command),
                  "loose": bool(ctx.ignore_unknown_options), "extra": bool(ctx.allow_extra_args and not group),
                  "help_opts": list(cmd.get_help_option_names(ctx)),
                  "params": [param(p, ctx) for p in cmd.get_params(ctx) if p.name != "help"]})
    if group:
        for name in cmd.list_commands(ctx): walk(cmd.get_command(ctx, name), path + [name], ctx)
walk(cli, [], None)
# The interactive mode is not ported: drop it from the help so nobody is sent there.
nodes = [n for n in nodes if n["path"] != "repl"]
nodes[0]["help_text"] = "\n".join(l for l in nodes[0]["help_text"].split("\n") if not l.startswith("  repl ") and "REPL" not in l).replace("\n\n\n", "\n\n")
text = json.dumps({"prog": prog, "nodes": nodes}, ensure_ascii=False, separators=(",", ":"))
assert '"####' not in text
print(f"// Generated by tools/gen_spec.py from the Click definition. Do not edit.\nnamespace {ns}\n\npub const SPEC: str = r####\"{text}\"####")
