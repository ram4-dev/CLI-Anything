"""Every cc-switch command, its errors and the live config files it writes, against SQLite databases of our own."""
import json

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
        ("write", "home/.claude/settings.json", json.dumps({"model":"keep","env":{"KEEP":"1","ANTHROPIC_TOKEN":"old"},"other":{"a":1}}, indent=2)),
        ("write", "home/.codex/config.toml", 'approval_policy = "never"\nmodel = "old"\n\n[model_providers.x]\nbase_url = "http://old"\nname = "old"\n\n[other]\nk = 1\n'),
        ("write", "home/.gemini/.env", "# comment\nGEMINI_API_KEY=old\nKEEP_ME=1\n"),
        ("write", "home/.config/opencode/opencode.json", json.dumps({"provider":{"other":{"x":1}},"theme":"dark"}, indent=2)),
        ["providers", "set-current", "c1", "-a", "claude"],
        ["providers", "set-current", "x1", "-a", "codex"],
        ["providers", "set-current", "g1", "-a", "gemini"],
        ["providers", "set-current", "o1", "-a", "opencode"],
    ]),
]
IO = {"plain": ["--help"], "json": ["--json", "--help"], "bad": ["nope"]}
