"""Every command against parity/fake_firefly-iii.py."""
import atexit, json, pathlib, urllib.request
from _server import start
from _checks import answers_describe
from tmpdir import mkdtemp

PORT = start("fake_firefly-iii.py")
U = f"http://127.0.0.1:{PORT}"
SERIAL = True
ENV = {"FIREFLY_III_BASE_URL": U, "FIREFLY_III_PAT": "testtoken"}
both = lambda *a: [list(a), ["--json", *a]]

def ctl(path):
    return ("call", lambda: urllib.request.urlopen(U + path).read())
RESET = ctl("/_reset")

def fetch(name):
    code = "import urllib.request;open(" + repr(name) + ",'wb').write(urllib.request.urlopen(" + repr(U + "/_hits") + ").read())"
    return ("sh", "\"" + __import__('sys').executable + "\" -c " + __import__('shlex').quote(code))

ALL_COMMANDS = [
    ["accounts", "list"], ["accounts", "list", "--type", "asset", "--limit", "2", "--page", "3"],
    ["accounts", "list", "--type", "all"],
    ["accounts", "get", "--id", "7"],
    ["accounts", "create", "--name", "Caja ñ", "--type", "asset", "--currency-code", "EUR", "--opening-balance", "10.50",
     "--account-role", "defaultAsset", "--iban", "ES00", "--bic", "BIC", "--account-number", "123", "--notes", "nota"],
    ["accounts", "create", "--name", "x", "--type", "liability"],
    ["accounts", "update", "--id", "7", "--name", "Nuevo", "--opening-balance", "0", "--notes", "n"],
    ["accounts", "delete", "--id", "7", "--yes"],
    ["autocomplete", "accounts", "--query", "q", "--limit", "5", "--date", "2024-02-02", "--types", "asset,expense"],
    ["autocomplete", "bills", "--query", "q", "--limit", "5"],
    ["autocomplete", "budgets", "--query", "q"],
    ["autocomplete", "categories", "--query", "q"],
    ["autocomplete", "currencies", "--query", "q"],
    ["autocomplete", "piggy-banks", "--query", "q"],
    ["autocomplete", "tags", "--query", "q"],
    ["autocomplete", "transactions", "--query", "q"],
    ["autocomplete", "rule-groups", "--query", "q"],
    ["autocomplete", "rules", "--query", "q"],
    ["autocomplete", "recurring", "--query", "q"],
    ["autocomplete", "object-groups", "--query", "q"],
    ["autocomplete", "transaction-types", "--query", "q"],
    ["bills", "list", "--limit", "5", "--page", "2"],
    ["bills", "get", "--id", "3"],
    ["bills", "create", "--name", "Luz", "--amount-min", "1", "--amount-max", "2", "--currency-code", "EUR",
     "--frequency", "weekly", "--start-date", "2024-01-01", "--end-date", "2024-12-31", "--pay-date", "2024-01-02",
     "--payment-date", "2024-01-03", "--notes", "n"],
    ["bills", "update", "--id", "3", "--name", "Luz2", "--amount-min", "2", "--amount-max", "3",
     "--currency-code", "USD", "--frequency", "yearly", "--start-date", "2024-01-01", "--end-date", "2024-02-02",
     "--pay-date", "2024-02-03", "--payment-date", "2024-02-04", "--notes", "m", "--active", "false"],
    ["bills", "delete", "--id", "3", "--yes"],
    ["budgets", "list", "--limit", "5", "--page", "2"], ["budgets", "get", "--id", "4"],
    ["budgets", "create", "--name", "Comida", "--notes", "n"],
    ["budgets", "update", "--id", "4", "--name", "B2", "--notes", "m"],
    ["budgets", "delete", "--id", "4", "--yes"],
    ["budgets", "limits", "--budget-id", "4", "--start", "2024-01-01", "--end", "2024-01-31"],
    ["budgets", "limit-create", "--budget-id", "4", "--amount", "100", "--start", "2024-01-01", "--end", "2024-01-31", "--currency-code", "EUR"],
    ["budgets", "limit-update", "--id", "9", "--amount", "200"],
    ["budgets", "limit-delete", "--id", "9", "--yes"],
    ["categories", "list", "--limit", "5", "--page", "2"], ["categories", "get", "--id", "5"],
    ["categories", "create", "--name", "Gato ñ", "--notes", "n"],
    ["categories", "update", "--id", "5", "--name", "C2", "--notes", "m"],
    ["categories", "delete", "--id", "5", "--yes"],
    ["currencies", "list", "--limit", "5", "--page", "2"], ["currencies", "get", "--id", "6"],
    ["currencies", "create", "--code", "EUR", "--name", "Euro", "--symbol", "€", "--decimal-places", "0", "--enabled", "false"],
    ["currencies", "update", "--id", "6", "--name", "E2", "--symbol", "E", "--decimal-places", "3", "--enabled", "false"],
    ["currencies", "delete", "--id", "6", "--yes"],
    ["currencies", "exchange-rates", "--from", "EUR", "--to", "USD"],
    ["export", "accounts", "--type", "csv"],
    ["export", "transactions", "--start", "2024-01-01", "--end", "2024-01-31", "--accounts", "1,2", "--type", "csv"],
    ["export", "budgets"], ["export", "categories"],
    ["info", "about"], ["info", "status"],
    ["insights", "expense", "--start", "2024-01-01", "--end", "2024-01-31", "--group-by", "tag", "--accounts", "1,2"],
    ["insights", "expense", "--start", "2024-01-01", "--end", "2024-01-31", "--group-by", "bill"],
    ["insights", "income", "--start", "2024-01-01", "--end", "2024-01-31", "--group-by", "revenue", "--accounts", "3"],
    ["insights", "transfer", "--start", "2024-01-01", "--end", "2024-01-31", "--accounts", "1,2"],
    ["insights", "overview", "--start", "2024-01-01", "--end", "2024-01-31"],
    ["piggy-banks", "list", "--limit", "5", "--page", "2"], ["piggy-banks", "get", "--id", "8"],
    ["piggy-banks", "create", "--name", "Hucha", "--account-id", "7", "--target-amount", "100", "--start-date", "2024-01-01", "--notes", "n"],
    ["piggy-banks", "update", "--id", "8", "--name", "H2", "--target-amount", "200", "--start-date", "2024-01-01",
     "--end-date", "2024-12-31", "--notes", "m", "--active", "true"],
    ["piggy-banks", "delete", "--id", "8", "--yes"], ["piggy-banks", "events", "--id", "8"],
    ["piggy-banks", "add-money", "--id", "8", "--amount", "5.5", "--date", "2024-03-03", "--note", "n"],
    ["recurrences", "list", "--limit", "5", "--page", "2"], ["recurrences", "get", "--id", "9"],
    ["recurrences", "create", "--title", "Renta", "--type", "deposit", "--amount", "100", "--currency-code", "EUR",
     "--source-account", "7", "--destination-account", "8", "--frequency", "daily", "--start-date", "2024-01-01",
     "--end-date", "2024-12-31", "--description", "d", "--notes", "n", "--tags", "a, b ,c"],
    ["recurrences", "update", "--id", "9", "--title", "R2", "--type", "transfer", "--amount", "200",
     "--currency-code", "USD", "--source-account", "1", "--destination-account", "2", "--frequency", "yearly",
     "--start-date", "2024-02-01", "--end-date", "2024-03-01", "--description", "e", "--notes", "o", "--tags", "x,y"],
    ["recurrences", "delete", "--id", "9", "--yes"],
    ["rule-groups", "list", "--limit", "5", "--page", "2"], ["rule-groups", "get", "--id", "10"],
    ["rule-groups", "create", "--title", "G", "--description", "d", "--priority", "2"],
    ["rule-groups", "update", "--id", "10", "--title", "G2", "--description", "e", "--priority", "0", "--active", "false"],
    ["rule-groups", "delete", "--id", "10", "--yes"], ["rule-groups", "execute", "--id", "10"],
    ["rules", "list", "--limit", "5", "--page", "2"], ["rules", "get", "--id", "11"],
    ["rules", "create", "--title", "R", "--trigger", "description_contains", "--value", "luz", "--action", "set_category",
     "--action-value", "Luz", "--rule-group-id", "10", "--priority", "3", "--notes", "n"],
    ["rules", "update", "--id", "11", "--title", "R2", "--trigger", "from_account_is", "--value", "1", "--action", "add_tag",
     "--action-value", "x", "--rule-group-id", "2", "--priority", "0", "--notes", "m", "--active", "true"],
    ["rules", "update", "--id", "11", "--trigger", "only"],
    ["rules", "delete", "--id", "11", "--yes"], ["rules", "test", "--id", "11"],
    ["rules", "test", "--id", "11", "--data", '{"a": 1}'], ["rules", "execute", "--id", "11"],
    ["search", "transactions", "--query", "café ñ", "--limit", "5", "--page", "2"],
    ["summary", "default-set", "--start", "2024-01-01", "--end", "2024-01-31"],
    ["summary", "account-summary", "--start", "2024-01-01", "--end", "2024-01-31", "--accounts", "1,2"],
    ["summary", "available-budget", "--start", "2024-01-01", "--end", "2024-01-31"],
    ["summary", "bill-summary", "--start", "2024-01-01", "--end", "2024-01-31"],
    ["summary", "budget-summary", "--start", "2024-01-01", "--end", "2024-01-31"],
    ["summary", "category-summary", "--start", "2024-01-01", "--end", "2024-01-31"],
    ["summary", "tag-summary", "--start", "2024-01-01", "--end", "2024-01-31"],
    ["summary", "transfer-summary", "--start", "2024-01-01", "--end", "2024-01-31"],
    ["tags", "list", "--limit", "5", "--page", "2"], ["tags", "get", "--id", "uno"],
    ["tags", "create", "--tag", "t", "--description", "d", "--date", "2024-01-01"],
    ["tags", "update", "--id", "uno", "--tag", "t2", "--description", "e", "--date", "2024-01-02"],
    ["tags", "delete", "--id", "uno", "--yes"],
    ["transactions", "list", "--limit", "5", "--page", "2", "--start", "2024-01-01", "--end", "2024-01-31",
     "--type", "deposit", "--source-account", "1", "--destination-account", "2"],
    ["transactions", "get", "--id", "12"],
    ["transactions", "create", "--description", "Café ñ", "--amount", "9.99", "--source-account", "1",
     "--destination-account", "2", "--type", "transfer", "--date", "2024-04-04", "--category", "Comida",
     "--tags", "a, b ,c", "--budget", "B", "--notes", "n"],
    ["transactions", "update", "--id", "12", "--description", "D2", "--amount", "1", "--category", "C", "--tags", "x,y", "--notes", "m"],
    ["transactions", "delete", "--id", "12", "--yes"],
    ["webhooks", "list", "--limit", "5", "--page", "2"], ["webhooks", "get", "--id", "13"],
    ["webhooks", "create", "--title", "W", "--trigger", "create", "--url", "https://x", "--secret", "s",
     "--active", "false", "--events", "ANY", "--events", "TRANSACTION_STORE"],
    ["webhooks", "update", "--id", "13", "--title", "W2", "--trigger", "delete", "--url", "https://y", "--secret", "s2",
     "--active", "true", "--events", "JOURNAL_UPDATE"],
    ["webhooks", "delete", "--id", "13", "--yes"], ["webhooks", "trigger", "--id", "13"],
]

CASES = [
    ("accounts list", both("accounts", "list") + both("accounts", "list", "--type", "asset", "--limit", "2", "--page", "3")
        + both("accounts", "list", "--type", "all") + both("accounts", "list", "--type", "bogus")),
    ("missing config", [("env", {"FIREFLY_III_BASE_URL": "", "FIREFLY_III_PAT": ""}), *both("accounts", "list"),
        ("env", {"FIREFLY_III_BASE_URL": U, "FIREFLY_III_PAT": ""}), *both("accounts", "list"),
        ("env", {"FIREFLY_III_BASE_URL": "", "FIREFLY_III_PAT": "testtoken"}), *both("accounts", "list")]),
    ("every command", [step for a in ALL_COMMANDS for step in both(*a)]),
    ("delete requests seen", [RESET, *both("tags", "delete", "--id", "a/b..?%", "--yes"), fetch("hits.json")]),
]

ACCEPTED = {}

IO = {
    "plain": ["accounts", "list"], "json": ["--json", "accounts", "list"], "bad": ["nope"], "env": ENV,
}
