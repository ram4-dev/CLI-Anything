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
        sh_in(SEED_IN),
        ["providers", "set-current", "w1", "-a", "openclaw"], ["providers", "set-current", "h1", "-a", "hermes"],
        ["providers", "set-current", "g1", "-a", "gemini"], ["providers", "set-current", "x1", "-a", "codex"],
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
        sh_in(SEED_IN),
        ["providers", "set-current", "c1", "-a", "claude"], ["providers", "set-current", "o1", "-a", "opencode"],
        ["providers", "set-current", "g1", "-a", "gemini"],
        *put_in("settings2.json", '{"env": ["x"], "model": "keep"}', ".claude/settings.json"),
        ["providers", "set-current", "c1", "-a", "claude"],
        *put_in("opencode2.json", '{"provider": "bad", "keep": 1}', ".config/opencode/opencode.json"),
        ["providers", "set-current", "o1", "-a", "opencode"],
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
    for i, name in enumerate(names):
        pa, pc, po, pe = pl[i]; ba, bc, bo, be = bl[i]
        if pa != ba or bc != 1 or bo != "" or pe != "": return False
        if pc != 0 or not po.startswith("  Written live config to: ") or "Switched " not in po: return False
        msg = "Refusing to overwrite existing file " + paths[name] + ": it has different contents and would be lost"
        if be != _crash("RuntimeError", msg): return False
        if pf.get(paths[name]) != expected_new[name]: return False
        if bf.get(paths[name]) == expected_new[name]: return False
        if not bf.get(paths[name]): return False
    # OpenClaw, Hermes and Gemini settings are untouched; Codex auth too.
    if pf.get(paths["openclaw"]) != expected_new["openclaw"]: return False
    if bf.get(paths["openclaw"]) != '{"old": true}': return False
    if bf.get(paths["hermes"]) != 'old: true\n': return False
    if bf.get(paths["gemini"]) != '{"old": true}': return False
    if bf.get(paths["codex"]) != '{"old": true}': return False
    # The gemini .env and codex config.toml written before the refusal are the same on both sides.
    changed = set(paths.values())
    for key, val in pf.items():
        if key not in changed and bf.get(key) != val: return False
    for key in bf:
        if key not in changed and pf.get(key) != bf[key]: return False
    if pl[4][1:] != bl[4][1:] or pl[5][1:] != bl[5][1:]: return False
    return True

def odd_shapes_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 5 or len(bl) != 5: return False
    msgs = [
        "Refusing to overwrite <BOX>/home/.claude/settings.json: existing JSON is not an object and would be lost",
        "Refusing to overwrite <BOX>/home/.config/opencode/opencode.json: existing JSON is not an object and would be lost",
        "Refusing to overwrite existing file <BOX>/home/.gemini/settings.json: it has different contents and would be lost",
        "Refusing to overwrite <BOX>/home/.claude/settings.json: existing env is not an object and would be lost",
        "Refusing to overwrite <BOX>/home/.config/opencode/opencode.json: existing provider is not an object and would be lost",
    ]
    for i, msg in enumerate(msgs):
        pa, pc, po, pe = pl[i]; ba, bc, bo, be = bl[i]
        if pa != ba or pc != 0 or bc != 1 or bo != "" or pe != "": return False
        if not po.startswith("  Written live config to: ") or "Switched " not in po: return False
        if be != _crash("RuntimeError", msg): return False
    if bf.get("<BOX>/home/.claude/settings.json") != '{"env": ["x"], "model": "keep"}': return False
    if bf.get("<BOX>/home/.config/opencode/opencode.json") != '{"provider": "bad", "keep": 1}': return False
    if bf.get("<BOX>/home/.gemini/settings.json") != '[1, 2]': return False
    if pf.get("<BOX>/home/.claude/settings.json") != _json_body({"env": {"ANTHROPIC_TOKEN": "sk-1234567890abcdef", "MODEL": "claude", "SHORT_TOKEN": "abc"}, "model": "keep"}): return False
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
    "files: overwrite existing differs": ("Blood refuses to replace an existing live config whose contents differ and leaves it untouched", overwrite_differs_ok),
    "files: odd existing shapes": ("Blood refuses to drop existing JSON values that are not objects and leaves them untouched", odd_shapes_ok),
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
    if pl != bl or len(pl) != 4: return False
    env_key = "<BOX>/home/.gemini/.env"
    if pf.get(env_key) != "GEMINI_API_KEY=sk-gemini-1234567890abcdef\nKEEP_ME=1\n": return False
    if bf.get(env_key) != "# comment\nGEMINI_API_KEY=sk-gemini-1234567890abcdef\n\nexport NOT_A_KEY\nKEEP_ME=1\n": return False
    for key in set(pf) | set(bf):
        if key != env_key and pf.get(key) != bf.get(key): return False
    return True

ACCEPTED["set-current merges existing"] = ("Blood keeps comments, blank lines and unknown lines of an existing .env instead of rewriting it sorted", merges_existing_ok)
