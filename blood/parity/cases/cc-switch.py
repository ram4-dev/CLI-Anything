"""Every cc-switch command, its errors and the live config files it writes, against SQLite databases of our own."""
import json
from _checks import answers_describe

MASKS = [
    (r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", "<DT>"),
]

SEED = r'''
import json, os, sqlite3, sys, time
p = sys.argv[1]
os.makedirs(os.path.dirname(p), exist_ok=True)
db = sqlite3.connect(p)
db.executescript("""
CREATE TABLE providers (
  id TEXT, app_type TEXT, name TEXT, category TEXT, is_current INTEGER, sort_index INTEGER, settings_config TEXT
);
CREATE TABLE proxy_config (
  app_type TEXT, enabled INTEGER, listen_address TEXT, listen_port INTEGER,
  proxy_enabled INTEGER, auto_failover_enabled INTEGER, max_retries INTEGER, live_takeover_active INTEGER
);
CREATE TABLE mcp_servers (
  id TEXT, name TEXT, description TEXT,
  enabled_claude INTEGER, enabled_codex INTEGER, enabled_gemini INTEGER,
  enabled_opencode INTEGER, enabled_openclaw INTEGER, enabled_hermes INTEGER
);
CREATE TABLE skills (
  id TEXT, name TEXT, description TEXT, repo_owner TEXT, repo_name TEXT,
  enabled_claude INTEGER, enabled_codex INTEGER, enabled_gemini INTEGER,
  enabled_opencode INTEGER, enabled_openclaw INTEGER, enabled_hermes INTEGER
);
CREATE TABLE skill_repos (owner TEXT, name TEXT, branch TEXT, enabled INTEGER);
CREATE TABLE proxy_request_logs (
  app_type TEXT, model TEXT, status_code INTEGER, input_tokens INTEGER, output_tokens INTEGER,
  total_cost_usd REAL, latency_ms INTEGER, created_at INTEGER
);
CREATE TABLE settings (key TEXT, value TEXT);
CREATE TABLE session_log_sync (file_path TEXT, last_modified TEXT, last_synced_at TEXT);
""")
def prov(i, app, name, cat, cur, sort, cfg):
    db.execute("INSERT INTO providers VALUES (?,?,?,?,?,?,?)", (i, app, name, cat, cur, sort, json.dumps(cfg)))
prov("c1","claude","Claude Official","official",1,1,{"env":{"ANTHROPIC_TOKEN":"sk-1234567890abcdef","MODEL":"claude","SHORT_TOKEN":"abc"}})
prov("c2","claude","Backup",None,0,2,{"env":{"API_KEY":"short"}})
prov("x1","codex","Codex One",None,1,1,{"config":"model = \"gpt-5\"\nbase_url = \"http://x\"\n[model_providers.x]\nbase_url = \"http://x\"\n","auth":{"OPENAI_API_KEY":"sk-abcdef1234567890"}})
prov("g1","gemini","Gemini","custom",1,1,{"env":{"GEMINI_API_KEY":"sk-gemini-1234567890abcdef"},"config":{"theme":"dark"}})
prov("o1","opencode","OpenCode","custom",1,1,{"settingsConfig":{"type":"openai","options":{"apiKey":"sk-opencode-1234567890abcdef"}}})
prov("w1","openclaw","OpenClaw","custom",1,1,{"gateway":{"port":18789},"api_key":"sk-openclaw-1234567890abcd"})
prov("h1","hermes","Hermes","custom",1,1,{"config":"model: hermes\n"})
db.execute("INSERT INTO proxy_config VALUES (?,?,?,?,?,?,?,?)", ("claude",1,"127.0.0.1",8765,1,0,3,1))
db.execute("INSERT INTO mcp_servers VALUES (?,?,?,?,?,?,?,?,?)", ("mcp-1-"+("x"*40),"Server A","Un servidor de prueba con descripción larga que supera los cincuenta caracteres seguro",1,0,1,0,0,1))
db.execute("INSERT INTO mcp_servers VALUES (?,?,?,?,?,?,?,?,?)", ("m2","Server B",None,0,0,0,0,0,0))
db.execute("INSERT INTO skills VALUES (?,?,?,?,?,?,?,?,?,?,?)", ("s1","Skill A","A skill","owner","repo",1,1,0,0,0,0))
db.execute("INSERT INTO skills VALUES (?,?,?,?,?,?,?,?,?,?,?)", ("s2","Skill B",None,None,None,0,0,0,0,0,1))
db.execute("INSERT INTO skill_repos VALUES (?,?,?,?)", ("owner","repo","main",1))
db.execute("INSERT INTO skill_repos VALUES (?,?,?,?)", ("other","thing","dev",0))
now=int(time.time())
db.execute("INSERT INTO proxy_request_logs VALUES (?,?,?,?,?,?,?,?)", ("claude","claude-sonnet-4-6",200,1000,500,"0.0123",1234,now-100))
db.execute("INSERT INTO proxy_request_logs VALUES (?,?,?,?,?,?,?,?)", ("claude","claude-sonnet-4-6",200,2000,1000,"0.0200",2500,now-50))
db.execute("INSERT INTO proxy_request_logs VALUES (?,?,?,?,?,?,?,?)", ("codex","gpt-5",500,None,None,None,999,now-10))
db.execute("INSERT INTO proxy_request_logs VALUES (?,?,?,?,?,?,?,?)", ("codex","gpt-5",200,300,700,"0.5",888,now-4000000))
db.execute("INSERT INTO settings VALUES (?,?)", ("theme","dark"))
db.execute("INSERT INTO settings VALUES (?,?)", ("api_key","sk-super-secret-1234567890abcd"))
db.execute("INSERT INTO settings VALUES (?,?)", ("hotkey","ctrl+k"))
db.execute("INSERT INTO session_log_sync VALUES (?,?,?)", ("/home/x/.claude/projects/abc/session.jsonl","2024-01-02T03:04:05Z","2024-01-02T04:00:00Z"))
db.execute("INSERT INTO session_log_sync VALUES (?,?,?)", ("/x/.codex/s.jsonl","2024-02-02T03:04:05","2024-02-02T04:00:00"))
db.commit(); db.close()
'''

SEED_CMD = ["sh", 'mkdir -p "$HOME/.cc-switch" && python3 seed.py "$HOME/.cc-switch/cc-switch.db"']

both = lambda *a: [list(a), ["--json"] + list(a)]
HELP = [["--help"]] + [[g, "--help"] for g in ("providers", "proxy", "mcp", "skills", "usage", "settings", "sessions")] + [[g, "status", "--help"] for g in ("providers",)] if False else [["--help"]] + [[g, "--help"] for g in ("providers", "proxy", "mcp", "skills", "usage", "settings", "sessions")] + [["providers", "list", "--help"], ["mcp", "enable", "--help"], ["proxy", "config", "--help"], ["settings", "set", "--help"]]

CASES = [
    ("help", HELP),
    ("usage errors", [["nope"], ["providers"], ["providers", "list", "--app", "zzz"], ["providers", "list", "--app", "CLAUDE", "--json"], ["--json", "providers", "list", "--app", "ZZZ"], ["usage", "stats", "--days", "x"], ["mcp", "enable", "x"], ["settings", "set", "k"], ["providers", "get", "x"], ["--json"], ["--json", "nope"]]),
    ("empty database", [("write", "seed.py", SEED), SEED_CMD, ["providers", "list"]]),
    ("read commands", [
        ("write", "seed.py", SEED), SEED_CMD,
        *both("status"), *both("providers", "list"),
        *both("providers", "list", "--app", "claude"),
        *both("providers", "list", "-a", "CLAUDE"),
        *both("providers", "get", "c1", "-a", "claude"),
        *both("providers", "get", "c2", "-a", "claude"),
        *both("proxy", "status"), *both("proxy", "status", "-a", "claude"), *both("proxy", "status", "-a", "codex"),
        *both("mcp", "list"), *both("skills", "list"), *both("skills", "repos"),
        *both("usage", "stats"), *both("usage", "stats", "-a", "claude"), *both("usage", "stats", "-d", "5"),
        *both("usage", "logs"), *both("usage", "logs", "-a", "codex", "-n", "2"),
        *both("settings", "list"), *both("settings", "get", "theme"), *both("settings", "get", "api_key"), *both("settings", "get", "nope"),
        *both("sessions", "list"), *both("sessions", "list", "-a", "claude"), *both("sessions", "list", "-a", "hermes"),
        *both("providers", "get", "nope", "-a", "claude"),
    ]),
    ("writes db", [
        ("write", "seed.py", SEED), SEED_CMD,
        ["settings", "set", "theme", "light"], ["settings", "get", "theme"],
        ["settings", "set", "db_token", "sk-1234567890abcdefghij"],
        ["--json", "settings", "list"], ["settings", "list"], ["settings", "get", "db_token"],
        ["mcp", "enable", "m2", "-a", "claude"], ["mcp", "enable", "m2", "-a", "codex", "--off"], ["mcp", "list"],
        ["--json", "mcp", "list"], ["mcp", "enable", "nope", "-a", "claude"],
        ["proxy", "config", "-a", "claude", "--set-port", "9999", "--disable", "--failover"],
        ["proxy", "status", "-a", "claude"],
        ["proxy", "config", "-a", "codex"], ["proxy", "config", "-a", "codex", "--set-port", "1"],
    ]),
    ("set-current configs", [
        ("write", "seed.py", SEED), SEED_CMD,
        ["providers", "set-current", "c2", "-a", "claude"], ["providers", "list", "-a", "claude"],
        ["providers", "set-current", "x1", "-a", "codex"],
        ["providers", "set-current", "g1", "-a", "gemini"],
        ["providers", "set-current", "o1", "-a", "opencode"],
        ["providers", "set-current", "w1", "-a", "openclaw"],
        ["providers", "set-current", "h1", "-a", "hermes"],
        ["providers", "set-current", "nope", "-a", "claude"],
    ]),
    ("set-current merges existing", [
        ("write", "seed.py", SEED), SEED_CMD,
        ("write", "in/settings.json", json.dumps({"model":"keep","env":{"KEEP":"1","ANTHROPIC_TOKEN":"old"},"other":{"a":1}}, indent=2)),
        ("write", "in/config.toml", 'approval_policy = "never"\nmodel = "old"\n\n[model_providers.x]\nbase_url = "http://old"\nname = "old"\n\n[other]\nk = 1\n'),
        ("write", "in/.env", "# comment\nGEMINI_API_KEY=old\n\nexport NOT_A_KEY\nKEEP_ME=1\n"),
        ("write", "in/opencode.json", json.dumps({"provider":{"other":{"x":1}},"theme":"dark"}, indent=2)),
        ("sh", 'mkdir -p "$HOME/.claude" "$HOME/.codex" "$HOME/.gemini" "$HOME/.config/opencode" && cp in/settings.json "$HOME/.claude/settings.json" && cp in/config.toml "$HOME/.codex/config.toml" && cp in/.env "$HOME/.gemini/.env" && cp in/opencode.json "$HOME/.config/opencode/opencode.json"'),
        ["providers", "set-current", "c1", "-a", "claude"],
        ["providers", "set-current", "x1", "-a", "codex"],
        ["providers", "set-current", "g1", "-a", "gemini"],
        ["providers", "set-current", "o1", "-a", "opencode"],
    ]),
]
IO = {"plain": ["--help"], "json": ["--json", "--help"], "bad": ["nope"]}

ODDSEED = r'''
import json, os, sqlite3, sys, time
p = sys.argv[1]; os.makedirs(os.path.dirname(p), exist_ok=True)
db = sqlite3.connect(p)
db.executescript(open("schema.sql").read())
def prov(i, app, name, cat, cur, sort, cfg_text):
    db.execute("INSERT INTO providers VALUES (?,?,?,?,?,?,?)", (i, app, name, cat, cur, sort, cfg_text))
nested = {"env": {"ANTHROPIC_AUTH_TOKEN": "sk-1234567890abcdef", "API_KEY": "short", "password": 123, "secret": {"a": 1}, "list_tokens": [{"token": "sk-validvalue1234567890"}, "x"], "nested": {"api_key": "sk-anotherlong12345678", "model": "m"}}, "Authorization": "Bearer abcdefghijklmnop", "\U0001f525Token": "\u00f1and\u00fa1234567890", "None": None, "num": 1.5, "bool": True, "arr": ["a", "b"], "empty": {}, "emptylist": []}
prov("odd1", "claude", "Nombre \u00f1 \U0001f680", "", 1, -2, json.dumps(nested, ensure_ascii=False))
prov("broken", "claude", "Broken", None, 0, 3, "{not json")
prov("nullcfg", "claude", "Null", None, 0, 4, "null")
prov("listcfg", "claude", "List", None, 0, 5, "[1, 2]")
prov("numcfg", "claude", "Num", None, 0, 6, "42")
prov("emoji", "claude", "\U0001f600" * 30, "cat\U0001f600", 0, 7, "{}")
db.execute("INSERT INTO proxy_config VALUES (?,?,?,?,?,?,?,?)", ("claude",1,"::1",0,0,1,-4,0))
db.execute("INSERT INTO mcp_servers VALUES (?,?,?,?,?,?,?,?,?)", ("id\U0001f600"+"z"*40, "N\U0001f600ame", "d"*80, 1,1,1,1,1,1))
db.execute("INSERT INTO mcp_servers VALUES (?,?,?,?,?,?,?,?,?)", ("", "vacio", "", 0,0,0,0,0,0))
for key, val in [
    ("API_KEY", "abcdefghijklmnop"), ("api_key", "abcdefghijklmnop"), ("x-api-key", "short"),
    ("Authorization", "Bearer 1234567890abcdef"), ("secret", "1234567890123"), ("hotkey", "ctrl+k"),
    ("key", "abcdefghijklmnop"), ("key_id", "abcdefghijklmnop"), ("monkey", "abcdefghijklmnop"),
    ("privateKey", "abcdefghijklmnop"), ("ACCESS_TOKEN", "abcdefghijklmnop"), ("my.token.value", "abcdefghijklmnop"),
    ("\u00f1and\u00fa_token", "abcdefghijklmnop"), ("token", "x"*200), ("plain", "y"*100),
    ("numstr", "12345"), ("empty", ""), ("nonekey", "None"),
]:
    db.execute("INSERT INTO settings VALUES (?,?)", (key, val))
db.execute("INSERT INTO settings VALUES (?,?)", ("nullval", None))
db.execute("INSERT INTO skill_repos VALUES (?,?,?,?)", ("\u00f1", "emoji\U0001f680", "", 1))
db.execute("INSERT INTO proxy_request_logs VALUES (?,?,?,?,?,?,?,?)", ("claude", "\U0001f600"*30, 200, -5, 12, "1.5", -3, 1750000000))
db.execute("INSERT INTO proxy_request_logs VALUES (?,?,?,?,?,?,?,?)", ("claude", "m", 200, None, None, "0.0", 0, 1750000001))
db.execute("INSERT INTO session_log_sync VALUES (?,?,?)", ("/tmp/"+"p"*80+"\u00f1", 123, None))
db.commit(); db.close()
'''

SCHEMA = r'''
CREATE TABLE providers (id TEXT, app_type TEXT, name TEXT, category TEXT, is_current INTEGER, sort_index INTEGER, settings_config TEXT);
CREATE TABLE proxy_config (app_type TEXT, enabled INTEGER, listen_address TEXT, listen_port INTEGER, proxy_enabled INTEGER, auto_failover_enabled INTEGER, max_retries INTEGER, live_takeover_active INTEGER);
CREATE TABLE mcp_servers (id TEXT, name TEXT, description TEXT, enabled_claude INTEGER, enabled_codex INTEGER, enabled_gemini INTEGER, enabled_opencode INTEGER, enabled_openclaw INTEGER, enabled_hermes INTEGER);
CREATE TABLE skills (id TEXT, name TEXT, description TEXT, repo_owner TEXT, repo_name TEXT, enabled_claude INTEGER, enabled_codex INTEGER, enabled_gemini INTEGER, enabled_opencode INTEGER, enabled_openclaw INTEGER, enabled_hermes INTEGER);
CREATE TABLE skill_repos (owner TEXT, name TEXT, branch TEXT, enabled INTEGER);
CREATE TABLE proxy_request_logs (app_type TEXT, model TEXT, status_code INTEGER, input_tokens INTEGER, output_tokens INTEGER, total_cost_usd REAL, latency_ms INTEGER, created_at INTEGER);
CREATE TABLE settings (key TEXT, value TEXT);
CREATE TABLE session_log_sync (file_path TEXT, last_modified TEXT, last_synced_at TEXT);
'''

OLDSEED = r'''
import os, sqlite3, sys
p = sys.argv[1]; os.makedirs(os.path.dirname(p), exist_ok=True)
db = sqlite3.connect(p)
db.executescript(open("oldschema.sql").read())
db.execute("INSERT INTO providers VALUES (?,?,?,?,?,?)", ("p", "claude", "Old", 1, 1, "{}"))
db.execute("INSERT INTO proxy_config VALUES (?,?,?,?,?,?,?)", ("claude",1,"127.0.0.1",1,1,1,1))
db.execute("INSERT INTO mcp_servers VALUES (?,?,?,?,?)", ("m","M","d",1,0))
db.execute("INSERT INTO skills VALUES (?,?,?,?,?,?)", ("s","S","d","o","r",1))
db.commit(); db.close()
'''

OLDSCHEMA = r'''
CREATE TABLE providers (id TEXT, app_type TEXT, name TEXT, is_current INTEGER, sort_index INTEGER, settings_config TEXT);
CREATE TABLE proxy_config (app_type TEXT, enabled INTEGER, listen_address TEXT, listen_port INTEGER, proxy_enabled INTEGER, auto_failover_enabled INTEGER, max_retries INTEGER);
CREATE TABLE mcp_servers (id TEXT, name TEXT, description TEXT, enabled_claude INTEGER, enabled_codex INTEGER);
CREATE TABLE skills (id TEXT, name TEXT, description TEXT, repo_owner TEXT, repo_name TEXT, enabled_gemini INTEGER);
CREATE TABLE skill_repos (owner TEXT, name TEXT, branch TEXT, enabled INTEGER);
CREATE TABLE proxy_request_logs (app_type TEXT, model TEXT, status_code INTEGER, input_tokens INTEGER, output_tokens INTEGER, total_cost_usd REAL, latency_ms INTEGER, created_at INTEGER);
CREATE TABLE settings (key TEXT, value TEXT);
CREATE TABLE session_log_sync (file_path TEXT, last_modified TEXT, last_synced_at TEXT);
'''

EMPTYPY = 'import os, sqlite3, sys\np=sys.argv[1]; os.makedirs(os.path.dirname(p), exist_ok=True); db=sqlite3.connect(p); db.executescript(open("schema.sql").read()); db.commit(); db.close()\n'

CASES += [
    ("empty tables", [
        ("write", "schema.sql", SCHEMA), ("write", "empty.py", EMPTYPY),
        ("sh", 'mkdir -p "$HOME/.cc-switch" && python3 empty.py "$HOME/.cc-switch/cc-switch.db"'),
        *both("status"), *both("providers", "list"), *both("providers", "list", "-a", "claude"),
        *both("mcp", "list"), *both("skills", "list"), *both("skills", "repos"),
        *both("usage", "stats"), *both("usage", "logs"), *both("settings", "list"),
        *both("sessions", "list"), *both("proxy", "status"),
    ]),
    ("odd data", [
        ("write", "schema.sql", SCHEMA), ("write", "seed.py", ODDSEED),
        ("sh", 'mkdir -p "$HOME/.cc-switch" && python3 seed.py "$HOME/.cc-switch/cc-switch.db"'),
        *both("status"), *both("providers", "list"), *both("providers", "list", "-a", "claude"),
        *both("providers", "get", "odd1", "-a", "claude"),
        *both("providers", "get", "broken", "-a", "claude"),
        *both("providers", "get", "nullcfg", "-a", "claude"),
        *both("providers", "get", "listcfg", "-a", "claude"),
        *both("providers", "get", "numcfg", "-a", "claude"),
        *both("proxy", "status"), *both("mcp", "list"), *both("skills", "repos"),
        *both("settings", "list"), *both("settings", "get", "token"), *both("settings", "get", "nullval"),
        *both("usage", "stats"), *both("usage", "logs"), *both("sessions", "list"),
        *both("providers", "get", "\U0001f600", "-a", "claude"),
        *both("settings", "set", "API_KEY", "nueva-clave-larga-123456"),
        *both("settings", "get", "API_KEY"),
        ["--json", "settings", "set", "theme", "x"],
    ]),
    ("odd schema", [
        ("write", "seed.py", OLDSEED), ("write", "oldschema.sql", OLDSCHEMA),
        ("sh", 'mkdir -p "$HOME/.cc-switch" && python3 seed.py "$HOME/.cc-switch/cc-switch.db"'),
        *both("providers", "list"), *both("providers", "get", "p", "-a", "claude"),
        *both("proxy", "status"), *both("mcp", "list"), *both("mcp", "enable", "m", "-a", "hermes"),
        *both("skills", "list"), *both("usage", "stats"), *both("settings", "list"), *both("sessions", "list"),
    ]),
    ("numbers", [
        ("write", "seed.py", SEED),
        ("sh", 'mkdir -p "$HOME/.cc-switch" && python3 seed.py "$HOME/.cc-switch/cc-switch.db" && python3 -c \'import os,sqlite3,time; db=sqlite3.connect(os.environ["HOME"]+"/.cc-switch/cc-switch.db"); now=int(time.time()); db.execute("INSERT INTO proxy_request_logs VALUES (?,?,?,?,?,?,?,?)", ("hermes","big-model",200,9007199254740993,9007199254740995,1.5,10,now-5)); db.commit()\''),
        ["usage", "stats", "--days", "99999999999999999999"],
        ["usage", "stats", "--days", "9" * 4301],
        ["usage", "stats", "--days", "0" * 4301],
        ["usage", "stats", "--days=" + "9" * 4301],
        ["usage", "stats", "--days", "9" * 4301, "--app", "zzz"],
        ["usage", "logs", "-n", "9" * 4301],
        ["sessions", "list", "-n" + "9" * 4301],
        ["proxy", "config", "--set-port=" + "9" * 4301],
        ["usage", "stats", "-d", "0"], ["usage", "stats", "-d", "-5"],
        ["usage", "logs", "-n", "99999999999999999999"],
        ["usage", "logs", "-n", "-3"], ["usage", "logs", "-n", "0"],
        ["proxy", "config", "--set-port", "99999999999999999999"],
        ["proxy", "config", "--set-port", "-1"], ["proxy", "config", "--set-port", "0"],
        ["sessions", "list", "-n", "99999999999999999999"], ["sessions", "list", "-n", "-1"],
        ["providers", "list", "--app", ""], ["mcp", "enable", "m2", "-a", "claude", "--off", "--on"],
        ["mcp", "enable", "m2", "-a", "claude", "--on", "--off"],
        ["providers", "set-current", "c1", "-a", "CLAUDE"],
    ]),
    ("database paths", [
        ("write", "seed.py", SEED),
        ("sh", 'mkdir -p "$HOME/.cc-switch" db && python3 seed.py "$HOME/.cc-switch/cc-switch.db" && python3 seed.py db/custom.db && python3 seed.py "db/a#b?c%d.db" && python3 seed.py "db/..x.db" && ln -s db/custom.db link.db'),
        *both("--db", "db/custom.db", "status"),
        *both("--db", "link.db", "status"),
        *both("--db", "db/a#b?c%d.db", "status"),
        *both("--db", "db/..x.db", "status"),
        ["--db", "", "status"],
        ["--db", "missing/dir/x.db", "status"],
        ["--db", "db", "status"],
        ["--db", "seed.py", "status"],
        ["--db", ":memory:", "status"],
        ["--db", "~/x.db", "status"],
        ["--db", "/dev/null", "status"],
        *both("--db", "db/custom.db", "--json", "providers", "list"),
    ]),
    ("environment", [
        ("write", "seed.py", SEED),
        ("sh", 'mkdir -p "$HOME/.cc-switch" "$HOME/alt/.cc-switch" && python3 seed.py "$HOME/.cc-switch/cc-switch.db" && python3 seed.py "$HOME/alt/.cc-switch/cc-switch.db"'),
        *both("status"),
        ("env", {"CCSWITCH_HOME": "{HOME}/alt"}),
        *both("status"),
        ("env", {"CCSWITCH_HOME": "."}),
        ("sh", 'mkdir -p .cc-switch && python3 seed.py .cc-switch/cc-switch.db'),
        *both("status"),
        ("env", {"CCSWITCH_HOME": ""}),
        *both("status"),
        ("env", {"CCSWITCH_HOME": "{HOME}/none"}),
        *both("status"),
        ("env", {"CCSWITCH_HOME": "bad\udcffhome"}),
        *both("status"),
    ]),
]


def env_nonutf8(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or pf != bf or len(pl) < 2: return False
    for (pargs, pc, po, pe), (bargs, bc, bo, be) in zip(pl[:-2], bl[:-2]):
        if pargs != bargs or pc != bc or po != bo or pe != be: return False
    for (pargs, pc, po, pe), (bargs, bc, bo, be) in zip(pl[-2:], bl[-2:]):
        if pargs != bargs or pc != 1 or bc != 1 or po != bo or po != "": return False
        if pe != "CRASH sqlite3.OperationalError: unable to open database file\n": return False
        if be != "CRASH RuntimeError: CCSWITCH_HOME is not valid UTF-8\n": return False
    return True

ACCEPTED = {
    "environment": ("A non-UTF-8 CCSWITCH_HOME is refused with a clear error and never treated as unset", env_nonutf8),
}

SEED_IN = 'mkdir -p "$HOME/.cc-switch" && python3 seed.py "$HOME/.cc-switch/cc-switch.db"'

def put_in(name, content, dest):
    return [("write", f"in/{name}", content), ("sh", f'mkdir -p "$(dirname "$HOME/{dest}")" && cp "in/{name}" "$HOME/{dest}"')]

def sh_in(cmd):
    return ("sh", cmd)

MODE_PY = """import os, stat, sys
home = os.environ["HOME"]
for rel in sys.argv[1:]:
    p = home + "/" + rel
    print(oct(stat.S_IMODE(os.stat(p).st_mode)) if os.path.exists(p) else "missing")
"""

FILE_CASES = [
    ("files: idempotent", [
        ("write", "seed.py", SEED), sh_in(SEED_IN),
        ["providers", "set-current", "c2", "-a", "claude"], ["providers", "set-current", "c2", "-a", "claude"],
        ["providers", "set-current", "x1", "-a", "codex"], ["providers", "set-current", "x1", "-a", "codex"],
        ["providers", "set-current", "g1", "-a", "gemini"], ["providers", "set-current", "g1", "-a", "gemini"],
        ["providers", "set-current", "o1", "-a", "opencode"], ["providers", "set-current", "o1", "-a", "opencode"],
        ["providers", "set-current", "w1", "-a", "openclaw"], ["providers", "set-current", "w1", "-a", "openclaw"],
        ["providers", "set-current", "h1", "-a", "hermes"], ["providers", "set-current", "h1", "-a", "hermes"],
        sh_in('python3 -c "import os,stat,sys; print(oct(stat.S_IMODE(os.stat(sys.argv[1]).st_mode)))" "$HOME/.claude/settings.json" > mode-claude.txt; python3 -c "import os,stat,sys; print(oct(stat.S_IMODE(os.stat(sys.argv[1]).st_mode)))" "$HOME/.codex/config.toml" > mode-codex.txt; python3 -c "import os,stat,sys; print(oct(stat.S_IMODE(os.stat(sys.argv[1]).st_mode)))" "$HOME/.gemini/.env" > mode-env.txt; python3 -c "import os,stat,sys; print(oct(stat.S_IMODE(os.stat(sys.argv[1]).st_mode)))" "$HOME/.codex/auth.json" > mode-auth.txt'),
    ]),
    ("files: damaged json", [
        ("write", "seed.py", SEED), *put_in("settings.json", "{bad json", ".claude/settings.json"),
        *put_in("opencode.json", "not json", ".config/opencode/opencode.json"),
        sh_in(SEED_IN),
        ["providers", "set-current", "c2", "-a", "claude"], ["providers", "set-current", "o1", "-a", "opencode"],
        ["providers", "list", "-a", "claude"],
    ]),
    ("files: damaged toml", [
        ("write", "seed.py", SEED),
        *put_in("config.toml", 'model = "ok"\n[model_providers.x\nbroken\n', ".codex/config.toml"),
        sh_in(SEED_IN),
        ["providers", "set-current", "x1", "-a", "codex"],
        ["providers", "list", "-a", "codex"],
        *put_in("config2.toml", "not = toml = at all\n", ".codex/config.toml"),
        ["providers", "set-current", "x1", "-a", "codex"],
    ]),
    ("files: damaged env bytes", [
        ("write", "seed.py", SEED),
        sh_in(SEED_IN + ' && mkdir -p "$HOME/.gemini" && printf "A=\\377\\n" > "$HOME/.gemini/.env"'),
        ["providers", "set-current", "g1", "-a", "gemini"], ["providers", "list", "-a", "gemini"],
    ]),
    ("files: read-only", [
        ("write", "seed.py", SEED),
        *put_in("settings.json", '{"env": {"KEEP": "1"}, "x": 1}', ".claude/settings.json"),
        *put_in("config.toml", 'model = "old"\nother = 1\n', ".codex/config.toml"),
        sh_in(SEED_IN + ' && chmod 444 "$HOME/.claude/settings.json" "$HOME/.codex/config.toml"'),
        ["providers", "set-current", "c2", "-a", "claude"], ["providers", "set-current", "x1", "-a", "codex"],
        ["providers", "list", "-a", "claude"], ["providers", "list", "-a", "codex"],
    ]),
    ("files: symlink", [
        ("write", "seed.py", SEED),
        *put_in("real_settings.json", '{"env": {"KEEP": "1"}}', "real_settings.json"),
        sh_in(SEED_IN + ' && mkdir -p "$HOME/.claude" && ln -s ../real_settings.json "$HOME/.claude/settings.json"'),
        ["providers", "set-current", "c1", "-a", "claude"], ["providers", "list", "-a", "claude"],
    ]),
    ("files: dangling symlink", [
        ("write", "seed.py", SEED),
        sh_in(SEED_IN + ' && mkdir -p "$HOME/.claude" && ln -s ../nowhere.json "$HOME/.claude/settings.json"'),
        ["providers", "set-current", "c1", "-a", "claude"],
    ]),
    ("files: link loop", [
        ("write", "seed.py", SEED),
        sh_in(SEED_IN + ' && mkdir -p "$HOME/.claude" && ln -s settings.json "$HOME/.claude/settings.json"'),
        ["providers", "set-current", "c1", "-a", "claude"],
    ]),
    ("files: overwrite existing differs", [
        ("write", "seed.py", SEED),
        *put_in("openclaw.json", '{"old": true}', ".openclaw/openclaw.json"),
        *put_in("config.yaml", 'old: true\n', ".hermes/config.yaml"),
        *put_in("settings.json", '{"old": true}', ".gemini/settings.json"),
        *put_in("auth.json", '{"old": true}', ".codex/auth.json"),
        ("write", "modes.py", MODE_PY),
        sh_in(SEED_IN),
        ["providers", "set-current", "w1", "-a", "openclaw"], ["providers", "set-current", "h1", "-a", "hermes"],
        ["providers", "set-current", "g1", "-a", "gemini"], ["providers", "set-current", "x1", "-a", "codex"],
        sh_in('python3 modes.py .openclaw/openclaw.json.bak .hermes/config.yaml.bak .gemini/settings.json.bak .codex/auth.json.bak > bakmodes.txt'),
        ["providers", "list", "-a", "openclaw"], ["providers", "list", "-a", "gemini"],
    ]),
    ("files: overwrite existing same", [
        ("write", "seed.py", SEED),
        *put_in("openclaw.json", json.dumps({"gateway":{"port":18789},"api_key":"sk-openclaw-1234567890abcd"}, indent=2) + "\n", ".openclaw/openclaw.json"),
        sh_in(SEED_IN),
        ["providers", "set-current", "w1", "-a", "openclaw"],
    ]),
    ("files: odd existing shapes", [
        ("write", "seed.py", SEED),
        *put_in("settings.json", '[1, 2]', ".claude/settings.json"),
        *put_in("opencode.json", '[1, 2]', ".config/opencode/opencode.json"),
        *put_in("gsettings.json", '[1, 2]', ".gemini/settings.json"),
        ("write", "modes.py", MODE_PY),
        sh_in(SEED_IN),
        ["providers", "set-current", "c1", "-a", "claude"], ["providers", "set-current", "o1", "-a", "opencode"],
        ["providers", "set-current", "g1", "-a", "gemini"],
        *put_in("settings2.json", '{"env": ["x"], "model": "keep"}', ".claude/settings.json"),
        ["providers", "set-current", "c1", "-a", "claude"],
        *put_in("opencode2.json", '{"provider": "bad", "keep": 1}', ".config/opencode/opencode.json"),
        ["providers", "set-current", "o1", "-a", "opencode"],
        sh_in('python3 modes.py .claude/settings.json.bak .claude/settings.json.bak.1 .config/opencode/opencode.json.bak .config/opencode/opencode.json.bak.1 .gemini/settings.json.bak > bakmodes.txt'),
    ]),
    ("files: parent is file", [
        ("write", "seed.py", SEED),
        *put_in("notadir", 'not a folder', ".claude"),
        sh_in(SEED_IN),
        ["providers", "set-current", "c1", "-a", "claude"],
        sh_in('mkdir -p "$HOME/.codex/config.toml"'),
        ["providers", "set-current", "x1", "-a", "codex"],
    ]),
    ("files: read-only folder", [
        ("write", "seed.py", SEED),
        *put_in("settings.json", '{"env": {"KEEP": "1"}}', ".claude/settings.json"),
        sh_in(SEED_IN + ' && chmod 555 "$HOME/.claude"'),
        ["providers", "set-current", "c1", "-a", "claude"],
        sh_in('chmod 755 "$HOME/.claude"'),
    ]),
    ("files: read-only folder new file", [
        ("write", "seed.py", SEED),
        sh_in(SEED_IN + ' && mkdir -p "$HOME/.claude" && chmod 555 "$HOME/.claude"'),
        ["providers", "set-current", "c1", "-a", "claude"],
        sh_in('chmod 755 "$HOME/.claude"'),
    ]),
    ("files: empty home", [
        ("write", "seed.py", SEED),
        sh_in('mkdir -p db && python3 seed.py db/db.sqlite && chmod 555 .'),
        ("env", {"HOME": ""}),
        ["--db", "db/db.sqlite", "status"],
        ["--db", "db/db.sqlite", "providers", "set-current", "c1", "-a", "claude"],
        ("env", {"HOME": "   "}),
        ["--db", "db/db.sqlite", "providers", "set-current", "c1", "-a", "claude"],
        sh_in('chmod 755 .'),
    ]),
]
CASES += FILE_CASES + [("describe", [["--describe"]])]

# One character from every Unicode 15.0 block (surrogates excluded), to compare key masking.
BLOCK_REPS = [0x20,0xa1,0x100,0x180,0x250,0x2b0,0x300,0x370,0x400,0x500,0x531,0x591,0x606,0x700,0x750,0x780,0x7c0,0x800,0x840,0x860,0x870,0x8a0,0x900,0x980,0xa01,0xa81,0xb01,0xb82,0xc00,0xc80,0xd00,0xd81,0xe01,0xe81,0xf00,0x1000,0x10a0,0x1100,0x1200,0x1380,0x13a0,0x1400,0x1681,0x16a0,0x1700,0x1720,0x1740,0x1760,0x1780,0x1800,0x18b0,0x1900,0x1950,0x1980,0x19e0,0x1a00,0x1a20,0x1ab0,0x1b00,0x1b80,0x1bc0,0x1c00,0x1c50,0x1c80,0x1c90,0x1cc0,0x1cd0,0x1d00,0x1d80,0x1dc0,0x1e00,0x1f00,0x2010,0x2070,0x20a0,0x20d0,0x2100,0x2150,0x2190,0x2200,0x2300,0x2400,0x2440,0x2460,0x2500,0x2580,0x25a0,0x2600,0x2700,0x27c0,0x27f0,0x2800,0x2900,0x2980,0x2a00,0x2b00,0x2c00,0x2c60,0x2c80,0x2d00,0x2d30,0x2d80,0x2de0,0x2e00,0x2e80,0x2f00,0x2ff0,0x3001,0x3041,0x30a0,0x3105,0x3131,0x3190,0x31a0,0x31c0,0x31f0,0x3200,0x3300,0x3400,0x4dc0,0x4e00,0xa000,0xa490,0xa4d0,0xa500,0xa640,0xa6a0,0xa700,0xa720,0xa800,0xa830,0xa840,0xa880,0xa8e0,0xa900,0xa930,0xa960,0xa980,0xa9e0,0xaa00,0xaa60,0xaa80,0xaae0,0xab01,0xab30,0xab70,0xabc0,0xac00,0xd7b0,0xe000,0xf900,0xfb00,0xfb50,0xfe00,0xfe10,0xfe20,0xfe30,0xfe50,0xfe70,0xff01,0xfffc,0x10000,0x10080,0x10100,0x10140,0x10190,0x101d0,0x10280,0x102a0,0x102e0,0x10300,0x10330,0x10350,0x10380,0x103a0,0x10400,0x10450,0x10480,0x104b0,0x10500,0x10530,0x10570,0x10600,0x10780,0x10800,0x10840,0x10860,0x10880,0x108e0,0x10900,0x10920,0x10980,0x109a0,0x10a00,0x10a60,0x10a80,0x10ac0,0x10b00,0x10b40,0x10b60,0x10b80,0x10c00,0x10c80,0x10d00,0x10e60,0x10e80,0x10efd,0x10f00,0x10f30,0x10f70,0x10fb0,0x10fe0,0x11000,0x11080,0x110d0,0x11100,0x11150,0x11180,0x111e1,0x11200,0x11280,0x112b0,0x11300,0x11400,0x11480,0x11580,0x11600,0x11660,0x11680,0x11700,0x11800,0x118a0,0x11900,0x119a0,0x11a00,0x11a50,0x11ab0,0x11ac0,0x11b00,0x11c00,0x11c70,0x11d00,0x11d60,0x11ee0,0x11f00,0x11fb0,0x11fc0,0x12000,0x12400,0x12480,0x12f90,0x13000,0x13440,0x14400,0x16800,0x16a40,0x16a70,0x16ad0,0x16b00,0x16e40,0x16f00,0x16fe0,0x17000,0x18800,0x18b00,0x18d00,0x1aff0,0x1b000,0x1b100,0x1b132,0x1b170,0x1bc00,0x1bca0,0x1cf00,0x1d000,0x1d100,0x1d200,0x1d2c0,0x1d2e0,0x1d300,0x1d360,0x1d400,0x1d800,0x1df00,0x1e000,0x1e030,0x1e100,0x1e290,0x1e2c0,0x1e4d0,0x1e7e0,0x1e800,0x1e900,0x1ec71,0x1ed01,0x1ee00,0x1f000,0x1f030,0x1f0a0,0x1f100,0x1f200,0x1f300,0x1f600,0x1f650,0x1f680,0x1f700,0x1f780,0x1f800,0x1f900,0x1fa00,0x1fa70,0x1fb00,0x20000,0x2a700,0x2b740,0x2b820,0x2ceb0,0x2f800,0x30000,0x31350,0xe0001,0xe0100,0xf0000,0x100000]
BLOCK_SEED = """import sqlite3, sys
reps = 0x20,0xa1,0x100,0x180,0x250,0x2b0,0x300,0x370,0x400,0x500,0x531,0x591,0x606,0x700,0x750,0x780,0x7c0,0x800,0x840,0x860,0x870,0x8a0,0x900,0x980,0xa01,0xa81,0xb01,0xb82,0xc00,0xc80,0xd00,0xd81,0xe01,0xe81,0xf00,0x1000,0x10a0,0x1100,0x1200,0x1380,0x13a0,0x1400,0x1681,0x16a0,0x1700,0x1720,0x1740,0x1760,0x1780,0x1800,0x18b0,0x1900,0x1950,0x1980,0x19e0,0x1a00,0x1a20,0x1ab0,0x1b00,0x1b80,0x1bc0,0x1c00,0x1c50,0x1c80,0x1c90,0x1cc0,0x1cd0,0x1d00,0x1d80,0x1dc0,0x1e00,0x1f00,0x2010,0x2070,0x20a0,0x20d0,0x2100,0x2150,0x2190,0x2200,0x2300,0x2400,0x2440,0x2460,0x2500,0x2580,0x25a0,0x2600,0x2700,0x27c0,0x27f0,0x2800,0x2900,0x2980,0x2a00,0x2b00,0x2c00,0x2c60,0x2c80,0x2d00,0x2d30,0x2d80,0x2de0,0x2e00,0x2e80,0x2f00,0x2ff0,0x3001,0x3041,0x30a0,0x3105,0x3131,0x3190,0x31a0,0x31c0,0x31f0,0x3200,0x3300,0x3400,0x4dc0,0x4e00,0xa000,0xa490,0xa4d0,0xa500,0xa640,0xa6a0,0xa700,0xa720,0xa800,0xa830,0xa840,0xa880,0xa8e0,0xa900,0xa930,0xa960,0xa980,0xa9e0,0xaa00,0xaa60,0xaa80,0xaae0,0xab01,0xab30,0xab70,0xabc0,0xac00,0xd7b0,0xe000,0xf900,0xfb00,0xfb50,0xfe00,0xfe10,0xfe20,0xfe30,0xfe50,0xfe70,0xff01,0xfffc,0x10000,0x10080,0x10100,0x10140,0x10190,0x101d0,0x10280,0x102a0,0x102e0,0x10300,0x10330,0x10350,0x10380,0x103a0,0x10400,0x10450,0x10480,0x104b0,0x10500,0x10530,0x10570,0x10600,0x10780,0x10800,0x10840,0x10860,0x10880,0x108e0,0x10900,0x10920,0x10980,0x109a0,0x10a00,0x10a60,0x10a80,0x10ac0,0x10b00,0x10b40,0x10b60,0x10b80,0x10c00,0x10c80,0x10d00,0x10e60,0x10e80,0x10efd,0x10f00,0x10f30,0x10f70,0x10fb0,0x10fe0,0x11000,0x11080,0x110d0,0x11100,0x11150,0x11180,0x111e1,0x11200,0x11280,0x112b0,0x11300,0x11400,0x11480,0x11580,0x11600,0x11660,0x11680,0x11700,0x11800,0x118a0,0x11900,0x119a0,0x11a00,0x11a50,0x11ab0,0x11ac0,0x11b00,0x11c00,0x11c70,0x11d00,0x11d60,0x11ee0,0x11f00,0x11fb0,0x11fc0,0x12000,0x12400,0x12480,0x12f90,0x13000,0x13440,0x14400,0x16800,0x16a40,0x16a70,0x16ad0,0x16b00,0x16e40,0x16f00,0x16fe0,0x17000,0x18800,0x18b00,0x18d00,0x1aff0,0x1b000,0x1b100,0x1b132,0x1b170,0x1bc00,0x1bca0,0x1cf00,0x1d000,0x1d100,0x1d200,0x1d2c0,0x1d2e0,0x1d300,0x1d360,0x1d400,0x1d800,0x1df00,0x1e000,0x1e030,0x1e100,0x1e290,0x1e2c0,0x1e4d0,0x1e7e0,0x1e800,0x1e900,0x1ec71,0x1ed01,0x1ee00,0x1f000,0x1f030,0x1f0a0,0x1f100,0x1f200,0x1f300,0x1f600,0x1f650,0x1f680,0x1f700,0x1f780,0x1f800,0x1f900,0x1fa00,0x1fa70,0x1fb00,0x20000,0x2a700,0x2b740,0x2b820,0x2ceb0,0x2f800,0x30000,0x31350,0xe0001,0xe0100,0xf0000,0x100000
db = sqlite3.connect(sys.argv[1])
for cp in reps:
    c = chr(cp)
    for k in ("q" + c + "token", c + "TOKEN"):
        db.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (k, "1234567890abcdef"))
for k in ("\u0130TOKEN", "TOKEN\u093e", "token\u0345x", "\u24b6", "q\u24b6token"):
    db.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (k, "1234567890abcdef"))
db.commit(); db.close()
"""
CASES.append(("masking key blocks", [
    ("write", "seed.py", SEED), SEED_CMD,
    ("write", "blocks.py", BLOCK_SEED),
    ("sh", 'python3 blocks.py "$HOME/.cc-switch/cc-switch.db"'),
    ["--json", "settings", "list"], ["settings", "list"],
    ["settings", "get", "\u0130TOKEN"], ["settings", "get", "TOKEN\u093e"],
    ["settings", "get", "token\u0345x"], ["settings", "get", "\u24b6"],
]))


import re as _re

def _entries(pair):
    return pair[0], pair[1]

def _json_body(obj):
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"

def _crash(klass, msg):
    return "CRASH " + klass + ": " + msg + "\n"

def damaged_toml_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if pf != bf or len(pl) != 3 or len(bl) != 3: return False
    if pl[1][1:] != bl[1][1:]: return False
    for i in (0, 2):
        pa, pc, po, pe = pl[i]; ba, bc, bo, be = bl[i]
        if pa != ba or pc != 1 or bc != 1 or po != bo or po != "": return False
        if not pe.startswith("Error: Invalid Codex config.toml: ") or not be.startswith("Error: Invalid Codex config.toml: "): return False
        if pe == be: return False
    return True

def readonly_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 4 or len(bl) != 4: return False
    if pl[0][2] != "  Written live config to: <BOX>/home/.claude/settings.json\nSwitched claude to provider: Backup\n": return False
    if pl[1][2] != "  Written live config to: <BOX>/home/.codex/config.toml\nSwitched codex to provider: Codex One\n": return False
    for i in (0, 1):
        pa, pc, po, pe = pl[i]; ba, bc, bo, be = bl[i]
        if pa != ba or pc != 0 or bc != 1 or pe != "" or bo != "": return False
    if bl[0][2] != "" or bl[1][2] != "": return False
    if bl[0][3] != _crash("PermissionError", "[Errno 13] Permission denied: '<BOX>/home/.claude/settings.json'"): return False
    if bl[1][3] != _crash("PermissionError", "[Errno 13] Permission denied: '<BOX>/home/.codex/config.toml'"): return False
    if pf.get("<BOX>/home/.claude/settings.json") != _json_body({"env": {"KEEP": "1", "API_KEY": "short"}, "x": 1}): return False
    if bf.get("<BOX>/home/.claude/settings.json") != '{"env": {"KEEP": "1"}, "x": 1}': return False
    if pf.get("<BOX>/home/.codex/auth.json") != _json_body({"OPENAI_API_KEY": "sk-abcdef1234567890"}): return False
    if "<BOX>/home/.codex/auth.json" in bf: return False
    if bf.get("<BOX>/home/.codex/config.toml") != 'model = "old"\nother = 1\n': return False
    if 'model = "gpt-5"' not in (pf.get("<BOX>/home/.codex/config.toml") or ""): return False
    # The database writes rolled back in Blood: c1 is still current and c2 is not.
    if not any("c1" in line and "*" in line for line in bl[2][2].splitlines()): return False
    if any("c2" in line and "*" in line for line in bl[2][2].splitlines()): return False
    if not any("c2" in line and "*" in line for line in pl[2][2].splitlines()): return False
    return True

MERGED_C1 = _json_body({"env": {"KEEP": "1", "ANTHROPIC_TOKEN": "sk-1234567890abcdef", "MODEL": "claude", "SHORT_TOKEN": "abc"}})
MERGED_C1_NOKeep = _json_body({"env": {"ANTHROPIC_TOKEN": "sk-1234567890abcdef", "MODEL": "claude", "SHORT_TOKEN": "abc"}})

def symlink_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if pl != bl: return False
    if pf.get("<BOX>/home/.claude/settings.json") != MERGED_C1: return False
    if pf.get("<BOX>/home/real_settings.json") != '{"env": {"KEEP": "1"}}': return False
    if bf.get("<BOX>/home/.claude/settings.json") != "-> ../real_settings.json": return False
    if bf.get("<BOX>/home/real_settings.json") != MERGED_C1: return False
    return True

def dangling_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if pl != bl: return False
    if pf.get("<BOX>/home/.claude/settings.json") != MERGED_C1_NOKeep: return False
    if "<BOX>/home/nowhere.json" in pf: return False
    if bf.get("<BOX>/home/.claude/settings.json") != "-> ../nowhere.json": return False
    if bf.get("<BOX>/home/nowhere.json") != MERGED_C1_NOKeep: return False
    return True

def link_loop_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 1 or len(bl) != 1: return False
    if pl[0][1] != 0 or pl[0][3] != "": return False
    if pl[0][2] != "  Written live config to: <BOX>/home/.claude/settings.json\nSwitched claude to provider: Claude Official\n": return False
    if bl[0][1] != 1 or bl[0][2] != "": return False
    if bl[0][3] != _crash("OSError", "[Errno 40] Too many levels of symbolic links: '<BOX>/home/.claude/settings.json'"): return False
    if pf.get("<BOX>/home/.claude/settings.json") != MERGED_C1_NOKeep: return False
    if bf.get("<BOX>/home/.claude/settings.json") != "-> settings.json": return False
    return True

def overwrite_differs_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 6 or len(bl) != 6: return False
    names = ["openclaw", "hermes", "gemini", "codex"]
    paths = {
        "openclaw": "<BOX>/home/.openclaw/openclaw.json",
        "hermes": "<BOX>/home/.hermes/config.yaml",
        "gemini": "<BOX>/home/.gemini/settings.json",
        "codex": "<BOX>/home/.codex/auth.json",
    }
    expected_new = {
        "openclaw": _json_body({"gateway": {"port": 18789}, "api_key": "sk-openclaw-1234567890abcd"}),
        "hermes": "model: hermes\n",
        "gemini": _json_body({"theme": "dark"}),
        "codex": _json_body({"OPENAI_API_KEY": "sk-abcdef1234567890"}),
    }
    old = {
        "openclaw": '{"old": true}',
        "hermes": "old: true\n",
        "gemini": '{"old": true}',
        "codex": '{"old": true}',
    }
    allowed = {"<WORK>/bakmodes.txt"}
    for i, name in enumerate(names):
        pa, pc, po, pe = pl[i]; ba, bc, bo, be = bl[i]
        if pa != ba or pc != 0 or bc != 0 or po != bo or pe != "": return False
        if not po.startswith("  Written live config to: ") or "Switched " not in po: return False
        bak = paths[name] + ".bak"
        if be != "Backed up existing live config to: " + bak + "\n": return False
        if pf.get(paths[name]) != expected_new[name]: return False
        if bf.get(paths[name]) != expected_new[name]: return False
        if bf.get(bak) != old[name]: return False
        if bak in pf: return False
        allowed.add(bak)
    if pl[4] != bl[4] or pl[5] != bl[5]: return False
    if bf.get("<WORK>/bakmodes.txt") != "0o600\n" * 4: return False
    if pf.get("<WORK>/bakmodes.txt") != "missing\n" * 4: return False
    for key in set(pf) | set(bf):
        if key in allowed: continue
        if pf.get(key) != bf.get(key): return False
    return True

def odd_shapes_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 5 or len(bl) != 5: return False
    backups = [
        ("<BOX>/home/.claude/settings.json.bak", "[1, 2]"),
        ("<BOX>/home/.config/opencode/opencode.json.bak", "[1, 2]"),
        ("<BOX>/home/.gemini/settings.json.bak", "[1, 2]"),
        ("<BOX>/home/.claude/settings.json.bak.1", '{"env": ["x"], "model": "keep"}'),
        ("<BOX>/home/.config/opencode/opencode.json.bak.1", '{"provider": "bad", "keep": 1}'),
    ]
    allowed = {"<WORK>/bakmodes.txt"}
    for i, (bak, old) in enumerate(backups):
        pa, pc, po, pe = pl[i]; ba, bc, bo, be = bl[i]
        if pa != ba or pc != 0 or bc != 0 or po != bo or pe != "": return False
        if not po.startswith("  Written live config to: ") or "Switched " not in po: return False
        if be != "Backed up existing live config to: " + bak + "\n": return False
        if bf.get(bak) != old: return False
        if bak in pf: return False
        allowed.add(bak)
    if bf.get("<WORK>/bakmodes.txt") != "0o600\n" * 5: return False
    if pf.get("<WORK>/bakmodes.txt") != "missing\n" * 5: return False
    # The targets themselves are replaced exactly like Python, including non-object JSON and env/provider values.
    if pf.get("<BOX>/home/.claude/settings.json") != _json_body({"env": {"ANTHROPIC_TOKEN": "sk-1234567890abcdef", "MODEL": "claude", "SHORT_TOKEN": "abc"}, "model": "keep"}): return False
    if pf.get("<BOX>/home/.config/opencode/opencode.json") != _json_body({"provider": {"o1": {"type": "openai", "options": {"apiKey": "sk-opencode-1234567890abcdef"}}}, "keep": 1}): return False
    if bf.get("<BOX>/home/.gemini/settings.json") != _json_body({"theme": "dark"}): return False
    for key in set(pf) | set(bf):
        if key in allowed: continue
        if pf.get(key) != bf.get(key): return False
    return True

def readonly_folder_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 1 or len(bl) != 1: return False
    pa, pc, po, pe = pl[0]; ba, bc, bo, be = bl[0]
    if pa != ba: return False
    if pc != 1 or po != "" or not _re.match(r"^CRASH PermissionError: \[Errno 13\] Permission denied: '<BOX>/home/\.claude/\.settings\.json\.[a-z0-9_]+'\n$", pe): return False
    if bc != 0 or be != "" or bo != "  Written live config to: <BOX>/home/.claude/settings.json\nSwitched claude to provider: Claude Official\n": return False
    if pf.get("<BOX>/home/.claude/settings.json") != '{"env": {"KEEP": "1"}}': return False
    if bf.get("<BOX>/home/.claude/settings.json") != MERGED_C1: return False
    return True

def readonly_folder_new_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 1 or len(bl) != 1 or pf != bf: return False
    pa, pc, po, pe = pl[0]; ba, bc, bo, be = bl[0]
    if pa != ba or pc != 1 or bc != 1 or po != "" or bo != "": return False
    if not _re.match(r"^CRASH PermissionError: \[Errno 13\] Permission denied: '<BOX>/home/\.claude/\.settings\.json\.[a-z0-9_]+'\n$", pe): return False
    if be != _crash("PermissionError", "[Errno 13] Permission denied: '<BOX>/home/.claude/settings.json'"): return False
    return True

def empty_home_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 3 or len(bl) != 3 or pf != bf: return False
    if pl[0][1:] != bl[0][1:] or pl[0][1] != 0: return False
    if pl[1][1] != 1 or bl[1][1] != 1 or pl[1][2] != "" or bl[1][2] != "": return False
    if pl[1][3] != _crash("PermissionError", "[Errno 13] Permission denied: '/.claude'"): return False
    if bl[1][3] != _crash("RuntimeError", "HOME is empty; refusing to use the current folder or / for the live config files"): return False
    if pl[2][1] != 1 or bl[2][1] != 1 or pl[2][2] != "" or bl[2][2] != "": return False
    if pl[2][3] != _crash("PermissionError", "[Errno 13] Permission denied: '   '"): return False
    if bl[2][3] != _crash("PermissionError", "[Errno 13] Permission denied: '<WORK>/   '"): return False
    return True

ACCEPTED.update({
    "files: damaged toml": ("Broken TOML keeps the Error: Invalid Codex config.toml: prefix and exit 1; the detail is the shared store's wording", damaged_toml_ok),
    "files: read-only": ("Blood refuses to write a read-only live config, leaves it untouched and rolls the database back", readonly_ok),
    "files: symlink": ("Blood keeps the symbolic link and writes its target", symlink_ok),
    "files: dangling symlink": ("Blood keeps a dangling symbolic link and creates its target", dangling_ok),
    "files: link loop": ("Blood fails with ELOOP before touching a self-referential link", link_loop_ok),
    "files: overwrite existing differs": ("Blood replaces hand-written live configs and keeps a 0600 .bak copy of each, naming it on stderr", overwrite_differs_ok),
    "files: odd existing shapes": ("Blood replaces non-object JSON and env/provider values like Python, keeping 0600 .bak copies of what it dropped", odd_shapes_ok),
    "files: read-only folder": ("Blood writes the existing writable file in place when the folder accepts no new files", readonly_folder_ok),
    "files: read-only folder new file": ("A new file in a read-only folder fails with PermissionError naming the target path", readonly_folder_new_ok),
    "files: empty home": ("Blood refuses an empty HOME and reports the absolute path for a blank one", empty_home_ok),
})

CODEX_PROVIDERS = r'''
import json, sqlite3, sys
db = sqlite3.connect(sys.argv[1])
cfgs = [
 ("xa", "codex", "XA", None, 0, 1, {"config": "model = \"gpt-5\"\nmodel_provider = \"x\"\nbase_url = \"http://base\"\n[model_providers.x]\nbase_url = \"http://x\"\nname = \"X\"\n[model_providers.y]\nbase_url = \"http://y\"\n"}),
 ("xb", "codex", "XB", None, 0, 2, {"config": "model_providers = \"scalar\"\n"}),
 ("xc", "codex", "XC", None, 0, 3, {"config": "model_providers = {a = {base_url = 'http://u'}}\n"}),
 ("xd", "codex", "XD", None, 0, 4, {"config": "[model_providers.q]\nbase_url = 'http://q'\ntags = [\"a\",\"b\"]\nnum = 3\nflag = true\n"}),
 ("xe", "codex", "XE", None, 0, 5, {"config": "model = 'literal'\n"}),
]
for i, app, name, cat, cur, sort, cfg in cfgs:
    db.execute("INSERT OR REPLACE INTO providers VALUES (?,?,?,?,?,?,?)", (i, app, name, cat, cur, sort, json.dumps(cfg)))
db.commit(); db.close()
'''

CODEX_SETUP = 'python3 codex_prov.py "$HOME/.cc-switch/cc-switch.db"'

CODEX_CASES = [
    ("codex merge: adds and replaces providers", [
        ("write", "seed.py", SEED), ("write", "codex_prov.py", CODEX_PROVIDERS), sh_in(SEED_IN + " && " + CODEX_SETUP),
        *put_in("c1.toml", 'approval_policy = "never"\nmodel = "old"\n\n[model_providers.a]\nbase_url = "http://a"\n\n[other]\nk = 1\n', ".codex/config.toml"),
        ["providers", "set-current", "xa", "-a", "codex"],
        sh_in('cp "$HOME/.codex/config.toml" snap1.toml'),
        *put_in("c2.toml", 'model_providers = 5\n', ".codex/config.toml"),
        ["providers", "set-current", "xa", "-a", "codex"],
        sh_in('cp "$HOME/.codex/config.toml" snap2.toml'),
        *put_in("c3.toml", '[other]\nk=1\n', ".codex/config.toml"),
        ["providers", "set-current", "xa", "-a", "codex"],
        sh_in('cp "$HOME/.codex/config.toml" snap3.toml'),
        *put_in("c4.toml", '[model_providers]\n', ".codex/config.toml"),
        ["providers", "set-current", "xa", "-a", "codex"],
        sh_in('cp "$HOME/.codex/config.toml" snap4.toml'),
        *put_in("c5.toml", '# top\nmodel = "old" # c\n\n[model_providers.x]\nname = "old"\nbase_url = "old"\n# inside\n\n[other]\nk = 1\n', ".codex/config.toml"),
        ["providers", "set-current", "xa", "-a", "codex"],
        sh_in('cp "$HOME/.codex/config.toml" snap5.toml'),
    ]),
    ("codex merge: odd provider configs", [
        ("write", "seed.py", SEED), ("write", "codex_prov.py", CODEX_PROVIDERS), sh_in(SEED_IN + " && " + CODEX_SETUP),
        *put_in("c1.toml", 'model = "old"\n', ".codex/config.toml"),
        ["providers", "set-current", "xc", "-a", "codex"],
        sh_in('cp "$HOME/.codex/config.toml" snap1.toml'),
        *put_in("c2.toml", 'model = "old"\n', ".codex/config.toml"),
        ["providers", "set-current", "xd", "-a", "codex"],
        sh_in('cp "$HOME/.codex/config.toml" snap2.toml'),
        *put_in("c3.toml", 'model = "old"\n', ".codex/config.toml"),
        ["providers", "set-current", "xb", "-a", "codex"],
        sh_in('cp "$HOME/.codex/config.toml" snap3.toml'),
        *put_in("c4.toml", 'other = 1\n', ".codex/config.toml"),
        ["providers", "set-current", "xe", "-a", "codex"],
        sh_in('cp "$HOME/.codex/config.toml" snap4.toml'),
        *put_in("c5.toml", 'model = "old"\r\nother = 1\r\n', ".codex/config.toml"),
        ["providers", "set-current", "xe", "-a", "codex"],
        sh_in('cp "$HOME/.codex/config.toml" snap5.toml'),
    ]),
]
CASES += CODEX_CASES

ACCEPTED["describe"] = ("Blood answers its own --describe as JSON with the ccswitch distribution name", answers_describe("ccswitch"))


def merges_existing_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 4 or len(bl) != 4: return False
    backups = [
        ("<BOX>/home/.claude/settings.json.bak", _json_body({"model": "keep", "env": {"KEEP": "1", "ANTHROPIC_TOKEN": "old"}, "other": {"a": 1}}).rstrip("\n")),
        ("<BOX>/home/.codex/config.toml.bak", 'approval_policy = "never"\nmodel = "old"\n\n[model_providers.x]\nbase_url = "http://old"\nname = "old"\n\n[other]\nk = 1\n'),
        ("<BOX>/home/.gemini/.env.bak", "# comment\nGEMINI_API_KEY=old\n\nexport NOT_A_KEY\nKEEP_ME=1\n"),
    ]
    for i, (bak, _old) in enumerate(backups):
        pa, pc, po, pe = pl[i]; ba, bc, bo, be = bl[i]
        if pa != ba or pc != bc or po != bo or pe != "": return False
        if be != "Backed up existing live config to: " + bak + "\n": return False
        if bf.get(bak) != _old or bak in pf: return False
    if pl[3] != bl[3]: return False
    env_key = "<BOX>/home/.gemini/.env"
    if pf.get(env_key) != "GEMINI_API_KEY=sk-gemini-1234567890abcdef\nKEEP_ME=1\n": return False
    if bf.get(env_key) != "# comment\nGEMINI_API_KEY=sk-gemini-1234567890abcdef\n\nexport NOT_A_KEY\nKEEP_ME=1\n": return False
    allowed = {bak for bak, _ in backups}
    for key in set(pf) | set(bf):
        if key in allowed or key == env_key: continue
        if key == "<BOX>/home/.codex/config.toml":
            import tomllib
            try:
                if tomllib.loads(pf.get(key) or "") == tomllib.loads(bf.get(key) or ""): continue
            except Exception:
                pass
        if pf.get(key) != bf.get(key): return False
    return True

ACCEPTED["set-current merges existing"] = ("Blood keeps comments, blank lines and unknown lines of an existing .env, and copies hand-written merged values before replacing them", merges_existing_ok)

def codex_merge_adds_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 5 or len(bl) != 5: return False
    backups = {
        0: ("<BOX>/home/.codex/config.toml.bak", 'approval_policy = "never"\nmodel = "old"\n\n[model_providers.a]\nbase_url = "http://a"\n\n[other]\nk = 1\n'),
        1: ("<BOX>/home/.codex/config.toml.bak.1", "model_providers = 5\n"),
        4: ("<BOX>/home/.codex/config.toml.bak.2", '# top\nmodel = "old" # c\n\n[model_providers.x]\nname = "old"\nbase_url = "old"\n# inside\n\n[other]\nk = 1\n'),
    }
    extra = set()
    for i in range(5):
        pa, pc, po, pe = pl[i]; ba, bc, bo, be = bl[i]
        if pa != ba or pc != bc or po != bo or pe != "": return False
        if i in backups:
            bak, old = backups[i]
            if be != "Backed up existing live config to: " + bak + "\n": return False
            if bf.get(bak) != old or bak in pf: return False
            extra.add(bak)
        elif be != "": return False
    def same_config(key):
        x, y = pf.get(key), bf.get(key)
        if x == y: return True
        if x is None or y is None: return False
        import tomllib
        try:
            return tomllib.loads(x) == tomllib.loads(y)
        except Exception:
            return False
    for key in set(pf) | set(bf):
        if key in extra: continue
        if key.startswith("<WORK>/snap") or key == "<BOX>/home/.codex/config.toml":
            if not same_config(key): return False
        elif pf.get(key) != bf.get(key): return False
    return True

ACCEPTED["codex merge: adds and replaces providers"] = ("Blood copies a hand-written config.toml before replacing or dropping values set-current touches; table layout may differ but tomllib data matches", codex_merge_adds_ok)

def codex_merge_odd_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 5 or len(bl) != 5: return False
    bak = "<BOX>/home/.codex/config.toml.bak"
    for i in range(5):
        pa, pc, po, pe = pl[i]; ba, bc, bo, be = bl[i]
        if pa != ba or pc != bc or po != bo or pe != "": return False
        want = ("Backed up existing live config to: " + bak + "\n") if i == 4 else ""
        if be != want: return False
    if bf.get(bak) != 'model = "old"\r\nother = 1\r\n' or bak in pf: return False
    for key in set(pf) | set(bf):
        if key == bak: continue
        if pf.get(key) != bf.get(key): return False
    return True

ACCEPTED["codex merge: odd provider configs"] = ("Blood copies a hand-written config.toml before replacing a value set-current touches", codex_merge_odd_ok)

# ── set-current: A B A for every app, hand-written backups, atomic two-file writes ─────────────

AB_PY = r'''
import json, sqlite3, sys
db = sqlite3.connect(sys.argv[1])
def prov(i, app, name, cfg):
    db.execute("INSERT OR REPLACE INTO providers VALUES (?,?,?,?,?,?,?)", (i, app, name, None, 0, 9, json.dumps(cfg)))
prov("x2", "codex", "Codex Two", {"config": "model = \"gpt-5-mini\"\nbase_url = \"http://y\"\n[model_providers.y]\nbase_url = \"http://y\"\n", "auth": {"OPENAI_API_KEY": "sk-two-1234567890abcdef"}})
prov("g2", "gemini", "Gemini Two", {"env": {"GEMINI_API_KEY": "sk-gemini-two-1234567890abcdef", "OTHER_KEY": "two"}, "config": {"theme": "light", "x": 1}})
prov("o2", "opencode", "OpenCode Two", {"settingsConfig": {"type": "openai", "options": {"apiKey": "sk-opencode-two-1234567890abcd"}}})
prov("w2", "openclaw", "OpenClaw Two", {"gateway": {"port": 19000}, "api_key": "sk-openclaw-two-1234567890abcd"})
prov("h2", "hermes", "Hermes Two", {"config": "model: hermes-two\n"})
db.commit(); db.close()
'''

AB_SETUP = 'python3 ab.py "$HOME/.cc-switch/cc-switch.db"'
AB_APPS = [
    ("claude", "c1", "c2", [".claude/settings.json"], "claude"),
    ("codex", "x1", "x2", [".codex/config.toml", ".codex/auth.json"], "codex"),
    ("gemini", "g1", "g2", [".gemini/.env", ".gemini/settings.json"], "gemini"),
    ("opencode", "o1", "o2", [".config/opencode/opencode.json"], "opencode"),
    ("openclaw", "w1", "w2", [".openclaw/openclaw.json"], "openclaw"),
    ("hermes", "h1", "h2", [".hermes/config.yaml"], "hermes"),
]
_ab_steps = [("write", "seed.py", SEED), ("write", "ab.py", AB_PY), sh_in(SEED_IN + " && " + AB_SETUP)]
for _app, _a, _b, _rels, _tag in AB_APPS:
    for _step, _pid in (("1", _a), ("2", _b), ("3", _a)):
        _ab_steps.append(["providers", "set-current", _pid, "-a", _app])
        for _rel in _rels:
            _name = f"{_tag}-{_step}-{_rel.replace('/', '_')}"
            _ab_steps.append(sh_in(f'mkdir -p snap && cp "$HOME/{_rel}" "snap/{_name}"'))
CASES.append(("set-current A B A six apps", _ab_steps))

def ab_switch_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl): return False
    for a, b in zip(pl, bl):
        if a != b: return False
    allowed = {
        "<BOX>/home/.claude/settings.json",
        "<BOX>/home/.gemini/.env",
        "<WORK>/snap/claude-2-.claude_settings.json",
        "<WORK>/snap/claude-3-.claude_settings.json",
        "<WORK>/snap/gemini-3-.gemini_.env",
    }
    for k in set(pf) | set(bf):
        if k in allowed: continue
        if pf.get(k) != bf.get(k): return False
    try:
        c2 = json.loads(bf.get("<WORK>/snap/claude-2-.claude_settings.json") or "{}").get("env", {})
        c3 = json.loads(bf.get("<WORK>/snap/claude-3-.claude_settings.json") or "{}").get("env", {})
        cf = json.loads(bf.get("<BOX>/home/.claude/settings.json") or "{}").get("env", {})
    except ValueError:
        return False
    if c2 != {"API_KEY": "short"}: return False
    if set(c3) != {"ANTHROPIC_TOKEN", "MODEL", "SHORT_TOKEN"}: return False
    if cf != c3: return False
    if bf.get("<BOX>/home/.gemini/.env") != "GEMINI_API_KEY=sk-gemini-1234567890abcdef\n": return False
    if bf.get("<WORK>/snap/gemini-3-.gemini_.env") != "GEMINI_API_KEY=sk-gemini-1234567890abcdef\n": return False
    return True

ACCEPTED["set-current A B A six apps"] = ("Blood removes departing Claude env keys and Gemini .env keys that the new provider does not define while switching A -> B -> A", ab_switch_ok)

def backup_naming_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 1 or len(bl) != 1: return False
    pa, pc, po, pe = pl[0]; ba, bc, bo, be = bl[0]
    if pa != ba or pc != 0 or bc != 0 or pe != "" or po != bo: return False
    target = "<BOX>/home/.openclaw/openclaw.json"
    new = _json_body({"gateway": {"port": 18789}, "api_key": "sk-openclaw-1234567890abcd"})
    if pf.get(target) != new or bf.get(target) != new: return False
    bak = target + ".bak.2"
    if be != "Backed up existing live config to: " + bak + "\n": return False
    secret = "sk-handwritten-secret-1234567890"
    if bf.get(bak) != '{"api_key": "' + secret + '"}': return False
    if secret in be or secret in bo: return False
    if bak in pf: return False
    if bf.get("<BOX>/home/.openclaw/openclaw.json.bak") != "-> ../keep.txt": return False
    if bf.get("<BOX>/home/keep.txt") != "KEEP" or bf.get("<BOX>/home/.openclaw/openclaw.json.bak.1") != "OLDBAK": return False
    if pf.get("<BOX>/home/keep.txt") != "KEEP" or pf.get("<BOX>/home/.openclaw/openclaw.json.bak.1") != "OLDBAK": return False
    if bf.get("<WORK>/bakmodes.txt") != "0o600\n" or pf.get("<WORK>/bakmodes.txt") != "missing\n": return False
    allowed = {bak, "<WORK>/bakmodes.txt"}
    for key in set(pf) | set(bf):
        if key in allowed: continue
        if pf.get(key) != bf.get(key): return False
    return True

CASES.append(("files: backup naming and links", [
    ("write", "seed.py", SEED), ("write", "modes.py", MODE_PY),
    *put_in("openclaw.json", '{"api_key": "sk-handwritten-secret-1234567890"}', ".openclaw/openclaw.json"),
    *put_in("keep.txt", "KEEP", "keep.txt"),
    *put_in("oldbak", "OLDBAK", ".openclaw/openclaw.json.bak.1"),
    sh_in(SEED_IN + ' && ln -s ../keep.txt "$HOME/.openclaw/openclaw.json.bak"'),
    ["providers", "set-current", "w1", "-a", "openclaw"],
    sh_in('python3 modes.py .openclaw/openclaw.json.bak.2 > bakmodes.txt'),
]))
ACCEPTED["files: backup naming and links"] = ("Blood skips existing .bak names and links without following or overwriting them, keeping the copy 0600 and naming it on stderr", backup_naming_ok)

def backup_json_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 1 or len(bl) != 1: return False
    pa, pc, po, pe = pl[0]; ba, bc, bo, be = bl[0]
    if pa != ba or pc != 0 or bc != 0 or pe != "" or po != bo: return False
    target = "<BOX>/home/.openclaw/openclaw.json"
    if bf.get(target + ".bak") != '{"mine": 2}': return False
    if be != "Backed up existing live config to: " + target + ".bak\n": return False
    if target + ".bak" in pf: return False
    if bf.get("<WORK>/bakmodes.txt") != "0o600\n" or pf.get("<WORK>/bakmodes.txt") != "missing\n": return False
    allowed = {target + ".bak", "<WORK>/bakmodes.txt"}
    return all(pf.get(k) == bf.get(k) for k in set(pf) | set(bf) if k not in allowed)

CASES.append(("files: backup with --json", [
    ("write", "seed.py", SEED), ("write", "modes.py", MODE_PY),
    *put_in("openclaw.json", '{"mine": 2}', ".openclaw/openclaw.json"),
    sh_in(SEED_IN),
    ["--json", "providers", "set-current", "w1", "-a", "openclaw"],
    sh_in('python3 modes.py .openclaw/openclaw.json.bak > bakmodes.txt'),
]))
ACCEPTED["files: backup with --json"] = ("Blood keeps stdout and --json unchanged, warning on stderr and keeping the 0600 .bak copy", backup_json_ok)

def backup_failure_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 2 or len(bl) != 2: return False
    pa, pc, po, pe = pl[0]; ba, bc, bo, be = bl[0]
    if pa != ba or pc != 1 or bc != 1 or po != bo or po != "": return False
    if not pe.startswith("CRASH PermissionError: "): return False
    if be != _crash("PermissionError", "[Errno 13] Permission denied: '<BOX>/home/.openclaw/openclaw.json.bak'"): return False
    if pl[1] != bl[1]: return False
    if bf.get("<BOX>/home/.openclaw/openclaw.json") != '{"mine": 3}': return False
    if pf.get("<BOX>/home/.openclaw/openclaw.json") != '{"mine": 3}': return False
    if pf != bf: return False
    return True

CASES.append(("files: backup failure leaves all", [
    ("write", "seed.py", SEED), ("write", "ab.py", AB_PY),
    *put_in("openclaw.json", '{"mine": 3}', ".openclaw/openclaw.json"),
    sh_in(SEED_IN + " && " + AB_SETUP + ' && chmod 555 "$HOME/.openclaw"'),
    ["providers", "set-current", "w2", "-a", "openclaw"],
    sh_in('chmod 755 "$HOME/.openclaw"'),
    ["providers", "list", "-a", "openclaw"],
]))
ACCEPTED["files: backup failure leaves all"] = ("A failed backup copy leaves the live file and database untouched and names the .bak path", backup_failure_ok)

def unreadable_live_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 2 or len(bl) != 2: return False
    pa, pc, po, pe = pl[0]; ba, bc, bo, be = bl[0]
    if pa != ba or pc != 0 or bc != 1 or bo != "" or pe != "": return False
    if not po.startswith("  Written live config to: ") or "Switched " not in po: return False
    if be != _crash("PermissionError", "[Errno 13] Permission denied: '<BOX>/home/.openclaw/openclaw.json'"): return False
    target = "<BOX>/home/.openclaw/openclaw.json"
    if bf.get(target) != '{"mine": 4}': return False
    if pf.get(target) == '{"mine": 4}': return False
    if target + ".bak" in bf or target + ".bak" in pf: return False
    pa, pc, po, pe = pl[1]; ba, bc, bo, be = bl[1]
    if pa != ba or pc != 0 or bc != 0 or pe != "" or be != "": return False
    if not any("w2" in line and "*" in line for line in po.splitlines()): return False
    if not any("w1" in line and "*" in line for line in bo.splitlines()): return False
    if any("w2" in line and "*" in line for line in bo.splitlines()): return False
    return True

CASES.append(("files: unreadable live config", [
    ("write", "seed.py", SEED), ("write", "ab.py", AB_PY),
    *put_in("openclaw.json", '{"mine": 4}', ".openclaw/openclaw.json"),
    sh_in(SEED_IN + " && " + AB_SETUP + ' && chmod 000 "$HOME/.openclaw/openclaw.json"'),
    ["providers", "set-current", "w2", "-a", "openclaw"],
    sh_in('chmod 644 "$HOME/.openclaw/openclaw.json"'),
    ["providers", "list", "-a", "openclaw"],
]))
ACCEPTED["files: unreadable live config"] = ("Blood refuses an unreadable live config with PermissionError and rolls the database back", unreadable_live_ok)

def two_file_readonly_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 4 or len(bl) != 4: return False
    # gemini
    pa, pc, po, pe = pl[0]; ba, bc, bo, be = bl[0]
    if pa != ba or pc != 0 or bc != 1 or bo != "" or pe != "": return False
    if not po.startswith("  Written live config to: ") or "Switched " not in po: return False
    if be != _crash("PermissionError", "[Errno 13] Permission denied: '<BOX>/home/.gemini/settings.json'"): return False
    pa, pc, po, pe = pl[1]; ba, bc, bo, be = bl[1]
    if pa != ba or pc != 0 or bc != 0 or pe != "" or be != "": return False
    if not any("g2" in line and "*" in line for line in po.splitlines()): return False
    if not any("g1" in line and "*" in line for line in bo.splitlines()): return False
    if any("g2" in line and "*" in line for line in bo.splitlines()): return False
    # codex
    pa, pc, po, pe = pl[2]; ba, bc, bo, be = bl[2]
    if pa != ba or pc != 0 or bc != 1 or bo != "" or pe != "": return False
    if not po.startswith("  Written live config to: ") or "Switched " not in po: return False
    if be != _crash("PermissionError", "[Errno 13] Permission denied: '<BOX>/home/.codex/auth.json'"): return False
    pa, pc, po, pe = pl[3]; ba, bc, bo, be = bl[3]
    if pa != ba or pc != 0 or bc != 0 or pe != "" or be != "": return False
    if not any("x2" in line and "*" in line for line in po.splitlines()): return False
    if not any("x1" in line and "*" in line for line in bo.splitlines()): return False
    if any("x2" in line and "*" in line for line in bo.splitlines()): return False
    # Blood leaves both files of each app as they were, and no temporary or backup files.
    if bf.get("<BOX>/home/.gemini/.env") != "# mine\nKEEP=1\nGEMINI_API_KEY=old\n": return False
    if bf.get("<BOX>/home/.gemini/settings.json") != '{"mine": true}': return False
    if bf.get("<BOX>/home/.codex/config.toml") != 'model = "old"\nother = 1\n': return False
    if bf.get("<BOX>/home/.codex/auth.json") != '{"mine": true}': return False
    if symlink_extra := [k for k in bf if ".settings.json." in k or ".auth.json." in k or k.endswith(".bak")]: return False
    if not any("g1" in line and "*" in line for line in bl[1][2].splitlines()): return False
    if not any("x1" in line and "*" in line for line in bl[3][2].splitlines()): return False
    # Python did change both files (the second is replaced despite being read-only), which proves staging matters.
    if pf.get("<BOX>/home/.gemini/.env") == "# mine\nKEEP=1\nGEMINI_API_KEY=old\n": return False
    expected_files = {
        "<BOX>/home/.gemini/.env", "<BOX>/home/.gemini/settings.json",
        "<BOX>/home/.codex/config.toml", "<BOX>/home/.codex/auth.json",
    }
    for key in set(pf) | set(bf):
        if key not in expected_files and pf.get(key) != bf.get(key): return False
    return True

CASES.append(("files: two-file read-only keeps both", [
    ("write", "seed.py", SEED), ("write", "ab.py", AB_PY),
    *put_in("gem_env", "# mine\nKEEP=1\nGEMINI_API_KEY=old\n", ".gemini/.env"),
    *put_in("gem_settings.json", '{"mine": true}', ".gemini/settings.json"),
    *put_in("codex.toml", 'model = "old"\nother = 1\n', ".codex/config.toml"),
    *put_in("codex_auth.json", '{"mine": true}', ".codex/auth.json"),
    sh_in(SEED_IN + " && " + AB_SETUP + ' && chmod 444 "$HOME/.gemini/settings.json" "$HOME/.codex/auth.json"'),
    ["providers", "set-current", "g2", "-a", "gemini"],
    ["providers", "list", "-a", "gemini"],
    ["providers", "set-current", "x2", "-a", "codex"],
    ["providers", "list", "-a", "codex"],
]))
ACCEPTED["files: two-file read-only keeps both"] = ("When the second file of gemini or codex is read-only, Blood leaves both files and the database as they were", two_file_readonly_ok)


# ── backup rule: one case per app, without and with hand edits ─────────────────────────────────

BK_PROVIDERS = {
    "claude": [
        {"env": {"ANTHROPIC_TOKEN": "sk-alpha-1234567890", "MODEL": "alpha"}},
        {"env": {"ANTHROPIC_TOKEN": "sk-beta-1234567890", "MODEL": "beta"}},
    ],
    "codex": [
        {"config": 'model = "alpha"\nbase_url = "http://alpha"\n[model_providers.a]\nbase_url = "http://alpha"\nwire_api = "alpha"\n', "auth": {"OPENAI_API_KEY": "sk-alpha-1234567890"}},
        {"config": 'model = "beta"\nbase_url = "http://beta"\n[model_providers.a]\nbase_url = "http://beta"\nwire_api = "beta"\n', "auth": {"OPENAI_API_KEY": "sk-beta-1234567890"}},
    ],
    "gemini": [
        {"env": {"GEMINI_API_KEY": "sk-alpha-1234567890"}, "config": {"theme": "dark", "n": 1}},
        {"env": {"GEMINI_API_KEY": "sk-beta-1234567890"}, "config": {"theme": "light", "n": 2}},
    ],
    "opencode": [
        {"settingsConfig": {"type": "openai", "options": {"apiKey": "sk-alpha-1234567890"}}},
        {"settingsConfig": {"type": "openai", "options": {"apiKey": "sk-beta-1234567890"}}},
    ],
    "openclaw": [
        {"gateway": {"port": 1}, "api_key": "sk-alpha-1234567890"},
        {"gateway": {"port": 2}, "api_key": "sk-beta-1234567890"},
    ],
    "hermes": [
        {"config": "model: alpha\n"},
        {"config": "model: beta\n"},
    ],
}

def bk_seed(app):
    cfgs = BK_PROVIDERS[app]
    ids = [app + "-a", app + "-b"]
    return ("import json, sqlite3, sys\n"
            "db = sqlite3.connect(sys.argv[1]); app = sys.argv[2]\n"
            "db.execute('DELETE FROM providers WHERE app_type=?', (app,))\n"
            f"cfgs = {cfgs!r}\nids = {ids!r}\n"
            "for i, (pid, cfg) in enumerate(zip(ids, cfgs)):\n"
            "    db.execute('INSERT INTO providers VALUES (?,?,?,?,?,?,?)', (pid, app, pid, None, 1 if i == 0 else 0, i + 1, json.dumps(cfg)))\n"
            "db.commit(); db.close()\n")

def bk_base(app):
    return [
        ("write", "seed.py", SEED),
        ("write", "bk.py", bk_seed(app)),
        sh_in(SEED_IN + f' && python3 bk.py "$HOME/.cc-switch/cc-switch.db" {app}'),
    ]

BK_EDIT_PY = r'''import json, sys
op, path = sys.argv[1], sys.argv[2]
with open(path, encoding="utf-8") as f:
    doc = json.load(f)
if op == "keep":
    doc["keep"] = json.loads(sys.argv[3])
elif op == "token":
    doc["env"]["ANTHROPIC_TOKEN"] = "hand-token-1234567890"
with open(path, "w", encoding="utf-8") as f:
    f.write(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")
'''

def backup_rule_ok(n_equal, backups):
    def check(python, blood):
        (pl, pf), (bl, bf) = python, blood
        if len(pl) != n_equal + 1 or len(bl) != n_equal + 1: return False
        for i in range(n_equal):
            if pl[i] != bl[i]: return False
        pa, pc, po, pe = pl[n_equal]; ba, bc, bo, be = bl[n_equal]
        if pa != ba or pc != bc or po != bo or pe != "": return False
        warn = "".join("Backed up existing live config to: " + bak + "\n" for bak, _ in backups)
        if be != warn: return False
        extra = set()
        for bak, old_key in backups:
            extra.add(bak)
            if bak in pf: return False
            if old_key not in bf or bf.get(bak) != bf.get(old_key): return False
        for key in set(pf) | set(bf):
            if key in extra: continue
            if pf.get(key) != bf.get(key): return False
        return True
    return check

CASES.append(("set-current backup rule claude", bk_base("claude") + [
    ("write", "bk_edit.py", BK_EDIT_PY),
    ["providers", "set-current", "claude-a", "-a", "claude"],
    ["providers", "set-current", "claude-b", "-a", "claude"],
    sh_in('python3 bk_edit.py keep "$HOME/.claude/settings.json" \'{"note": "mine"}\''),
    ["providers", "set-current", "claude-a", "-a", "claude"],
    sh_in('python3 bk_edit.py token "$HOME/.claude/settings.json"'),
    sh_in('cp "$HOME/.claude/settings.json" old_claude.json'),
    ["providers", "set-current", "claude-b", "-a", "claude"],
]))
ACCEPTED["set-current backup rule claude"] = ("claude: untouched root keys do not cause a backup; a hand-edited env value does, before it is replaced", backup_rule_ok(3, [("<BOX>/home/.claude/settings.json.bak", "<WORK>/old_claude.json")]))

CASES.append(("set-current backup rule codex", bk_base("codex") + [
    ["providers", "set-current", "codex-a", "-a", "codex"],
    ["providers", "set-current", "codex-b", "-a", "codex"],
    sh_in('printf \'\\n[other]\\nkeep = "mine"\\n\' >> "$HOME/.codex/config.toml"'),
    ["providers", "set-current", "codex-a", "-a", "codex"],
    *put_in("hand_codex.toml", '# hand\nmodel = "hand"\nbase_url = "http://hand"\n\n[model_providers.a]\nbase_url = "http://hand"\nwire_api = "hand"\n', ".codex/config.toml"),
    *put_in("hand_codex_auth.json", '{"OPENAI_API_KEY": "sk-hand-auth-1234567890"}\n', ".codex/auth.json"),
    sh_in('cp "$HOME/.codex/config.toml" old_codex.toml && cp "$HOME/.codex/auth.json" old_codex_auth.json'),
    ["providers", "set-current", "codex-b", "-a", "codex"],
]))
ACCEPTED["set-current backup rule codex"] = ("codex: an untouched [other] table does not cause a backup; hand-edited config.toml values and auth.json do", backup_rule_ok(3, [("<BOX>/home/.codex/config.toml.bak", "<WORK>/old_codex.toml"), ("<BOX>/home/.codex/auth.json.bak", "<WORK>/old_codex_auth.json")]))

CASES.append(("set-current backup rule gemini", bk_base("gemini") + [
    ["providers", "set-current", "gemini-a", "-a", "gemini"],
    ["providers", "set-current", "gemini-b", "-a", "gemini"],
    sh_in('printf \'KEEP_ME=1\\n\' >> "$HOME/.gemini/.env"'),
    ["providers", "set-current", "gemini-a", "-a", "gemini"],
    *put_in("hand_gemini.env", 'GEMINI_API_KEY=hand-value\nKEEP=1\n', ".gemini/.env"),
    *put_in("hand_gemini_settings.json", '{"theme": "hand", "extra": 1}\n', ".gemini/settings.json"),
    sh_in('cp "$HOME/.gemini/.env" old_gemini.env && cp "$HOME/.gemini/settings.json" old_gemini_settings.json'),
    ["providers", "set-current", "gemini-b", "-a", "gemini"],
]))
ACCEPTED["set-current backup rule gemini"] = ("gemini: an untouched .env key does not cause a backup; a hand-edited key and settings.json do", backup_rule_ok(3, [("<BOX>/home/.gemini/.env.bak", "<WORK>/old_gemini.env"), ("<BOX>/home/.gemini/settings.json.bak", "<WORK>/old_gemini_settings.json")]))

CASES.append(("set-current backup rule opencode", bk_base("opencode") + [
    ("write", "bk_edit.py", BK_EDIT_PY),
    ["providers", "set-current", "opencode-a", "-a", "opencode"],
    sh_in('python3 bk_edit.py keep "$HOME/.config/opencode/opencode.json" \'{"mine": 1}\''),
    ["providers", "set-current", "opencode-b", "-a", "opencode"],
    *put_in("hand_opencode.json", json.dumps({"$schema": "https://opencode.ai/config.json", "keep": {"mine": 1}, "provider": {"opencode-b": {"type": "openai", "options": {"apiKey": "sk-hand-opencode-123456"}}}}, indent=2, ensure_ascii=False) + "\n", ".config/opencode/opencode.json"),
    sh_in('cp "$HOME/.config/opencode/opencode.json" old_opencode.json'),
    ["providers", "set-current", "opencode-b", "-a", "opencode"],
]))
ACCEPTED["set-current backup rule opencode"] = ("opencode: an untouched root key does not cause a backup; a hand-edited provider entry does before it is replaced", backup_rule_ok(2, [("<BOX>/home/.config/opencode/opencode.json.bak", "<WORK>/old_opencode.json")]))


OPENCODE_MIX_PY = r'''import json, sqlite3, sys
db = sqlite3.connect(sys.argv[1])
db.execute("DELETE FROM providers WHERE app_type='opencode'")
rows = [
 ("oc_list", "opencode", "OC List", None, 0, 1, {"config": "[1, 2]\n"}),
 ("oc_obj", "opencode", "OC Obj", None, 0, 2, {"config": "{\"model\": \"a\"}\n"}),
 ("oc_set", "opencode", "OC Set", None, 1, 3, {"settingsConfig": {"type": "openai", "options": {"apiKey": "sk-opencode-set-1234567890"}}}),
]
for i, app, name, cat, cur, sort, cfg in rows:
    db.execute("INSERT INTO providers VALUES (?,?,?,?,?,?,?)", (i, app, name, cat, cur, sort, json.dumps(cfg)))
db.commit(); db.close()
'''
CASES.append(("set-current opencode saved config and settings alternate without copies", [
    ("write", "seed.py", SEED), ("write", "ocmix.py", OPENCODE_MIX_PY),
    sh_in(SEED_IN + ' && python3 ocmix.py "$HOME/.cc-switch/cc-switch.db"'),
    ["providers", "set-current", "oc_set", "-a", "opencode"],
    ["providers", "set-current", "oc_list", "-a", "opencode"],
    ["providers", "set-current", "oc_set", "-a", "opencode"],
    ["providers", "set-current", "oc_list", "-a", "opencode"],
    ["providers", "set-current", "oc_obj", "-a", "opencode"],
    ["providers", "set-current", "oc_set", "-a", "opencode"],
    ["providers", "set-current", "oc_obj", "-a", "opencode"],
    sh_in('ls -1 "$HOME/.config/opencode" | sort'),
]))

CASES.append(("set-current backup rule openclaw", bk_base("openclaw") + [
    ["providers", "set-current", "openclaw-a", "-a", "openclaw"],
    ["providers", "set-current", "openclaw-b", "-a", "openclaw"],
    *put_in("hand_openclaw.json", _json_body({"hand": True}), ".openclaw/openclaw.json"),
    sh_in('cp "$HOME/.openclaw/openclaw.json" old_openclaw.json'),
    ["providers", "set-current", "openclaw-a", "-a", "openclaw"],
]))
ACCEPTED["set-current backup rule openclaw"] = ("openclaw: replacing a saved provider's output needs no backup; a hand-edited file is copied first", backup_rule_ok(2, [("<BOX>/home/.openclaw/openclaw.json.bak", "<WORK>/old_openclaw.json")]))

CASES.append(("set-current backup rule hermes", bk_base("hermes") + [
    ["providers", "set-current", "hermes-a", "-a", "hermes"],
    ["providers", "set-current", "hermes-b", "-a", "hermes"],
    *put_in("hand_hermes.yaml", 'model: hand\nmine: true\n', ".hermes/config.yaml"),
    sh_in('cp "$HOME/.hermes/config.yaml" old_hermes.yaml'),
    ["providers", "set-current", "hermes-a", "-a", "hermes"],
]))
ACCEPTED["set-current backup rule hermes"] = ("hermes: replacing a saved provider's output needs no backup; a hand-edited file is copied first", backup_rule_ok(2, [("<BOX>/home/.hermes/config.yaml.bak", "<WORK>/old_hermes.yaml")]))

# ── .env: every line of an overridden key is replaced; all old values decide the copy ───────────

ENV1 = '# keep this comment\nexport GEMINI_API_KEY = "sk-alpha-1234567890"  # alpha one\nOTHER = "yes"\n  GEMINI_API_KEY = \'sk-alpha-1234567890\' # alpha two\n'
ENV2 = '# keep this comment\nexport GEMINI_API_KEY = "sk-personal-1234567890"  # added by hand\nOTHER=1\n  GEMINI_API_KEY = sk-beta-1234567890 # old provider\n'

CASES.append(("env replaces every line of a key", bk_base("gemini") + [
    *put_in("env1.env", ENV1, ".gemini/.env"),
    ["providers", "set-current", "gemini-b", "-a", "gemini"],
    sh_in('cp "$HOME/.gemini/.env" env1.out && if [ -e "$HOME/.gemini/.env.bak" ]; then echo bak > step0.bak; else echo none > step0.bak; fi'),
    *put_in("env2.env", ENV2, ".gemini/.env"),
    ["providers", "set-current", "gemini-a", "-a", "gemini"],
    sh_in('cp "$HOME/.gemini/.env" env2.out'),
]))

def env_dotenv(text):
    out = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line: continue
        if line.startswith("export") and len(line) > 6 and line[6] in " \t":
            line = line[6:].strip()
        k, v = line.split("=", 1)
        k = k.strip()
        if not k or not all(c == "_" or c.isascii() and c.isalnum() for c in k): continue
        v = v.strip()
        if v[:1] in ("\"", "'"):
            q = v[0]; j = 1; val = []
            while j < len(v) and v[j] != q:
                if q == '"' and v[j] == "\\" and j + 1 < len(v):
                    j += 1; c = v[j]
                    val.append({"n": "\n", "r": "\r", "t": "\t"}.get(c, c))
                else:
                    val.append(v[j])
                j += 1
            v = "".join(val)
        else:
            m = _re.search(r"\s+#", v)
            if m: v = v[:m.start()].rstrip()
        out[k] = v
    return out

def env_reader_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 2 or len(bl) != 2: return False
    for i in range(2):
        pa, pc, po, pe = pl[i]; ba, bc, bo, be = bl[i]
        if pa != ba or pc != bc or po != bo: return False
    bak1 = "<BOX>/home/.gemini/.env.bak"
    bak2 = "<BOX>/home/.gemini/.env.bak.1"
    if bl[0][3] != "Backed up existing live config to: " + bak1 + "\n": return False
    if bl[1][3] != "Backed up existing live config to: " + bak2 + "\n": return False
    if pf.get("<WORK>/step0.bak") != "none\n" or bf.get("<WORK>/step0.bak") != "bak\n": return False
    if bf.get(bak1) != ENV1 or bak1 in pf: return False
    if bf.get(bak2) != ENV2 or bak2 in pf: return False
    if pf.get("<WORK>/env1.out") != "GEMINI_API_KEY=sk-beta-1234567890\nOTHER= \"yes\"\n": return False
    import sys as _sys, pathlib as _pathlib
    hp = str(_pathlib.Path(__file__).resolve().parents[3] / "cc-switch" / "agent-harness")
    if hp not in _sys.path: _sys.path.insert(0, hp)
    from cli_anything.ccswitch.ccswitch_cli import _parse_env_file
    for text, want in ((pf.get("<WORK>/env1.out"), "sk-beta-1234567890"), (bf.get("<WORK>/env1.out"), "sk-beta-1234567890"),
                       (pf.get("<WORK>/env2.out"), "sk-alpha-1234567890"), (bf.get("<WORK>/env2.out"), "sk-alpha-1234567890")):
        if text is None: return False
        if _parse_env_file(text).get("GEMINI_API_KEY") != want: return False
        if env_dotenv(text).get("GEMINI_API_KEY") != want: return False
    b1 = bf.get("<WORK>/env1.out")
    if b1 != '# keep this comment\nGEMINI_API_KEY=sk-beta-1234567890\nOTHER = "yes"\n': return False
    b2 = bf.get("<WORK>/env2.out")
    if b2 != '# keep this comment\nGEMINI_API_KEY=sk-alpha-1234567890\nOTHER=1\n': return False
    for side, text, old in (("py1", pf.get("<WORK>/env1.out"), "sk-alpha"), ("py2", pf.get("<WORK>/env2.out"), "sk-personal"),
                             ("b1", b1, "sk-alpha"), ("b2", b2, "sk-personal")):
        if text is None or old in text: return False
    if b1.count("GEMINI_API_KEY") != 1 or b2.count("GEMINI_API_KEY") != 1: return False
    return True

ACCEPTED["env replaces every line of a key"] = ("heterogeneous .env lines are parsed by dotenv rules, every line of an overridden key is replaced, the copy is decided from all old values while comments and other lines stay", env_reader_ok)



ENV_REMOVE_SEED = r'''import json, sqlite3, sys
db = sqlite3.connect(sys.argv[1])
db.execute("DELETE FROM providers WHERE app_type='gemini'")
for i, (pid, name, cur, env) in enumerate([
    ("tr_a", "Env Comment A", 1, {"OLD_KEY": "old-value", "KEEP": "same"}),
    ("tr_b", "Env Comment B", 0, {"KEEP": "same"}),
]):
    db.execute("INSERT INTO providers VALUES (?,?,?,?,?,?,?)", (pid, "gemini", name, None, cur, 20 + i, json.dumps({"env": env})))
db.commit(); db.close()
'''
ENV_REMOVE_ORIG = '# keep\nexport OLD_KEY="old-value"  # old comment\nKEEP=same\n'

CASES.append(("env removed line with comment needs backup", [
    ("write", "seed.py", SEED), ("write", "env_remove_seed.py", ENV_REMOVE_SEED),
    sh_in(SEED_IN + ' && python3 env_remove_seed.py "$HOME/.cc-switch/cc-switch.db"'),
    *put_in("remove.env", ENV_REMOVE_ORIG, ".gemini/.env"),
    ["providers", "set-current", "tr_b", "-a", "gemini"],
    sh_in('cp "$HOME/.gemini/.env" env_removed.out'),
]))

def env_removed_comment_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 1 or len(bl) != 1: return False
    pa, pc, po, pe = pl[0]; ba, bc, bo, be = bl[0]
    if pa != ba or pc != 0 or bc != 0 or po != bo or pe != "": return False
    bak = "<BOX>/home/.gemini/.env.bak"
    if be != "Backed up existing live config to: " + bak + "\n": return False
    if bak in pf or bf.get(bak) != ENV_REMOVE_ORIG: return False
    if bf.get("<BOX>/home/.gemini/.env") != "# keep\nKEEP=same\n": return False
    if pf.get("<BOX>/home/.gemini/.env") != "KEEP=same\n": return False
    return True

ACCEPTED["env removed line with comment needs backup"] = (
    "A removed .env line with a trailing comment makes Blood copy the old file to .bak first",
    env_removed_comment_ok)


# ── masking keys inside TOML, YAML, JSON and .env text stored in a string value ────────────────
MASK_PAD_EQ = "".join(f"pad{i} = \"p\"\n" for i in range(300))
MASK_PAD_COLON = "".join(f"pad{i}: p\n" for i in range(300))
MASK_PAD_ENV = "".join(f"PAD{i}=p\n" for i in range(300))
MASK_PAD_JSON = "p" * 4200

MASK_TEXT_VALUES = {
    "env_key_small": ("MODEL=x\nAPI_KEY=sk-mask-env-1234567890\n", "***"),
    "env_key_large": ("MODEL=x\n" + MASK_PAD_ENV + "API_KEY=sk-mask-envlarge-1234567890\n", "***"),
    "toml_key_small": ('model = "gpt"\napi_key = "sk-mask-toml-1234567890"\n', "***"),
    "toml_key_large": ('model = "gpt"\n' + MASK_PAD_EQ + 'api_key = "sk-mask-tomllarge-1234567890"\n', "***"),
    "yaml_key_small": ("model: hermes\napi_key: sk-mask-yaml-1234567890\n", "***"),
    "yaml_key_large": ("model: hermes\n" + MASK_PAD_COLON + "api_key: sk-mask-yamllarge-1234567890\n", "***"),
    "json_key_small": ('{"model": "gpt", "apiKey": "sk-mask-json-1234567890"}\n', "***"),
    "json_key_large": ('{"model": "gpt", "pad": "' + MASK_PAD_JSON + '", "apiKey": "sk-mask-jsonlarge-1234567890"}\n', "***"),
    "json_escape": ('{"model": "gpt", "api\\u005fkey": "sk-mask-esc-1234567890"}\n', "***"),
    "plain_toml": ('model = "gpt"\nbase_url = "http://example.test"\n', None),
    "plain_yaml": ("model: hermes\ncount: 3\n", None),
    "plain_env": ("MODEL=x\nCOUNT=2\n", None),
    "plain_large": (MASK_PAD_COLON + "model: hermes\n", None),
    "plain_url": ("https://example.test/api?api_key=sk-mask-url-1234567890\n", None),
    "plain_none": ("hello world\n", None),
}
for _k, (_v, _e) in list(MASK_TEXT_VALUES.items()):
    if _e is None: MASK_TEXT_VALUES[_k] = (_v, _v)

MASK_REVIEW_VALUES = {
    "env_comment_small": ("MODEL=x\n#OPENAI_API_KEY=sk-rev-envcomment-1234567890\n", "***"),
    "env_comment_large": ("MODEL=x\n" + MASK_PAD_ENV + "#OPENAI_API_KEY=sk-rev-envcommentlarge-1234567890\n", "***"),
    "toml_comment_small": ('model = "gpt"\n# api_key = "sk-rev-tomlcomment-1234567890"\n', "***"),
    "toml_comment_large": ('model = "gpt"\n' + MASK_PAD_EQ + '# api_key = "sk-rev-tomlcommentlarge-1234567890"\n', "***"),
    "yaml_comment_small": ("model: hermes\n# api_key: sk-rev-yamlcomment-1234567890\n", "***"),
    "yaml_comment_large": ("model: hermes\n" + MASK_PAD_COLON + "# api_key: sk-rev-yamlcommentlarge-1234567890\n", "***"),
    "toml_quote_small": ('name = \'unterminated\nOPENAI_KEY = "sk-rev-tomlquote-1234567890"\n', "***"),
    "toml_quote_large": ('name = \'unterminated\n' + MASK_PAD_EQ + 'OPENAI_KEY = "sk-rev-tomlquotelarge-1234567890"\n', "***"),
    "yaml_quote_small": ("note: it's here\nOPENAI_KEY: sk-rev-yamlquote-1234567890\nother: don't\nbroken: [\n", "***"),
    "yaml_quote_large": ("note: it's here\n" + MASK_PAD_COLON + "OPENAI_KEY: sk-rev-yamlquotelarge-1234567890\nother: don't\nbroken: [\n", "***"),
    "json_backtick_small": ('{\n  "note": `,\n  "OPENAI_KEY": "sk-rev-jsonquote-1234567890"\n}\n', "***"),
    "json_backtick_large": ('{"pad": "' + MASK_PAD_JSON + '", "note": `, "OPENAI_KEY": "sk-rev-jsonquotelarge-1234567890"}\n', "***"),
    "env_quote_small": ("# don't commit\nOPENAI_KEY=sk-rev-envquote-1234567890\nbasura\n", "***"),
    "env_quote_large": ("# don't commit\n" + MASK_PAD_ENV + "OPENAI_KEY=sk-rev-envquotelarge-1234567890\nbasura\n", "***"),
    "env_cr_small": ("A=1\rOPENAI_API_KEY=sk-rev-envcr-1234567890\r", "***"),
    "env_cr_large": ("PAD=abc\r" * 700 + "A=1\rOPENAI_API_KEY=sk-rev-envcrlarge-1234567890\r", "***"),
    "yaml_cr_large": ("a: 1" + "\r" + "api_key: sk-rev-yamlcr-1234567890\n" + MASK_PAD_COLON, "***"),
    "yaml_nel_large": ("a: 1" + "\u0085" + "api_key: sk-rev-yamlnel-1234567890\n" + MASK_PAD_COLON, "***"),
    "yaml_ls_large": ("a: 1" + "\u2028" + "api_key: sk-rev-yamlls-1234567890\n" + MASK_PAD_COLON, "***"),
}

def _mask_value_dict(base):
    vals = {}
    for k, v in base.items(): vals[k] = v[0]
    return vals

MASK_TEXT_SENSITIVE = {k for k, (_, e) in MASK_TEXT_VALUES.items() if e == "***"}
MASK_REVIEW_SENSITIVE = {k for k, (_, e) in MASK_REVIEW_VALUES.items() if e == "***"}
MASK_TEXT_EXPECT = {k: v for k, (v, e) in MASK_TEXT_VALUES.items()}
MASK_REVIEW_EXPECT = {k: v for k, (v, e) in MASK_REVIEW_VALUES.items()}
MASK_TEXT_SECRETS = [
    "sk-mask-env-1234567890", "sk-mask-envlarge-1234567890", "sk-mask-toml-1234567890",
    "sk-mask-tomllarge-1234567890", "sk-mask-yaml-1234567890", "sk-mask-yamllarge-1234567890",
    "sk-mask-json-1234567890", "sk-mask-jsonlarge-1234567890", "sk-mask-esc-1234567890",
]
MASK_REVIEW_SECRETS = [
    "sk-rev-envcomment-1234567890", "sk-rev-envcommentlarge-1234567890",
    "sk-rev-tomlcomment-1234567890", "sk-rev-tomlcommentlarge-1234567890",
    "sk-rev-yamlcomment-1234567890", "sk-rev-yamlcommentlarge-1234567890",
    "sk-rev-tomlquote-1234567890", "sk-rev-tomlquotelarge-1234567890",
    "sk-rev-yamlquote-1234567890", "sk-rev-yamlquotelarge-1234567890",
    "sk-rev-jsonquote-1234567890", "sk-rev-jsonquotelarge-1234567890",
    "sk-rev-envquote-1234567890", "sk-rev-envquotelarge-1234567890",
    "sk-rev-envcr-1234567890", "sk-rev-envcrlarge-1234567890",
    "sk-rev-yamlcr-1234567890", "sk-rev-yamlnel-1234567890", "sk-rev-yamlls-1234567890",
]

MASK_SEED_PY = r'''import json, sqlite3, sys
db = sqlite3.connect(sys.argv[1])
vals = __VALS__
for k, v in vals.items():
    db.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (k, v))
provs = __PROVS__
for pid, app, text in provs:
    db.execute("DELETE FROM providers WHERE id=?", (pid,))
    db.execute("INSERT INTO providers VALUES (?,?,?,?,?,?,?)", (pid, app, "Mask " + pid, None, 0, 90 + len(pid), json.dumps({"config": text})))
db.commit(); db.close()
'''

def _mask_seed(vals, provs):
    return MASK_SEED_PY.replace("__VALS__", repr(_mask_value_dict(vals))).replace("__PROVS__", repr(provs))

def _mask_steps(seed_text, vals, provs):
    steps = [("write", "seed.py", SEED), ("write", "mask_seed.py", seed_text),
             sh_in(SEED_IN + ' && python3 mask_seed.py "$HOME/.cc-switch/cc-switch.db"')]
    for pid, app, _text in provs:
        steps += both("providers", "get", pid, "-a", app)
    steps += both("settings", "list")
    for k in vals:
        steps += both("settings", "get", k)
    steps += [["settings", "set", "note_toml", 'api_key = "sk-set-1234567890"'],
              *both("settings", "get", "note_toml"),
              ["settings", "set", "note_plain", 'model = "gpt"\n'],
              *both("settings", "get", "note_plain")]
    return steps

MASK_TEXT_PROVS = [("mp1", "codex", MASK_TEXT_VALUES["toml_key_large"][0]),
                   ("mp2", "hermes", MASK_TEXT_VALUES["yaml_key_large"][0])]
MASK_REVIEW_PROVS = [("mrp1", "codex", MASK_REVIEW_VALUES["toml_comment_large"][0]),
                     ("mrp2", "hermes", MASK_REVIEW_VALUES["yaml_ls_large"][0])]

MASK_TEXT_STEPS = _mask_steps(_mask_seed(MASK_TEXT_VALUES, MASK_TEXT_PROVS), MASK_TEXT_VALUES, MASK_TEXT_PROVS)
CASES.append(("masking keys inside text values", MASK_TEXT_STEPS))

MASK_REVIEW_STEPS = _mask_steps(_mask_seed(MASK_REVIEW_VALUES, MASK_REVIEW_PROVS), MASK_REVIEW_VALUES, MASK_REVIEW_PROVS)
CASES.append(("masking review examples", MASK_REVIEW_STEPS))

def _make_mask_check(base, sensitive, secrets):
    listed = {k: (v if e is None else e) for k, (v, e) in base.items()}
    expected = dict(listed)
    expected.update({"note_toml": "***", "note_plain": 'model = "gpt"\n'})
    def check(python, blood):
        (pl, pf), (bl, bf) = python, blood
        if len(pl) != len(bl) or pf != bf: return False
        large = [v for k, (v, _e) in base.items() if len(v.encode("utf-8")) > 4096]
        if not large: return False
        for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
            if pa != ba or pc != bc or pe != "" or be != "": return False
            if pa[:2] == ["settings", "get"]:
                k = pa[2]
                if bo != expected[k] + "\n": return False
                sens = k in sensitive or k == "note_toml"
                if sens and po == bo: return False
                if not sens and bo != po: return False
            elif pa[:3] == ["--json", "settings", "get"]:
                k = pa[3]
                try: obj = json.loads(bo)
                except Exception: return False
                if obj != {k: expected[k]}: return False
            elif pa[:2] == ["settings", "set"]:
                k = pa[2]
                nod = "***" if k == "note_toml" else pa[3]
                if bo != f"Set '{k}' = '{nod}'\n": return False
            elif pa[:2] == ["providers", "get"]:
                if "config: ***" not in bo: return False
                if any(s in bo for s in secrets): return False
            elif pa[:3] == ["--json", "providers", "get"]:
                try: obj = json.loads(bo)
                except Exception: return False
                if obj.get("settings_config", {}).get("config") != "***": return False
            elif pa[:3] == ["--json", "settings", "list"]:
                try: obj = json.loads(bo)
                except Exception: return False
                for k, v in listed.items():
                    if obj.get(k) != v: return False
                if any(s in bo for s in secrets): return False
            elif pa[:2] == ["settings", "list"]:
                if "Key" not in bo or "Value" not in bo: return False
                for k in listed:
                    if k not in bo: return False
                if any(s in bo for s in secrets): return False
                if "***" not in bo: return False
            else:
                if bo != po: return False
        return True
    return check

ACCEPTED["masking keys inside text values"] = ("Blood replaces a stored text whole with *** when any key-like word appears in it, at any size, without interpreting quotes or line breaks; text without one and one-line http(s) URLs are left as is", _make_mask_check(MASK_TEXT_VALUES, MASK_TEXT_SENSITIVE, MASK_TEXT_SECRETS))
ACCEPTED["masking review examples"] = ("Blood replaces commented keys, damaged quotes (single, double, backtick), backslash escapes and non-LF line separators whole with *** at any size, small and over 4096 bytes", _make_mask_check(MASK_REVIEW_VALUES, MASK_REVIEW_SENSITIVE, MASK_REVIEW_SECRETS))

# ── Codex config.toml merge matrix: 12 existing shapes x 7 providers, compared through tomllib ────

CODEX_MATRIX_FILES = {
    "empty": "",
    "keys_comments": '# top\nmodel = "old" # c\nother = 1\n',
    "common": 'approval_policy = "never"\nmodel = "old"\n\n[model_providers.a]\nbase_url = "http://a"\n\n[other]\nk = 1\n',
    "nested_old": '[model_providers.a]\nbase_url = "http://old"\n[model_providers.a.http_headers]\nAuthorization = "Bearer old"\nX = "1"\n[model_providers.a.query_params]\nq = "old"\n',
    "inline": 'model_providers = {a = {base_url = "http://old"}}\nmodel = "old"\n',
    "inline_multi": 'model_providers = {a = {base_url = "http://old", http_headers = {Authorization = "old"}}, b = {base_url = "http://b"}}\n',
    "parent": '[model_providers]\n',
    "scalar": 'model_providers = 5\nmodel = "old"\n',
    "crlf": 'model = "old"\r\nother = 1\r\n',
    "model_table": 'model.name = "x"\nother = 1\n',
    "x_nested_old": '[model_providers.x]\nbase_url = "http://xold"\n[model_providers.x.http_headers]\nAuthorization = "old"\n[other]\nk = 1\n',
    "comments_multi": '# top\nmodel = "old" # c\n\n[model_providers.a]\nbase_url = "http://a"\n# inside\n\n[model_providers.b]\nbase_url="http://b"\n[other]\nk=1\n',
}
CODEX_MATRIX_PROVS = {
    "full": 'model = "gpt-5"\nmodel_provider = "x"\nbase_url = "http://base"\n[model_providers.x]\nbase_url = "http://x"\nname = "X"\n[model_providers.y]\nbase_url = "http://y"\n',
    "nested": 'model = "gpt-5"\n[model_providers.x]\nbase_url = "http://x"\n[model_providers.x.http_headers]\nAuthorization = "Bearer new"\n[model_providers.x.query_params]\nq = "1"\n',
    "inline_a": "model_providers = {a = {base_url = 'http://u'}}\n",
    "inline_nested": "model_providers = {a = {base_url = 'http://u', http_headers = {X = '1'}}}\n",
    "scalar": 'model_providers = "scalar"\n',
    "q_table": "model = 'literal'\n[model_providers.q]\nbase_url = 'http://q'\ntags = [\"a\",\"b\"]\nnum = 3\nflag = true\n",
    "dotted_model": 'model.name = "x"\n[model_providers.a]\nbase_url = "z"\n',
}
CODEX_MATRIX_DOTTED_FILES = {
    "dotted": 'model.name = "x"\nmodel_providers.a.base_url = "http://old"\nmodel_providers.a.http_headers.Authorization = "old"\n',
}
CODEX_MATRIX_DOTTED_PROVS = {
    "inline_a": CODEX_MATRIX_PROVS["inline_a"],
    "inline_nested": CODEX_MATRIX_PROVS["inline_nested"],
    "scalar": CODEX_MATRIX_PROVS["scalar"],
    "dotted_model": CODEX_MATRIX_PROVS["dotted_model"],
    "literal_only": "model = 'literal'\n",
}
CODEX_SNAP_PY = r'''import json, sys, tomllib
path = sys.argv[1]
text = open(path, encoding="utf-8").read()
try:
    data = tomllib.loads(text)
    kind = "ok"
except Exception as exc:
    data = str(exc)
    kind = "invalid"
comments = [line.strip() for line in text.splitlines() if line.strip().startswith("#")]
open(sys.argv[2], "w", encoding="utf-8").write(json.dumps({"kind": kind, "data": data, "comments": comments}, sort_keys=True, ensure_ascii=False))
'''

def codex_matrix_seed(provs):
    return ("import json, sqlite3, sys\n"
            "db = sqlite3.connect(sys.argv[1])\n"
            f"cfgs = {provs!r}\n"
            "db.execute(\"DELETE FROM providers WHERE app_type='codex'\")\n"
            "for i, (pid, cfg) in enumerate(cfgs.items()):\n"
            "    db.execute('INSERT INTO providers VALUES (?,?,?,?,?,?,?)', ('m_' + pid, 'codex', pid, None, 0, 100 + i, json.dumps({'config': cfg})))\n"
            "db.commit(); db.close()\n")

def codex_matrix_steps(files, provs, prefix):
    steps = [
        ("write", "seed.py", SEED),
        ("write", "matrix_prov.py", codex_matrix_seed(provs)),
        sh_in(SEED_IN + ' && python3 matrix_prov.py "$HOME/.cc-switch/cc-switch.db"'),
        ("write", "snap_codex.py", CODEX_SNAP_PY),
    ]
    for fn, ft in files.items():
        steps.append(("write", f"in/{prefix}_{fn}.toml", ft))
        for pn in provs:
            steps.append(sh_in(f'mkdir -p "$HOME/.codex" && cp "in/{prefix}_{fn}.toml" "$HOME/.codex/config.toml"'))
            steps.append(["providers", "set-current", "m_" + pn, "-a", "codex"])
            steps.append(sh_in(f'python3 snap_codex.py "$HOME/.codex/config.toml" "snap_{prefix}_{fn}_{pn}.json"'))
    return steps

def codex_matrix_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl): return False
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa != ba or pc != bc or po != bo: return False
        stripped = "\n".join(line for line in be.splitlines() if not line.startswith("Backed up existing live config to: "))
        if stripped: stripped += "\n"
        if pe != stripped: return False
    for key in set(pf) | set(bf):
        if key == "<BOX>/home/.codex/config.toml": continue
        if ".codex/config.toml.bak" in key: continue
        if pf.get(key) != bf.get(key): return False
    return True

CASES.append(("codex matrix 12 files x 7 providers", codex_matrix_steps(CODEX_MATRIX_FILES, CODEX_MATRIX_PROVS, "a")))
ACCEPTED["codex matrix 12 files x 7 providers"] = ("Codex merges match Python's tomllib data and comments; Blood may format new tables/blank lines differently and copies hand-edited files", codex_matrix_ok)
CASES.append(("codex matrix dotted keys", codex_matrix_steps(CODEX_MATRIX_DOTTED_FILES, CODEX_MATRIX_DOTTED_PROVS, "d")))
ACCEPTED["codex matrix dotted keys"] = ("Dotted model_providers keys keep their values and compare through tomllib; Blood may format new tables differently and copies hand-edited files", codex_matrix_ok)

CODEX_MULTILINE_FILES = {
    "empty": "",
    "inline": 'model_providers = {a = {base_url = "http://old"}}\nmodel = "old"\n',
    "inline_multi": 'model_providers = {a = {base_url = "http://old", http_headers = {Authorization = "old"}}, b = {base_url = "http://b"}}\nmodel = "old"\n',
    "provider_table": '[model_providers.a]\nbase_url = "http://old"\nname = "old"\n',
    "other": 'approval_policy = "never"\n',
}
CODEX_MULTILINE_PROVS = {
    "ml_basic": 'model = """m\nl"""\n',
    "ml_literal": "model = '''m\nl'''\n",
    "ml_cont": 'base_url = """\\\nhttp://x"""\nmodel_provider = "x"\n',
    "ml_table": '[model_providers.a]\nname = """m\nl"""\nbase_url = "http://u"\n',
    "ml_literal_table": "[model_providers.a]\nname = '''m\nl'''\nbase_url = \"http://u\"\n",
    "dotted_inline": 'model_providers.a = {base_url = "http://u"}\n',
    "dotted_inline_nested": 'model_providers.a = {base_url = "http://u", http_headers = {X = "1"}}\n',
    "dotted_scalar": 'model_providers.a = 5\n',
    "bracket_table": '[model_providers.a]\nbase_url = "http://u"\n',
    "inline_ml_string": "model_providers = {a = {name = '''a\nb'''}}\n",
    "dotted_inline_ml_array": 'model_providers.a = {base_url = ["x",\n "y"]}\n',
    "ml_table_array": '[model_providers.a]\ntags = ["x",\n  "y"]\nbase_url = "http://u"\n',
    "dotted_inline_ml_string": 'model_providers.a = {base_url = """\\\nm"""}\n',
    "inline_root_empty": 'model_providers = {}\n',
}
CASES.append(("codex multiline values and inline model_providers", codex_matrix_steps(CODEX_MULTILINE_FILES, CODEX_MULTILINE_PROVS, "m")))
ACCEPTED["codex multiline values and inline model_providers"] = ("Multi-line strings and dotted providers merge to Python's tomllib data; Blood may format differently and copies hand-edited files", codex_matrix_ok)

# ── Codex comments above replaced or deleted model_providers tables stay ───────────────────────

COMMENT_PROVS = {
    "old": '[model_providers.a]\nbase_url = "http://old"\n',
    "new": 'model = "new"\n[model_providers.a]\nbase_url = "http://new"\n',
    "scalar": 'model_providers = "scalar"\n',
}
COMMENT_REPLACE = '# above a\n[model_providers.a]\nbase_url = "http://old"\n\n[other]\nk = 1\n'
COMMENT_DELETE = '# above mp\n[model_providers.a]\nbase_url = "http://old"\n\n[other]\nk = 1\n'
CASES.append(("codex comments above replaced table", [
    ("write", "seed.py", SEED),
    ("write", "cprov.py", codex_matrix_seed(COMMENT_PROVS)),
    sh_in(SEED_IN + ' && python3 cprov.py "$HOME/.cc-switch/cc-switch.db"'),
    ("write", "snap_codex.py", CODEX_SNAP_PY),
    *put_in("c_replace.toml", COMMENT_REPLACE, ".codex/config.toml"),
    ["providers", "set-current", "m_new", "-a", "codex"],
    sh_in('python3 snap_codex.py "$HOME/.codex/config.toml" snap_replace.json'),
    *put_in("c_delete.toml", COMMENT_DELETE, ".codex/config.toml"),
    ["providers", "set-current", "m_scalar", "-a", "codex"],
    sh_in('python3 snap_codex.py "$HOME/.codex/config.toml" snap_delete.json'),
    sh_in('ls -1 "$HOME/.codex" | sort > codex_files.txt'),
]))

def comment_above_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl): return False
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa != ba or pc != bc or po != bo or pe != "" or be != "": return False
    for key in set(pf) | set(bf):
        if ".bak" in key: return False
    for snap, want in (("snap_replace.json", "# above a"), ("snap_delete.json", "# above mp")):
        k = "<WORK>/" + snap
        if pf.get(k) != bf.get(k): return False
        try:
            data = json.loads(bf.get(k) or "{}")
        except ValueError:
            return False
        if want not in data.get("comments", []): return False
    if pf.get("<WORK>/codex_files.txt") != bf.get("<WORK>/codex_files.txt"): return False
    return True

ACCEPTED["codex comments above replaced table"] = ("Comments directly above a model_providers table that is replaced or deleted stay, with no copy needed when the old values match a saved provider", comment_above_ok)

# ── the Codex TOML merge verification net catches a deliberately broken merge ───────────────────

def _toml_merge_safety_net():
    import os, pathlib, shutil, sqlite3, subprocess, tempfile, json as _json
    if os.environ.get("PYTHONPATH", ""):
        raise AssertionError("PYTHONPATH must be unset for this check")
    src = pathlib.Path(__file__).resolve().parents[2]
    box = pathlib.Path(tempfile.mkdtemp(prefix="cc-switch-sabotage-"))
    try:
        ws = box / "ws"; dbdir = box / "db"; home = box / "home"; cc = box / "cc"
        for p in (ws, dbdir, home, cc / ".cc-switch"):
            p.mkdir(parents=True, exist_ok=True)
        for name in ("kit", "net", "mcp", "store", "tools", "adapters"):
            shutil.copytree(src / name, ws / name)
        for name in ("package.lock", "workspace.blood"):
            shutil.copy2(src / name, ws / name)
        codex = ws / "adapters" / "cc-switch" / "codex.blood"
        text = codex.read_text()
        old = 'if provider_doc.has(key) { base.set(key.clone(), provider_doc.at(key)) }'
        assert text.count(old) == 1, "expected_codex_merge line not found once"
        codex.write_text(text.replace(old, 'if provider_doc.has(key) { base.set(key.clone(), kit.text("sabotaged")) }'))
        blood = os.environ.get("BLOOD")
        assert blood, "BLOOD is not set"
        comp = {k: os.environ[k] for k in ("BLOOD_TOOLCHAIN", "BLOOD_PKG_CACHE", "BLOOD_CC", "BLOOD_STD_STORE", "PATH") if os.environ.get(k)}
        env = dict(comp)
        env["HOME"] = str(home)
        env["CCSWITCH_HOME"] = str(cc)
        env["TMPDIR"] = str(box)
        out = box / "cli-anything-cc-switch"
        r = subprocess.run([blood, "--db", str(dbdir), "build", "cc_switch.main", "-o", str(out)], cwd=ws, env=env, capture_output=True, text=True, timeout=600)
        assert r.returncode == 0, (r.stdout + r.stderr)[-1000:]
        dbp = cc / ".cc-switch" / "cc-switch.db"
        db = sqlite3.connect(dbp)
        db.execute("CREATE TABLE providers (id TEXT, app_type TEXT, name TEXT, category TEXT, is_current INTEGER, sort_index INTEGER, settings_config TEXT)")
        db.execute("INSERT INTO providers VALUES (?,?,?,?,?,?,?)", ("old", "codex", "Old", None, 1, 1, _json.dumps({"config": 'model = "old"\n'})))
        db.execute("INSERT INTO providers VALUES (?,?,?,?,?,?,?)", ("new", "codex", "New", None, 0, 2, _json.dumps({"config": 'model = "gpt-5"\nbase_url = "http://x"\n[model_providers.x]\nbase_url = "http://x"\n'})))
        db.commit(); db.close()
        target = home / ".codex" / "config.toml"
        target.parent.mkdir(parents=True, exist_ok=True)
        before = 'model = "keep"\nother = 1\n'
        target.write_text(before)
        run_env = {"PATH": "/usr/bin:/bin:/usr/local/bin", "HOME": str(home), "CCSWITCH_HOME": str(cc), "TMPDIR": str(box), "LANG": "en_US.UTF-8"}
        p = subprocess.run([str(out), "providers", "set-current", "new", "-a", "codex"], env=run_env, capture_output=True, text=True, timeout=60)
        assert p.returncode == 1, (p.returncode, p.stdout[-300:], p.stderr[-500:])
        assert p.stdout == "", p.stdout
        last = p.stderr.strip().splitlines()[-1] if p.stderr.strip() else ""
        assert last == "RuntimeError: Codex config merge verification failed: merged config does not match the provider data", last
        assert target.read_text() == before
        assert not (target.parent / "config.toml.bak").exists()
        db = sqlite3.connect(dbp)
        cur = dict(db.execute("SELECT id, is_current FROM providers").fetchall())
        db.close()
        assert cur == {"old": 1, "new": 0}, cur
    finally:
        shutil.rmtree(box, ignore_errors=True)

CASES.append(("codex merge verification catches a broken merge", [["--help"], ("call", _toml_merge_safety_net)]))


# ── minors: scientific float formatting, non-UTF-8 live files, protected folders ────────────────

FLOAT_USAGE_SEED = r'''import os, sqlite3, sys, time
db = sqlite3.connect(sys.argv[1])
now = int(time.time())
db.execute("INSERT INTO proxy_request_logs VALUES (?,?,?,?,?,?,?,?)", ("hermes", "big-float", 200, 1e300, 1e300, 1e-7, 10, now - 5))
db.execute("INSERT INTO proxy_request_logs VALUES (?,?,?,?,?,?,?,?)", ("hermes", "neg-float", 200, -1e300, -1e300, 0.0002, 10, now - 4))
db.execute("INSERT INTO proxy_request_logs VALUES (?,?,?,?,?,?,?,?)", ("hermes", "small-int", 200, 1234567, 7654321, 0.5, 10, now - 3))
db.commit(); db.close()
'''
CASES.append(("usage stats scientific floats", [
    ("write", "seed.py", SEED), ("write", "float_seed.py", FLOAT_USAGE_SEED),
    sh_in(SEED_IN + ' && python3 float_seed.py "$HOME/.cc-switch/cc-switch.db"'),
    *both("usage", "stats"), *both("usage", "stats", "-a", "hermes"), *both("usage", "logs"),
]))

NONUTF8_HEX_PY = r'''import os, stat, sys
p = sys.argv[1]
if not os.path.exists(p):
    print("missing")
else:
    b = open(p, "rb").read()
    print(b.hex(), oct(stat.S_IMODE(os.stat(p).st_mode)))
'''

OC_TEXT_SEED = ("import json, sqlite3, sys\n"
                "db = sqlite3.connect(sys.argv[1])\n"
                "db.execute('INSERT OR REPLACE INTO providers VALUES (?,?,?,?,?,?,?)', ('o8', 'opencode', 'OpenCode Text', None, 0, 9, json.dumps({'config': 'provider:\\n  x: 1\\n'})))\n"
                "db.commit(); db.close()\n")

CASES.append(("files: non-UTF-8 whole replacements", [
    ("write", "seed.py", SEED), ("write", "oc_text.py", OC_TEXT_SEED),
    sh_in(SEED_IN + ' && python3 oc_text.py "$HOME/.cc-switch/cc-switch.db"'),
    ("write", "bakhex.py", NONUTF8_HEX_PY),
    sh_in('mkdir -p "$HOME/.openclaw" && printf \'\\377\\376OC\' > "$HOME/.openclaw/openclaw.json"'),
    ["providers", "set-current", "w1", "-a", "openclaw"],
    sh_in('python3 bakhex.py "$HOME/.openclaw/openclaw.json.bak" > bak_openclaw.txt'),
    sh_in('mkdir -p "$HOME/.hermes" && printf \'\\377\\376HM\' > "$HOME/.hermes/config.yaml"'),
    ["providers", "set-current", "h1", "-a", "hermes"],
    sh_in('python3 bakhex.py "$HOME/.hermes/config.yaml.bak" > bak_hermes.txt'),
    sh_in('mkdir -p "$HOME/.gemini" && printf \'\\377\\376GS\' > "$HOME/.gemini/settings.json"'),
    ["providers", "set-current", "g1", "-a", "gemini"],
    sh_in('python3 bakhex.py "$HOME/.gemini/settings.json.bak" > bak_gemini.txt'),
    sh_in('mkdir -p "$HOME/.codex" && printf \'\\377\\376CA\' > "$HOME/.codex/auth.json"'),
    ["providers", "set-current", "x1", "-a", "codex"],
    sh_in('python3 bakhex.py "$HOME/.codex/auth.json.bak" > bak_codex.txt'),
    sh_in('mkdir -p "$HOME/.config/opencode" && printf \'\\377\\376OP\' > "$HOME/.config/opencode/opencode.json"'),
    ["providers", "set-current", "o8", "-a", "opencode"],
    sh_in('python3 bakhex.py "$HOME/.config/opencode/opencode.json.bak" > bak_opencode.txt'),
]))

def nonutf8_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    expected = [
        ("<BOX>/home/.openclaw/openclaw.json.bak", "fffe4f43", "bak_openclaw.txt"),
        ("<BOX>/home/.hermes/config.yaml.bak", "fffe484d", "bak_hermes.txt"),
        ("<BOX>/home/.gemini/settings.json.bak", "fffe4753", "bak_gemini.txt"),
        ("<BOX>/home/.codex/auth.json.bak", "fffe4341", "bak_codex.txt"),
        ("<BOX>/home/.config/opencode/opencode.json.bak", "fffe4f50", "bak_opencode.txt"),
    ]
    if len(pl) != 5 or len(bl) != 5: return False
    for i, (bak, hexv, bakfile) in enumerate(expected):
        pa, pc, po, pe = pl[i]; ba, bc, bo, be = bl[i]
        if pa != ba or pc != 0 or bc != 0 or po != bo or pe != "": return False
        if be != "Backed up existing live config to: " + bak + "\n": return False
        if bf.get("<WORK>/" + bakfile) != hexv + " 0o600\n": return False
        if pf.get("<WORK>/" + bakfile) != "missing\n": return False
        if bak in pf or bak not in bf: return False
    for key in set(pf) | set(bf):
        if ".bak" in key: continue
        if key.startswith("<WORK>/bak_") and key.endswith(".txt"): continue
        if pf.get(key) != bf.get(key): return False
    return True

ACCEPTED["files: non-UTF-8 whole replacements"] = ("Blood replaces non-UTF-8 whole live files and keeps their raw bytes in a 0600 .bak copy", nonutf8_ok)

CASES.append(("files: read-only folder hand-edited merge", [
    ("write", "seed.py", SEED), ("write", "ab.py", AB_PY), sh_in(SEED_IN + " && " + AB_SETUP),
    *put_in("pf_settings.json", '{"env": {"API_KEY": "hand-api-key"}}', ".claude/settings.json"),
    *put_in("pf_codex.toml", 'model = "hand-model"\n', ".codex/config.toml"),
    *put_in("pf_gemini.env", 'GEMINI_API_KEY=hand-gemini\n', ".gemini/.env"),
    *put_in("pf_opencode.json", json.dumps({"provider": {"o2": {"type": "openai", "options": {"apiKey": "hand-opencode"}}}}, indent=2) + "\n", ".config/opencode/opencode.json"),
    sh_in('chmod 555 "$HOME/.claude" "$HOME/.codex" "$HOME/.gemini" "$HOME/.config/opencode"'),
    ["providers", "set-current", "c2", "-a", "claude"],
    ["providers", "set-current", "x2", "-a", "codex"],
    ["providers", "set-current", "g2", "-a", "gemini"],
    ["providers", "set-current", "o2", "-a", "opencode"],
    sh_in('chmod 755 "$HOME/.claude" "$HOME/.codex" "$HOME/.gemini" "$HOME/.config/opencode"'),
    ["providers", "list"],
]))

def readonly_folder_merge_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 5 or len(bl) != 5: return False
    specs = [
        (r"^CRASH PermissionError: \[Errno 13\] Permission denied: '<BOX>/home/\.claude/\.settings\.json\.[a-z0-9_]+'\n$", "<BOX>/home/.claude/settings.json.bak"),
        (r"^CRASH PermissionError: \[Errno 13\] Permission denied: '<BOX>/home/\.codex/\.config\.toml\.[a-z0-9_]+'\n$", "<BOX>/home/.codex/config.toml.bak"),
        (r"^CRASH PermissionError: \[Errno 13\] Permission denied: '<BOX>/home/\.gemini/\.\.env\.[a-z0-9_]+'\n$", "<BOX>/home/.gemini/.env.bak"),
        (r"^CRASH PermissionError: \[Errno 13\] Permission denied: '<BOX>/home/\.config/opencode/\.opencode\.json\.[a-z0-9_]+'\n$", "<BOX>/home/.config/opencode/opencode.json.bak"),
    ]
    for i, (pypat, bak) in enumerate(specs):
        pa, pc, po, pe = pl[i]; ba, bc, bo, be = bl[i]
        if pa != ba or pc != 1 or bc != 1 or po != "" or bo != "": return False
        if not _re.match(pypat, pe): return False
        if be != _crash("PermissionError", "[Errno 13] Permission denied: '" + bak + "'"): return False
        if bak in bf or bak in pf: return False
    if pl[4] != bl[4]: return False
    if pf != bf: return False
    return True

ACCEPTED["files: read-only folder hand-edited merge"] = ("With a protected folder, a merge whose old values need a copy fails with PermissionError naming the .bak path and touches no file", readonly_folder_merge_ok)



def _blood_settings_list_scaling():
    import os, pathlib, shutil, sqlite3, subprocess, tempfile, time
    if os.environ.get("PYTHONPATH", ""):
        raise AssertionError("PYTHONPATH must be unset for this check")
    binary = pathlib.Path(__file__).resolve().parents[2] / "dist" / "cli-anything-cc-switch"
    assert binary.exists(), f"missing {binary}"
    box = pathlib.Path(tempfile.mkdtemp(prefix="cc-switch-scale-"))
    try:
        home = box / "home"; home.mkdir()
        cc = box / "cc"; (cc / ".cc-switch").mkdir(parents=True)
        env = {"PATH": "/usr/bin:/bin:/usr/local/bin", "HOME": str(home), "CCSWITCH_HOME": str(cc), "TMPDIR": str(box), "LANG": "en_US.UTF-8"}
        def time_for(n):
            dbp = cc / ".cc-switch" / "cc-switch.db"
            if dbp.exists(): dbp.unlink()
            db = sqlite3.connect(dbp)
            db.execute("CREATE TABLE settings (key TEXT, value TEXT)")
            db.executemany("INSERT INTO settings VALUES (?,?)", [(f"key{i:06d}", "v" * 20) for i in range(n)])
            db.commit(); db.close()
            best = 999.0
            for _ in range(4):
                t = time.perf_counter()
                p = subprocess.run([str(binary), "--json", "settings", "list"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
                best = min(best, time.perf_counter() - t)
                assert p.returncode == 0
            return best
        small = time_for(4000)
        large = time_for(16000)
        assert large < 5.0 * max(small, 0.002), (small, large)
    finally:
        shutil.rmtree(box, ignore_errors=True)

CASES.append(("settings list scales linearly", [["--help"], ("call", _blood_settings_list_scaling)]))


def _blood_concurrency_and_kill():
    import os, pathlib, stat, sqlite3, subprocess, tempfile, shutil, signal, time, json as _json
    if os.environ.get("PYTHONPATH", ""):
        raise AssertionError("PYTHONPATH must be unset for this check")
    binary = pathlib.Path(__file__).resolve().parents[2] / "dist" / "cli-anything-cc-switch"
    assert binary.exists(), f"missing {binary}"
    box = pathlib.Path(tempfile.mkdtemp(prefix="cc-switch-conc-"))
    try:
        home = box / "home"; home.mkdir()
        cc = home / ".cc-switch"; cc.mkdir()
        db = sqlite3.connect(cc / "cc-switch.db")
        db.execute("CREATE TABLE providers (id TEXT, app_type TEXT, name TEXT, category TEXT, is_current INTEGER, sort_index INTEGER, settings_config TEXT)")
        pad = "A" * 2_000_000
        cfgs = [("w1", {"a": 1, "pad": pad}), ("w2", {"b": 2, "pad": pad})]
        for i, (pid, cfg) in enumerate(cfgs):
            db.execute("INSERT INTO providers VALUES (?,?,?,?,?,?,?)", (pid, "openclaw", pid, None, 1 if i == 0 else 0, i + 1, _json.dumps(cfg)))
        db.commit(); db.close()
        env = {"PATH": "/usr/bin:/bin:/usr/local/bin", "HOME": str(home), "TMPDIR": str(box), "LANG": "en_US.UTF-8"}
        bodies = [_json.dumps(cfg, indent=2, ensure_ascii=False) + "\n" for _, cfg in cfgs]
        for _ in range(4):
            ps = [subprocess.Popen([str(binary), "providers", "set-current", pid, "-a", "openclaw"], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for pid in ("w1", "w2")]
            outs = [p.communicate(timeout=60) for p in ps]
            assert [p.returncode for p in ps] == [0, 0], [o[1][:200] for o in outs]
            target = home / ".openclaw" / "openclaw.json"
            assert target.read_text() in bodies
            names = sorted(f.name for f in (home / ".openclaw").iterdir())
            assert names == ["openclaw.json"], names
        target = home / ".openclaw" / "openclaw.json"
        kills = 0
        for trial in range(6):
            # Remove leftover temps of earlier trials so the watcher only sees this run's temp.
            for f in (home / ".openclaw").iterdir():
                if f.name.startswith(".openclaw.json."):
                    f.unlink()
            old = _json.dumps({"old": trial}, indent=2) + "\n"
            target.write_text(old)
            p = subprocess.Popen([str(binary), "providers", "set-current", "w2", "-a", "openclaw"], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            seen = None
            deadline = time.time() + 30
            while time.time() < deadline and p.poll() is None:
                for f in (home / ".openclaw").iterdir():
                    if f.name.startswith(".openclaw.json."):
                        mode = stat.S_IMODE(f.lstat().st_mode)
                        assert mode & 0o077 == 0, oct(mode)
                        seen = f.name
                        os.kill(p.pid, signal.SIGKILL)
                        break
                if seen: break
            p.communicate(timeout=30)
            if seen:
                assert p.returncode == -signal.SIGKILL
                kills += 1
            now = target.read_text()
            assert now in (old, bodies[1]), "target became partial after SIGKILL"
            for f in (home / ".openclaw").iterdir():
                if f.name.startswith(".openclaw.json."):
                    assert stat.S_IMODE(f.lstat().st_mode) & 0o077 == 0, oct(f.lstat().st_mode)
            if kills:
                break
        assert kills > 0, "could not catch a temp file while writing"
    finally:
        shutil.rmtree(box, ignore_errors=True)

CASES.append(("set-current concurrency and SIGKILL", [["--help"], ("call", _blood_concurrency_and_kill)]))


# ── switching provider removes what the departing one set and the new one does not ──────────────

SWITCH_SEED_PY = r'''import json, sqlite3, sys
db = sqlite3.connect(sys.argv[1])
def prov(i, app, name, cfg):
    db.execute("INSERT OR REPLACE INTO providers VALUES (?,?,?,?,?,?,?)", (i, app, name, None, 0, 30, json.dumps(cfg)))
prov("swc_a", "claude", "Claude A", {"env": {"ANTHROPIC_AUTH_TOKEN": "sk-cl-token-old-1234567890", "ANTHROPIC_BASE_URL": "https://old.example.test"}})
prov("swc_b", "claude", "Claude B", {"env": {"ANTHROPIC_API_KEY": "sk-cl-key-new-1234567890"}})
prov("swg_a", "gemini", "Gemini A", {"env": {"GEMINI_API_KEY": "sk-gm-key-old-1234567890", "GEMINI_AUTH_TOKEN": "sk-gm-token-old-1234567890", "GEMINI_BASE_URL": "https://old.example.test"}})
prov("swg_b", "gemini", "Gemini B", {"env": {"GEMINI_API_KEY": "sk-gm-key-new-1234567890"}})
prov("swx_a", "codex", "Codex A", {"config": "model = \"gpt-5\"\n", "auth": {"OPENAI_API_KEY": "sk-cx-old-1234567890"}})
prov("swx_b", "codex", "Codex B", {"config": "model = \"gpt-5-mini\"\n"})
db.commit(); db.close()
'''
SWITCH_BASE = [("write", "seed.py", SEED), ("write", "switch_seed.py", SWITCH_SEED_PY),
               sh_in(SEED_IN + ' && python3 switch_seed.py "$HOME/.cc-switch/cc-switch.db"')]
EDIT_CLAUDE = r'''import json, os
p = os.path.join(os.environ["HOME"], ".claude", "settings.json")
d = json.load(open(p))
e = d.setdefault("env", {})
e["HAND_EXTRA"] = "keep"
e["ANTHROPIC_AUTH_TOKEN"] = "sk-cl-hand-token-1234567890"
json.dump(d, open(p, "w"), indent=2)
open(p, "a").write("\n")
'''
EDIT_CODEX = r'''import json, os
p = os.path.join(os.environ["HOME"], ".codex", "auth.json")
d = json.load(open(p))
d["HAND_EXTRA"] = "keep"
json.dump(d, open(p, "w"), indent=2)
open(p, "a").write("\n")
'''

CASES.append(("switch clears claude env", SWITCH_BASE + [
    ("write", "edit_claude.py", EDIT_CLAUDE),
    ["providers", "set-current", "swc_a", "-a", "claude"],
    ["providers", "set-current", "swc_b", "-a", "claude"],
    sh_in('cp "$HOME/.claude/settings.json" claude_clean.json'),
    ["providers", "set-current", "swc_a", "-a", "claude"],
    sh_in('python3 edit_claude.py'),
    ["providers", "set-current", "swc_b", "-a", "claude"],
    sh_in('cp "$HOME/.claude/settings.json" claude_hand.json'),
]))

def switch_claude_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl): return False
    for a, b in zip(pl, bl):
        if a[0] != b[0] or a[1] != b[1] or a[2] != b[2] or a[3] != "": return False
    for k in bf:
        if k.endswith(".bak"): return False
    try:
        clean = json.loads(bf.get("<WORK>/claude_clean.json") or "").get("env", {})
        hand = json.loads(bf.get("<WORK>/claude_hand.json") or "").get("env", {})
    except ValueError:
        return False
    if clean != {"ANTHROPIC_API_KEY": "sk-cl-key-new-1234567890"}: return False
    if hand.get("ANTHROPIC_API_KEY") != "sk-cl-key-new-1234567890": return False
    if hand.get("ANTHROPIC_AUTH_TOKEN") != "sk-cl-hand-token-1234567890": return False
    if hand.get("HAND_EXTRA") != "keep" or "ANTHROPIC_BASE_URL" in hand: return False
    return True

ACCEPTED["switch clears claude env"] = ("set-current removes departing claude env keys that the new provider does not define when the live value still matches the saved one, and keeps hand-changed or hand-added keys", switch_claude_ok)

CASES.append(("switch clears gemini env", SWITCH_BASE + [
    ["providers", "set-current", "swg_a", "-a", "gemini"],
    ["providers", "set-current", "swg_b", "-a", "gemini"],
    sh_in('cp "$HOME/.gemini/.env" gemini_clean.env'),
    ["providers", "set-current", "swg_a", "-a", "gemini"],
    sh_in('printf "HAND_EXTRA=keep\\n" >> "$HOME/.gemini/.env" && sed -i "s/^GEMINI_AUTH_TOKEN=.*/GEMINI_AUTH_TOKEN=sk-gm-hand-token-1234567890/" "$HOME/.gemini/.env"'),
    ["providers", "set-current", "swg_b", "-a", "gemini"],
    sh_in('cp "$HOME/.gemini/.env" gemini_hand.env'),
]))

def _env_map(text):
    out = {}
    for line in (text or "").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
    return out

def switch_gemini_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl): return False
    for a, b in zip(pl, bl):
        if a[0] != b[0] or a[1] != b[1] or a[2] != b[2] or a[3] != "": return False
    for k in bf:
        if k.endswith(".bak"): return False
    clean = _env_map(bf.get("<WORK>/gemini_clean.env"))
    hand = _env_map(bf.get("<WORK>/gemini_hand.env"))
    if clean != {"GEMINI_API_KEY": "sk-gm-key-new-1234567890"}: return False
    if hand.get("GEMINI_API_KEY") != "sk-gm-key-new-1234567890": return False
    if hand.get("GEMINI_AUTH_TOKEN") != "sk-gm-hand-token-1234567890": return False
    if hand.get("HAND_EXTRA") != "keep" or "GEMINI_BASE_URL" in hand: return False
    return True

ACCEPTED["switch clears gemini env"] = ("set-current removes departing gemini .env keys that the new provider does not define when the live value still matches the saved one, and keeps hand-changed or hand-added keys", switch_gemini_ok)

CASES.append(("switch clears codex auth", SWITCH_BASE + [
    ("write", "edit_codex.py", EDIT_CODEX),
    ["providers", "set-current", "swx_a", "-a", "codex"],
    ["providers", "set-current", "swx_b", "-a", "codex"],
    sh_in('cp "$HOME/.codex/config.toml" codex_clean.toml && if [ -e "$HOME/.codex/auth.json" ]; then echo yes > codex_auth_clean.txt; else echo no > codex_auth_clean.txt; fi'),
    ["providers", "set-current", "swx_a", "-a", "codex"],
    sh_in('python3 edit_codex.py'),
    ["providers", "set-current", "swx_b", "-a", "codex"],
    sh_in('cp "$HOME/.codex/config.toml" codex_hand.toml && if [ -e "$HOME/.codex/auth.json" ]; then echo yes > codex_auth_hand.txt; else echo no > codex_auth_hand.txt; fi'),
]))

def switch_codex_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl): return False
    for a, b in zip(pl, bl):
        if a[0] != b[0] or a[1] != b[1] or a[2] != b[2] or a[3] != "": return False
    for k in bf:
        if k.endswith(".bak"): return False
    if bf.get("<WORK>/codex_auth_clean.txt") != "no\n": return False
    if bf.get("<WORK>/codex_auth_hand.txt") != "yes\n": return False
    if 'model = "gpt-5-mini"' not in (bf.get("<WORK>/codex_clean.toml") or ""): return False
    auth = json.loads(bf.get("<BOX>/home/.codex/auth.json") or "{}")
    if auth.get("HAND_EXTRA") != "keep": return False
    return True

ACCEPTED["switch clears codex auth"] = ("set-current deletes codex auth.json when it is exactly the departing provider's auth and the new provider has none, and keeps a hand-modified auth.json", switch_codex_ok)


STRICT_SEED_PY = r'''import json, sqlite3, sys
db = sqlite3.connect(sys.argv[1])
def prov(i, app, name, cfg):
    db.execute("INSERT OR REPLACE INTO providers VALUES (?,?,?,?,?,?,?)", (i, app, name, None, 0, 60, json.dumps(cfg)))
prov("stc_a", "claude", "Strict Claude A", {"env": {"FLAG": 1}})
prov("stc_b", "claude", "Strict Claude B", {"env": {"ANOTHER": "new"}})
prov("stx_a", "codex", "Strict Codex A", {"config": "model = \"gpt-5\"\n", "auth": {"use_key": 1}})
prov("stx_b", "codex", "Strict Codex B", {"config": "model = \"gpt-5\"\n"})
prov("stx_dup_a", "codex", "Strict Dup A", {"config": "model = \"gpt-5\"\n", "auth": {"K": "guardada"}})
prov("stx_dup_b", "codex", "Strict Dup B", {"config": "model = \"gpt-5\"\n"})
prov("stx7_a", "codex", "Strict Readonly Folder A", {"config": "model = \"gpt-5\"\n", "auth": {"use_key": 1}})
prov("stx7_b", "codex", "Strict Readonly Folder B", {"config": "model = \"gpt-5-mini\"\n"})
db.commit(); db.close()
'''
STRICT_BASE = [("write", "seed.py", SEED), ("write", "strict_seed.py", STRICT_SEED_PY),
               sh_in(SEED_IN + ' && python3 strict_seed.py "$HOME/.cc-switch/cc-switch.db"')]

CASES.append(("switch keeps claude env with another type", STRICT_BASE + [
    ["providers", "set-current", "stc_a", "-a", "claude"],
    sh_in('python3 -c "import json,os; p=os.path.join(os.environ[\'HOME\'],\'.claude\',\'settings.json\'); d=json.load(open(p)); d[\'env\'][\'FLAG\']=True; open(p,\'w\').write(json.dumps(d,indent=2)+chr(10))"'),
    ["providers", "set-current", "stc_b", "-a", "claude"],
    sh_in('cp "$HOME/.claude/settings.json" claude_final.json'),
]))

CASES.append(("switch keeps codex auth with another type", STRICT_BASE + [
    ["providers", "set-current", "stx_a", "-a", "codex"],
    sh_in('python3 -c "import json,os; p=os.path.join(os.environ[\'HOME\'],\'.codex\',\'auth.json\'); d=json.load(open(p)); d[\'use_key\']=True; open(p,\'w\').write(json.dumps(d,indent=2)+chr(10))"'),
    ["providers", "set-current", "stx_b", "-a", "codex"],
    sh_in('cp "$HOME/.codex/auth.json" auth_final.json'),
    ["providers", "list", "-a", "codex"],
]))

def keep_auth_ok(warn_target, before_files=None):
    def check(python, blood):
        (pl, pf), (bl, bf) = python, blood
        if len(pl) != len(bl) or pf != bf: return False
        for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
            if pa != ba or pc != bc or po != bo or pe != "": return False
            if ba[:2] == ["providers", "set-current"] and pa[2] in ("stx_b", "stx_dup_b"):
                if bc != 0 or be != "Kept existing live config: " + warn_target + "\n": return False
            elif be != "": return False
        return True
    return check

ACCEPTED["switch keeps codex auth with another type"] = (
    "Blood keeps a departing codex auth.json whose value has another JSON type and warns once on stderr",
    keep_auth_ok("<BOX>/home/.codex/auth.json"))

CASES.append(("switch keeps codex auth with repeated keys", STRICT_BASE + [
    ["providers", "set-current", "stx_dup_a", "-a", "codex"],
    *put_in("dup_auth.json", '{"K": "mía", "K": "guardada"}\n', ".codex/auth.json"),
    ["providers", "set-current", "stx_dup_b", "-a", "codex"],
    sh_in('cp "$HOME/.codex/auth.json" auth_dup_final.json'),
    ["providers", "list", "-a", "codex"],
]))

ACCEPTED["switch keeps codex auth with repeated keys"] = (
    "Blood keeps a departing codex auth.json with a repeated object key and warns once on stderr",
    keep_auth_ok("<BOX>/home/.codex/auth.json"))

CASES.append(("switch unreadable codex auth continues", STRICT_BASE + [
    ["providers", "set-current", "stx_a", "-a", "codex"],
    sh_in('chmod 000 "$HOME/.codex/auth.json"'),
    ["providers", "set-current", "stx_b", "-a", "codex"],
    sh_in('chmod 644 "$HOME/.codex/auth.json" && cp "$HOME/.codex/auth.json" auth_unreadable_final.json'),
    ["providers", "list", "-a", "codex"],
]))

def unreadable_auth_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or pf != bf: return False
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa != ba or pc != bc or po != bo: return False
        if pa[:2] == ["providers", "set-current"] and pa[2] == "stx_b":
            if bc != 0 or be != "Kept existing live config: <BOX>/home/.codex/auth.json\n": return False
        elif pe != be: return False
    return True

ACCEPTED["switch unreadable codex auth continues"] = (
    "An unreadable auth.json is kept with a warning and the provider switch completes",
    unreadable_auth_ok)

CASES.append(("switch keeps symlinked codex auth", STRICT_BASE + [
    ["providers", "set-current", "stx_a", "-a", "codex"],
    sh_in('cp "$HOME/.codex/auth.json" "$HOME/real_auth.json" && rm "$HOME/.codex/auth.json" && ln -s ../real_auth.json "$HOME/.codex/auth.json"'),
    ["providers", "set-current", "stx_b", "-a", "codex"],
    ["providers", "list", "-a", "codex"],
]))

def symlink_auth_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or pf != bf: return False
    if bf.get("<BOX>/home/.codex/auth.json") != "-> ../real_auth.json": return False
    if bf.get("<BOX>/home/real_auth.json") != pf.get("<BOX>/home/real_auth.json"): return False
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa != ba or pc != bc or po != bo: return False
        if pa[:2] == ["providers", "set-current"] and pa[2] == "stx_b":
            if bc != 0 or be != "Kept existing live config: <BOX>/home/.codex/auth.json\n": return False
        elif pe != be: return False
    return True

ACCEPTED["switch keeps symlinked codex auth"] = (
    "A symlinked auth.json is kept, its target is not removed and the switch warns once on stderr",
    symlink_auth_ok)

CASES.append(("switch keeps read-only codex auth", STRICT_BASE + [
    ("write", "modes.py", MODE_PY),
    ["providers", "set-current", "stx_a", "-a", "codex"],
    sh_in('chmod 444 "$HOME/.codex/auth.json" && python3 modes.py .codex/auth.json > auth_mode_before.txt'),
    ["providers", "set-current", "stx_b", "-a", "codex"],
    sh_in('python3 modes.py .codex/auth.json > auth_mode_after.txt'),
    sh_in('chmod 644 "$HOME/.codex/auth.json" && cp "$HOME/.codex/auth.json" auth_ro_final.json'),
    ["providers", "list", "-a", "codex"],
]))

def readonly_auth_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or pf != bf: return False
    if bf.get("<WORK>/auth_mode_before.txt") != "0o444\n" or bf.get("<WORK>/auth_mode_after.txt") != "0o444\n": return False
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa != ba or pc != bc or po != bo: return False
        if pa[:2] == ["providers", "set-current"] and pa[2] == "stx_b":
            if bc != 0 or be != "Kept existing live config: <BOX>/home/.codex/auth.json\n": return False
        elif pe != be: return False
    return True

ACCEPTED["switch keeps read-only codex auth"] = (
    "A read-only auth.json is left in place with a warning instead of being deleted",
    readonly_auth_ok)

CASES.append(("switch with codex folder not writable leaves auth", STRICT_BASE + [
    ["providers", "set-current", "stx7_a", "-a", "codex"],
    sh_in('chmod 555 "$HOME/.codex"'),
    ["providers", "set-current", "stx7_b", "-a", "codex"],
    sh_in('chmod 755 "$HOME/.codex" && cp "$HOME/.codex/config.toml" config_final.toml && cp "$HOME/.codex/auth.json" auth_dir_final.json'),
    ["providers", "list", "-a", "codex"],
]))

def dir_readonly_auth_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 3 or len(bl) != 3: return False
    if pl[0] != bl[0]: return False
    pa, pc, po, pe = pl[1]; ba, bc, bo, be = bl[1]
    if pa != ba or pc != 1 or po != "": return False
    if not _re.match(r"^CRASH PermissionError: \[Errno 13\] Permission denied: '<BOX>/home/\.codex/\.config\.toml\.[a-z0-9_]+'\n$", pe): return False
    if bc != 0: return False
    if bo != "  Written live config to: <BOX>/home/.codex/config.toml\nSwitched codex to provider: Strict Readonly Folder B\n": return False
    if be != "Kept existing live config: <BOX>/home/.codex/auth.json\n": return False
    if bf.get("<BOX>/home/.codex/config.toml") != 'model = "gpt-5-mini"\n': return False
    if pf.get("<BOX>/home/.codex/config.toml") != 'model = "gpt-5"\n': return False
    if bf.get("<BOX>/home/.codex/auth.json") != pf.get("<BOX>/home/.codex/auth.json"): return False
    if 'use_key' not in (bf.get("<BOX>/home/.codex/auth.json") or ""): return False
    if bf.get("<WORK>/config_final.toml") != bf.get("<BOX>/home/.codex/config.toml"): return False
    if pf.get("<WORK>/config_final.toml") != pf.get("<BOX>/home/.codex/config.toml"): return False
    pa, pc, po, pe = pl[2]; ba, bc, bo, be = bl[2]
    if pa != ba or pc != 0 or bc != 0 or pe != "" or be != "": return False
    if not any("stx7_a" in l and "*" in l for l in po.splitlines()): return False
    if not any("stx7_b" in l and "*" in l for l in bo.splitlines()): return False
    allowed = {"<BOX>/home/.codex/config.toml", "<WORK>/config_final.toml"}
    for k in set(pf) | set(bf):
        if k in allowed: continue
        if pf.get(k) != bf.get(k): return False
    return True

ACCEPTED["switch with codex folder not writable leaves auth"] = (
    "When the codex folder cannot remove auth.json, the config.toml write still succeeds and auth.json stays with a warning",
    dir_readonly_auth_ok)

SAVED_DUP_SEED = r'''import sqlite3, sys
db = sqlite3.connect(sys.argv[1])
db.execute("DELETE FROM providers WHERE app_type='codex'")
def prov_raw(i, name, raw):
    db.execute("INSERT OR REPLACE INTO providers VALUES (?,?,?,?,?,?,?)", (i, "codex", name, None, 0, 60, raw))
prov_raw("sd_a", "Saved Dup A", '{"config": "model = \\"gpt-5\\"\\n", "auth": {"K": "m\\u00eda", "K": "guardada"}}')
prov_raw("sd_b", "Saved Dup B", '{"config": "model = \\"gpt-5\\"\\n"}')
db.commit(); db.close()
'''

CASES.append(("switch keeps codex auth when saved config repeats a key", [
    ("write", "seed.py", SEED), ("write", "saved_dup_seed.py", SAVED_DUP_SEED),
    sh_in(SEED_IN + ' && python3 saved_dup_seed.py "$HOME/.cc-switch/cc-switch.db"'),
    ["providers", "set-current", "sd_a", "-a", "codex"],
    ["providers", "set-current", "sd_b", "-a", "codex"],
    sh_in('cp "$HOME/.codex/auth.json" saved_dup_auth.json'),
    ["providers", "list", "-a", "codex"],
]))

def saved_dup_auth_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or pf != bf: return False
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa != ba or pc != bc or po != bo: return False
        if pa[:2] == ["providers", "set-current"] and pa[2] == "sd_b":
            if bc != 0 or be != "Kept existing live config: <BOX>/home/.codex/auth.json\n": return False
        elif pe != be: return False
    if 'guardada' not in (bf.get("<BOX>/home/.codex/auth.json") or ""): return False
    return True

ACCEPTED["switch keeps codex auth when saved config repeats a key"] = (
    "A saved provider auth object with repeated keys never matches live auth.json, so Blood keeps it with a warning",
    saved_dup_auth_ok)

GEMINI_MSG_SEED_PY = r'''import json, sqlite3, sys
db = sqlite3.connect(sys.argv[1])
db.execute("DELETE FROM providers WHERE app_type='gemini'")
def prov(i, name, cfg):
    db.execute("INSERT INTO providers VALUES (?,?,?,?,?,?,?)", (i, "gemini", name, None, 0, 70, json.dumps(cfg)))
prov("g9_env", "G9 Env", {"env": {"GEMINI_API_KEY": "sk-g9-old-1234567890"}})
prov("g9_cfg", "G9 Config", {"config": {"theme": "light"}})
prov("g9_auth", "G9 Auth", {"auth": {"token": "x"}})
db.commit(); db.close()
'''
GEMINI_MSG_BASE = [("write", "seed.py", SEED), ("write", "gem9_seed.py", GEMINI_MSG_SEED_PY),
                   sh_in(SEED_IN + ' && python3 gem9_seed.py "$HOME/.cc-switch/cc-switch.db"')]

CASES.append(("gemini auth-only provider prints note and creates no env", GEMINI_MSG_BASE + [
    ["providers", "set-current", "g9_env", "-a", "gemini"],
    sh_in('rm "$HOME/.gemini/.env"'),
    ["providers", "set-current", "g9_auth", "-a", "gemini"],
]))

CASES.append(("gemini config-only message names only settings", GEMINI_MSG_BASE + [
    ["providers", "set-current", "g9_env", "-a", "gemini"],
    ["providers", "set-current", "g9_cfg", "-a", "gemini"],
]))

def gemini_drop_env_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl): return False
    for a, b in zip(pl, bl):
        if a != b: return False
    if "<BOX>/home/.gemini/.env" in bf: return False
    if pf.get("<BOX>/home/.gemini/.env") != "GEMINI_API_KEY=sk-g9-old-1234567890\n": return False
    for k in set(pf) | set(bf):
        if k == "<BOX>/home/.gemini/.env": continue
        if pf.get(k) != bf.get(k): return False
    return True

ACCEPTED["gemini config-only message names only settings"] = (
    "Blood prints only the settings.json target for a config-only provider and removes the emptied .env",
    gemini_drop_env_ok)

CASES.append(("gemini auth-only switch removes emptied env", GEMINI_MSG_BASE + [
    ["providers", "set-current", "g9_env", "-a", "gemini"],
    ["providers", "set-current", "g9_auth", "-a", "gemini"],
]))

ACCEPTED["gemini auth-only switch removes emptied env"] = (
    "Blood prints the Python note for a provider writing nothing and removes a .env left empty by departing keys",
    gemini_drop_env_ok)

# ── minors: .env ':' lines and backticks, hermes final newline, checks refuse PYTHONPATH ────────

MINOR_ENV_SEED = r'''import json, sqlite3, sys
db = sqlite3.connect(sys.argv[1])
db.execute("DELETE FROM providers WHERE app_type='gemini'")
def prov(i, name, key, cur):
    db.execute("INSERT INTO providers VALUES (?,?,?,?,?,?,?)", (i, "gemini", name, None, cur, 40, json.dumps({"env": {"GEMINI_API_KEY": key}})))
prov("me_a", "Gemini A", "VIEJA", 1)
prov("me_b", "Gemini B", "NUEVA", 0)
db.commit(); db.close()
'''
CASES.append(("env colon and backtick lines", [
    ("write", "seed.py", SEED), ("write", "minor_env.py", MINOR_ENV_SEED),
    sh_in(SEED_IN + ' && python3 minor_env.py "$HOME/.cc-switch/cc-switch.db"'),
    *put_in("env_colon.env", "GEMINI_API_KEY=VIEJA\nGEMINI_API_KEY: VIEJA\n", ".gemini/.env"),
    ["providers", "set-current", "me_b", "-a", "gemini"],
    sh_in('cp "$HOME/.gemini/.env" colon_out.env'),
    *put_in("env_bt.env", "GEMINI_API_KEY=`NUEVA`\n", ".gemini/.env"),
    ["providers", "set-current", "me_b", "-a", "gemini"],
    sh_in('cp "$HOME/.gemini/.env" backtick_out.env && if [ -e "$HOME/.gemini/.env.bak" ]; then echo bak > backtick_bak.txt; else echo none > backtick_bak.txt; fi'),
]))

CASES.append(("hermes missing final newline no copy", [
    ("write", "seed.py", SEED), sh_in(SEED_IN),
    *put_in("hermes.yaml", "model: hermes", ".hermes/config.yaml"),
    ["providers", "set-current", "h1", "-a", "hermes"],
    sh_in('cp "$HOME/.hermes/config.yaml" hermes_out.yaml && if [ -e "$HOME/.hermes/config.yaml.bak" ]; then echo bak > hermes_bak.txt; else echo none > hermes_bak.txt; fi'),
]))

def _checks_refuse_pythonpath():
    import os
    old = os.environ.get("PYTHONPATH")
    os.environ["PYTHONPATH"] = "x"
    try:
        for fn in (_toml_merge_safety_net, _blood_settings_list_scaling, _blood_concurrency_and_kill):
            try:
                fn()
            except AssertionError:
                continue
            raise AssertionError(fn.__name__ + " skipped with PYTHONPATH")
    finally:
        if old is None:
            os.environ.pop("PYTHONPATH", None)
        else:
            os.environ["PYTHONPATH"] = old

CASES.append(("checks refuse PYTHONPATH", [["--help"], ("call", _checks_refuse_pythonpath)]))
