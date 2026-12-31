"""Every command against parity/fake_minimax.py; the MINIMAX_BASE_URL override always points at it."""
import atexit, errno, json, os, pathlib, shutil, sys
from tmpdir import mkdtemp
from _server import start
from _checks import interactive_not_ported, answers_describe

import shlex
def whome(rel, data):
    raw = data if isinstance(data, bytes) else data.encode()
    code = 'import os, sys, pathlib; p = pathlib.Path(os.environ["HOME"]) / sys.argv[1]; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(bytes.fromhex(sys.argv[2]))'
    return ("sh", f'"{sys.executable}" -c {shlex.quote(code)} {shlex.quote(rel)} {raw.hex()}')

PORT = start("fake_minimax.py")
PORT2 = start("fake_minimax.py")
BASE = f"http://127.0.0.1:{PORT}"
KEY = "sk-test-key-1234567890"
ENV = {"MINIMAX_BASE_URL": BASE, "MINIMAX_API_KEY": KEY}

def setenv(**k):
    return ("env", {**ENV, **k})

both = lambda *a: [list(a), ["--json", *a]]
def tts2(text, name, *extra):
    return [["tts", "-t", text, "-o", name + "-p.mp3", *extra], ["--json", "tts", "-t", text, "-o", name + "-j.mp3", *extra]]
ALL_ARGS = []
CONFIG_REL = ".config/cli-anything-minimax/config.json"
SESSION_REL = ".cli-anything-minimax/session.json"
CONFIG_FILE = "<BOX>/home/" + CONFIG_REL
SESSION_FILE = "<BOX>/home/" + SESSION_REL
CONFIG_OK = '{"api_key": "sk-keep", "default_model": "MiniMax-M3"}'
CONFIG_BAD = '{"api_key": "sk-keep", "default_model": "MiniMax-M3",}'
SESSION_OK = '{"messages": [{"role": "user", "content": "keep"}], "history": ["h1"]}'
SESSION_BAD = '{"messages": [{"role": "user", "content": "keep"}], "history": ["h1"],}'

def tts_existing_output(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 1 or len(bl) != 1:
        return False
    (pa, pc, po, pe), (ba, bc, bo, be) = pl[0], bl[0]
    audio_head = "<binary b'\\x00\\x01\\xfe\\xff'>"
    want_po = "\u2713 Audio saved to out.mp3 (12 bytes)\noutput_file: out.mp3\nsize_bytes: 12\nmodel: speech-2.8-hd\nvoice: English_Graceful_Lady\n"
    return pa == ba == ["tts", "-t", "hola", "-o", "out.mp3"] and pc == 0 and bc == 1 \
        and po == want_po and pe == "" \
        and bo == "" and be == "Error: Output file already exists: out.mp3\n" \
        and pf.get("<WORK>/out.mp3") == audio_head and bf.get("<WORK>/out.mp3") == "old"

def tts_existing_output_json(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 1 or len(bl) != 1:
        return False
    (pa, pc, po, pe), (ba, bc, bo, be) = pl[0], bl[0]
    audio_head = "<binary b'\\x00\\x01\\xfe\\xff'>"
    want_po = '{\n  "output_file": "out.mp3",\n  "size_bytes": 12,\n  "model": "speech-2.8-hd",\n  "voice": "English_Graceful_Lady"\n}\n'
    return pa == ba == ["--json", "tts", "-t", "hola", "-o", "out.mp3"] and pc == 0 and bc == 1 \
        and po == want_po and pe == "" and be == "" and bo == '{"error": "Output file already exists: out.mp3", "type": "RuntimeError"}\n' \
        and pf.get("<WORK>/out.mp3") == audio_head and bf.get("<WORK>/out.mp3") == "old"

def tts_symlink_output(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 1 or len(bl) != 1:
        return False
    (pa, pc, po, pe), (ba, bc, bo, be) = pl[0], bl[0]
    audio_head = "<binary b'\\x00\\x01\\xfe\\xff'>"
    want_po = "\u2713 Audio saved to link.mp3 (12 bytes)\noutput_file: link.mp3\nsize_bytes: 12\nmodel: speech-2.8-hd\nvoice: English_Graceful_Lady\n"
    return pa == ba == ["tts", "-t", "hola", "-o", "link.mp3"] and pc == 0 and bc == 1 \
        and po == want_po and pe == "" and be == "Error: Output file already exists: link.mp3\n" and bo == "" \
        and pf.get("<WORK>/victim.txt") == audio_head and bf.get("<WORK>/victim.txt") == "victim" \
        and pf.get("<WORK>/link.mp3") == bf.get("<WORK>/link.mp3") == "-> victim.txt"

def tts_dangling_symlink(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 1 or len(bl) != 1:
        return False
    (pa, pc, po, pe), (ba, bc, bo, be) = pl[0], bl[0]
    audio_head = "<binary b'\\x00\\x01\\xfe\\xff'>"
    want_po = "\u2713 Audio saved to dangling.mp3 (12 bytes)\noutput_file: dangling.mp3\nsize_bytes: 12\nmodel: speech-2.8-hd\nvoice: English_Graceful_Lady\n"
    return pa == ba == ["tts", "-t", "hola", "-o", "dangling.mp3"] and pc == 0 and bc == 1 \
        and po == want_po and pe == "" and be == "Error: Output file already exists: dangling.mp3\n" and bo == "" \
        and pf.get("<WORK>/missing.mp3") == audio_head and "<WORK>/missing.mp3" not in bf \
        and pf.get("<WORK>/dangling.mp3") == bf.get("<WORK>/dangling.mp3") == "-> missing.mp3"

def tts_readonly_output(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 1 or len(bl) != 1:
        return False
    (pa, pc, po, pe), (ba, bc, bo, be) = pl[0], bl[0]
    return pa == ba == ["tts", "-t", "hola", "-o", "ro.mp3"] and pc == 1 and bc == 1 \
        and po == bo == "" and pe == "CRASH PermissionError: [Errno 13] Permission denied: 'ro.mp3'\n" \
        and be == "Error: Output file already exists: ro.mp3\n" \
        and pf.get("<WORK>/ro.mp3") == bf.get("<WORK>/ro.mp3") == "ro"

def api_key_not_utf8(python, blood):
    """A non-UTF-8 MINIMAX_API_KEY is refused before the request; the message differs."""
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or pf != bf:
        return False
    want_py = "Error: 'latin-1' codec can't encode character '\\udcff' in position 10: ordinal not in range(256)\n"
    want_bl = "Error: MINIMAX_API_KEY is not valid UTF-8\n"
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa != ba or pc != 1 or bc != 1:
            return False
        if "--json" in pa:
            if pe != "" or be != "":
                return False
            try:
                pj, bj = json.loads(po), json.loads(bo)
            except ValueError:
                return False
            err = "'latin-1' codec can't encode character '\\udcff' in position 10: ordinal not in range(256)"
            if pj != {"error": err, "type": "UnicodeEncodeError"} or bj != {"error": "MINIMAX_API_KEY is not valid UTF-8", "type": "RuntimeError"}:
                return False
            if po != json.dumps(pj) + "\n" or bo != json.dumps(bj) + "\n":
                return False
        else:
            if po != "" or bo != "" or pe != want_py or be != want_bl:
                return False
    return True

def config_api_key_masked(python, blood):
    """Blood shows exactly what Python prints with the visible part of the API key replaced by ***."""
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or pf != bf:
        return False
    displays = ("sk-una-cla...", "sk-corta")
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa != ba or pc != bc or pc != 0:
            return False
        for ch in ("sk-corta", "sk-una-cla", "sk-una-clave"):
            if ch in bo or ch in be:
                return False
        want_out, want_err = po, pe
        for disp in displays:
            want_out = want_out.replace(disp, "***")
            want_err = want_err.replace(disp, "***")
        if bo != want_out or be != want_err:
            return False
    return True

def file_json_error(noun, path, line, col, ch):
    return f"Invalid JSON in {noun} file {path}: Expecting property name enclosed in double quotes: line {line} column {col} (char {ch})"

def config_error(path):
    return f"Cannot read config file {path}: [Errno 13] Permission denied: '{path}'"

def session_error(path):
    return f"Cannot read session file {path}: [Errno 13] Permission denied: '{path}'"

def config_fail_log(msg):
    return ("", f"CRASH RuntimeError: {msg}\n", 1)

def session_fail_log(args, msg):
    if "--json" in args:
        return (json.dumps({"error": msg, "type": "RuntimeError"}) + "\n", "", 1)
    return ("", f"Error: {msg}\n", 1)

def config_damaged_file(python, blood):
    (pl, pf), (bl, bf) = python, blood
    msg = file_json_error("config", CONFIG_FILE, 1, 54, 53)
    want_py = [
        (["config", "get"], 0, "No configuration set\n", ""),
        (["config", "set", "default_model", "MiniMax-M2.7"], 0,
         "\u2713 Set default_model = MiniMax-M2.7\nkey: default_model\nvalue: MiniMax-M2.7\n", ""),
        (["config", "delete", "api_key"], 0, "api_key not found in config\nerror: api_key not found\n", ""),
        (["--json", "config", "get"], 0, '{\n  "default_model": "MiniMax-M2.7"\n}\n', ""),
    ]
    if len(pl) != len(bl) or len(pl) != len(want_py):
        return False
    for (pa, pc, po, pe), exp in zip(pl, want_py):
        if (pa, pc, po, pe) != exp:
            return False
    for (ba, bc, bo, be), exp in zip(bl, want_py):
        args = exp[0]
        out, err, code = config_fail_log(msg)
        if (ba, bc, bo, be) != (args, code, out, err):
            return False
    if bf.get("<BOX>/home/" + CONFIG_REL) != CONFIG_BAD:
        return False
    if pf.get("<BOX>/home/" + CONFIG_REL) != '{\n  "default_model": "MiniMax-M2.7"\n}':
        return False
    return True

def config_protected_file(python, blood):
    (pl, pf), (bl, bf) = python, blood
    msg = config_error(CONFIG_FILE)
    want_py = [
        (["config", "get"], 0, "No configuration set\n", ""),
        (["config", "set", "default_model", "x"], 1, "", "CRASH PermissionError: [Errno 13] Permission denied: '" + CONFIG_FILE + "'\n"),
        (["config", "delete", "api_key"], 0, "api_key not found in config\nerror: api_key not found\n", ""),
        (["--json", "config", "get"], 0, "{}\n", ""),
    ]
    if len(pl) != len(bl) or len(pl) != len(want_py):
        return False
    for (pa, pc, po, pe), exp in zip(pl, want_py):
        if (pa, pc, po, pe) != exp:
            return False
    for (ba, bc, bo, be), exp in zip(bl, want_py):
        out, err, code = config_fail_log(msg)
        if (ba, bc, bo, be) != (exp[0], code, out, err):
            return False
    return pf.get("<BOX>/home/" + CONFIG_REL) == bf.get("<BOX>/home/" + CONFIG_REL) == CONFIG_OK

def config_writeonly_file(python, blood):
    (pl, pf), (bl, bf) = python, blood
    msg = config_error(CONFIG_FILE)
    want_py = [
        (["config", "get"], 0, "No configuration set\n", ""),
        (["config", "set", "default_model", "MiniMax-M2.7"], 0,
         "\u2713 Set default_model = MiniMax-M2.7\nkey: default_model\nvalue: MiniMax-M2.7\n", ""),
        (["--json", "config", "get"], 0, '{\n  "default_model": "MiniMax-M2.7"\n}\n', ""),
    ]
    if len(pl) != len(bl) or len(pl) != len(want_py):
        return False
    for (pa, pc, po, pe), exp in zip(pl, want_py):
        if (pa, pc, po, pe) != exp:
            return False
    for (ba, bc, bo, be), exp in zip(bl, want_py):
        out, err, code = config_fail_log(msg)
        if (ba, bc, bo, be) != (exp[0], code, out, err):
            return False
    if bf.get("<BOX>/home/" + CONFIG_REL) != CONFIG_OK:
        return False
    if pf.get("<BOX>/home/" + CONFIG_REL) != '{\n  "default_model": "MiniMax-M2.7"\n}':
        return False
    return True

def session_damaged_file(python, blood):
    (pl, pf), (bl, bf) = python, blood
    msg = file_json_error("session", SESSION_FILE, 1, 71, 70)
    want_py = [
        (["session", "status"], 0,
         "Session status\nmessage_count: 0\nhistory_count: 0\nmodified: False\nsession_file: " + SESSION_FILE + "\n", ""),
        (["session", "history"], 0, "History (0 entries)\n[]\n", ""),
        (["session", "clear"], 0, "Session cleared\ncleared: True\n", ""),
    ]
    if len(pl) != len(bl) or len(pl) != len(want_py):
        return False
    for (pa, pc, po, pe), exp in zip(pl, want_py):
        if (pa, pc, po, pe) != exp:
            return False
    for (ba, bc, bo, be), exp in zip(bl, want_py):
        out, err, code = session_fail_log(exp[0], msg)
        if (ba, bc, bo, be) != (exp[0], code, out, err):
            return False
    if bf.get("<BOX>/home/" + SESSION_REL) != SESSION_BAD:
        return False
    if pf.get("<BOX>/home/" + SESSION_REL) != '{\n  "messages": [],\n  "history": []\n}':
        return False
    return True

def session_damaged_request(python, blood):
    (pl, pf), (bl, bf) = python, blood
    msg = file_json_error("session", SESSION_FILE, 1, 71, 70)
    py_chat = "\u2713 Response from MiniMax-M3\ncontent: Hola \u00f1 \U0001f5fa\ufe0f\nusage:\n  prompt_tokens: 3\n  completion_tokens: 4\n  total_tokens: 7\n"
    py_stream = '{\n  "content": "Hola \\u00f1 \\u001b[31mrojo\\u001b[0m\\ud83d\\uddfa\\ufe0f fin"\n}\n'
    want_py = [
        (["chat", "-p", "notify:<WORK>/chat-sent"], 0, py_chat, ""),
        (["--json", "stream", "-p", "notify:<WORK>/stream-sent"], 0, py_stream, ""),
    ]
    if len(pl) != len(bl) or len(pl) != len(want_py):
        return False
    for (pa, pc, po, pe), exp in zip(pl, want_py):
        if (pa, pc, po, pe) != exp:
            return False
    for (ba, bc, bo, be), exp in zip(bl, want_py):
        out, err, code = session_fail_log(exp[0], msg)
        if (ba, bc, bo, be) != (exp[0], code, out, err):
            return False
    if pf.get("<WORK>/chat-sent") != "request" or pf.get("<WORK>/stream-sent") != "request":
        return False
    if "<WORK>/chat-sent" in bf or "<WORK>/stream-sent" in bf:
        return False
    if bf.get("<BOX>/home/" + SESSION_REL) != SESSION_BAD:
        return False
    want_session = ('{\n'
        '  "messages": [\n'
        '    {\n'
        '      "role": "user",\n'
        '      "content": "notify:<WORK>/chat-sent"\n'
        '    },\n'
        '    {\n'
        '      "role": "assistant",\n'
        '      "content": "Hola \\u00f1 \\ud83d\\uddfa\\ufe0f"\n'
        '    },\n'
        '    {\n'
        '      "role": "user",\n'
        '      "content": "notify:<WORK>/stream-sent"\n'
        '    },\n'
        '    {\n'
        '      "role": "assistant",\n'
        '      "content": "Hola \\u00f1 \\u001b[31mrojo\\u001b[0m\\ud83d\\uddfa\\ufe0f fin"\n'
        '    }\n'
        '  ],\n'
        '  "history": []\n'
        '}')
    return pf.get("<BOX>/home/" + SESSION_REL) == want_session

def session_protected_file(python, blood):
    (pl, pf), (bl, bf) = python, blood
    msg = session_error(SESSION_FILE)
    want_py = [
        (["session", "status"], 0,
         "Session status\nmessage_count: 0\nhistory_count: 0\nmodified: False\nsession_file: " + SESSION_FILE + "\n", ""),
        (["session", "history"], 0, "History (0 entries)\n[]\n", ""),
        (["session", "clear"], 1, "", "CRASH PermissionError: [Errno 13] Permission denied: '" + SESSION_FILE + "'\n"),
        (["chat", "-p", "notify:<WORK>/chat-sent"], 1, "", "CRASH PermissionError: [Errno 13] Permission denied: '" + SESSION_FILE + "'\n"),
        (["--json", "stream", "-p", "notify:<WORK>/stream-sent"], 1, "", "CRASH PermissionError: [Errno 13] Permission denied: '" + SESSION_FILE + "'\n"),
    ]
    if len(pl) != len(bl) or len(pl) != len(want_py):
        return False
    for (pa, pc, po, pe), exp in zip(pl, want_py):
        if (pa, pc, po, pe) != exp:
            return False
    for (ba, bc, bo, be), exp in zip(bl, want_py):
        out, err, code = session_fail_log(exp[0], msg)
        if (ba, bc, bo, be) != (exp[0], code, out, err):
            return False
    if pf.get("<WORK>/chat-sent") != "request" or pf.get("<WORK>/stream-sent") != "request":
        return False
    if "<WORK>/chat-sent" in bf or "<WORK>/stream-sent" in bf:
        return False
    return pf.get("<BOX>/home/" + SESSION_REL) == bf.get("<BOX>/home/" + SESSION_REL) == SESSION_OK

def session_writeonly_file(python, blood):
    return session_protected_file(python, blood)

def stream_invalid_utf8(python, blood):
    """Python decodes each streamed line strictly and fails; net.stream_lines decodes with U+FFFD and Blood finishes."""
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or len(pl) != 6 or set(pf) != set(bf):
        return False
    for i in range(4):
        if pl[i] != bl[i]:
            return False
    want_err = "Error: 'utf-8' codec can't decode byte 0xe9 in position 42: invalid continuation byte\n"
    (pa, pc, po, pe), (ba, bc, bo, be) = pl[4], bl[4]
    if pa != ba or pa != ["stream", "-p", "bad-utf8"] or (pc, po, pe) != (1, "", want_err):
        return False
    if (bc, bo, be) != (0, "caf\ufffd\n\u2713 Stream completed\ncontent: caf\ufffd\n", ""):
        return False
    (pa, pc, po, pe), (ba, bc, bo, be) = pl[5], bl[5]
    if pa != ba or pa != ["--json", "stream", "-p", "bad-utf8"] or (pc, pe) != (1, ""):
        return False
    try:
        pj = json.loads(po)
        bj = json.loads(bo)
    except ValueError:
        return False
    if pj != {"error": "'utf-8' codec can't decode byte 0xe9 in position 42: invalid continuation byte", "type": "UnicodeDecodeError"}:
        return False
    if bj != {"content": "caf\ufffd"} or bc != 0 or be != "":
        return False
    for k in pf:
        if k != "<BOX>/home/.cli-anything-minimax/session.json" and pf[k] != bf[k]:
            return False
    try:
        pm = json.loads(pf["<BOX>/home/.cli-anything-minimax/session.json"])["messages"]
        bm = json.loads(bf["<BOX>/home/.cli-anything-minimax/session.json"])["messages"]
    except (KeyError, ValueError):
        return False
    extra = [{"role": "user", "content": "bad-utf8"}, {"role": "assistant", "content": "caf\ufffd"}] * 2
    return bm[:len(pm)] == pm and bm[len(pm):] == extra

def _json_error(msg):
    return json.dumps({"error": msg, "type": "RuntimeError"}) + "\n"

def only_request_detail(python, blood):
    """The connection error detail from requests and from Blood differ; each side's whole output is pinned."""
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or pf != bf:
        return False
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa != ba or pc != bc or pc != 1 or "sk-secreto" in po + pe + bo + be:
            return False
        is_stream = "stream" in pa
        prefix = "MiniMax streaming error: " if is_stream else "MiniMax TTS error: "
        path = "/chat/completions" if is_stream else "/v1/t2a_v2"
        py_detail = ("HTTPConnectionPool(host='127.0.0.1', port=1): Max retries exceeded with url: "
                     + path + " (Caused by NewConnectionError(\"HTTPConnection(host='127.0.0.1', port=1): "
                     f"Failed to establish a new connection: [Errno {errno.ECONNREFUSED}] Connection refused\"))")
        py_msg, bl_msg = prefix + py_detail, prefix + "Connection refused"
        if "--json" in pa:
            if (po, pe, bo, be) != (_json_error(py_msg), "", _json_error(bl_msg), ""):
                return False
        else:
            if (po, pe, bo, be) != ("", "Error: " + py_msg + "\n", "", "Error: " + bl_msg + "\n"):
                return False
    return True

def int_range_message(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 1 or len(bl) != 1 or pf != bf:
        return False
    (pa, pc, po, pe), (ba, bc, bo, be) = pl[0], bl[0]
    return pa == ba == ["tts", "-t", "x", "--pitch", "1.5"] and pc == bc == 2 and po == bo == "" and pe.endswith("'1.5' is not a valid integer range.\n") and be == pe.replace("integer range.", "integer.")

HOME_MSG = "HOME is not set, empty or not valid UTF-8; cannot locate the MiniMax config and session files"

def _home_fail_log(args):
    if "config" in args:
        return ("", f"CRASH RuntimeError: {HOME_MSG}\n", 1)
    if "--json" in args:
        return (json.dumps({"error": HOME_MSG, "type": "RuntimeError"}) + "\n", "", 1)
    return ("", f"Error: {HOME_MSG}\n", 1)

def _home_case_empty(python, blood):
    (pl, pf), (bl, bf) = python, blood
    stream_err = f"Error: MiniMax streaming error: 500 Server Error: Internal Server Error for url: {BASE}/chat/completions\n"
    want_py = [
        (["config", "path"], 0, "Config file: /.config/cli-anything-minimax/config.json\npath: /.config/cli-anything-minimax/config.json\n", ""),
        (["--json", "config", "path"], 0, '{\n  "path": "/.config/cli-anything-minimax/config.json"\n}\n', ""),
        (["session", "status"], 0, "Session status\nmessage_count: 0\nhistory_count: 0\nmodified: False\nsession_file: /.cli-anything-minimax/session.json\n", ""),
        (["--json", "session", "status"], 0, '{\n  "message_count": 0,\n  "history_count": 0,\n  "modified": false,\n  "session_file": "/.cli-anything-minimax/session.json"\n}\n', ""),
        (["chat", "-p", "notify-error:<WORK>/chat-sent"], 1, "", "Error: MiniMax API error: falla\n"),
        (["stream", "-p", "notify-error:<WORK>/stream-sent"], 1, "", stream_err),
    ]
    if len(pl) != len(bl) or len(pl) != len(want_py):
        return False
    for (pa, pc, po, pe), exp in zip(pl, want_py):
        if (pa, pc, po, pe) != exp:
            return False
    for (ba, bc, bo, be), exp in zip(bl, want_py):
        out, err, code = _home_fail_log(exp[0])
        if (ba, bc, bo, be) != (exp[0], code, out, err):
            return False
    return pf == {"<WORK>/chat-sent": "request", "<WORK>/stream-sent": "request"} and bf == {}

def _home_case_not_utf8(python, blood):
    (pl, pf), (bl, bf) = python, blood
    stream_err = f"Error: MiniMax streaming error: 500 Server Error: Internal Server Error for url: {BASE}/chat/completions\n"
    want_py = [
        (["config", "path"], 1, "", "CRASH UnicodeEncodeError: 'utf-8' codec can't encode character '\\udce9' in position 16: surrogates not allowed\n"),
        (["--json", "config", "path"], 0, '{\n  "path": "caf\\udce9/.config/cli-anything-minimax/config.json"\n}\n', ""),
        (["session", "status"], 1, "Session status\nmessage_count: 0\nhistory_count: 0\nmodified: False\n",
         "Error: 'utf-8' codec can't encode character '\\udce9' in position 17: surrogates not allowed\n"),
        (["--json", "session", "status"], 0, '{\n  "message_count": 0,\n  "history_count": 0,\n  "modified": false,\n  "session_file": "caf\\udce9/.cli-anything-minimax/session.json"\n}\n', ""),
        (["chat", "-p", "notify-error:<WORK>/chat-sent"], 1, "", "Error: MiniMax API error: falla\n"),
        (["stream", "-p", "notify-error:<WORK>/stream-sent"], 1, "", stream_err),
    ]
    if len(pl) != len(bl) or len(pl) != len(want_py):
        return False
    for (pa, pc, po, pe), exp in zip(pl, want_py):
        if (pa, pc, po, pe) != exp:
            return False
    for (ba, bc, bo, be), exp in zip(bl, want_py):
        out, err, code = _home_fail_log(exp[0])
        if (ba, bc, bo, be) != (exp[0], code, out, err):
            return False
    return pf == {"<WORK>/chat-sent": "request", "<WORK>/stream-sent": "request"} and bf == {}

def home_empty(python, blood):
    return _home_case_empty(python, blood)

def home_not_utf8(python, blood):
    return _home_case_not_utf8(python, blood)

KEY_ERR = "API key must be ASCII and contain no line breaks"

def _key_fail_log(args):
    if "--json" in args:
        return (json.dumps({"error": KEY_ERR, "type": "RuntimeError"}) + "\n", "", 1)
    return ("", f"Error: {KEY_ERR}\n", 1)

def api_key_non_ascii(python, blood):
    (pl, pf), (bl, bf) = python, blood
    stream_url = f"{BASE}/chat/completions"
    tts_url = f"{BASE}/v1/t2a_v2"
    want_py = [
        (["chat", "-p", "notify-error:<WORK>/n-chat"], 1, "", "Error: MiniMax API error: falla\n"),
        (["--json", "stream", "-p", "notify-error:<WORK>/n-stream"], 1,
         _json_error(f"MiniMax streaming error: 500 Server Error: Internal Server Error for url: {stream_url}"), ""),
        (["tts", "-t", "notify-error:<WORK>/n-tts", "-o", "n.mp3"], 1, "",
         f"Error: MiniMax TTS error: 500 Server Error: Internal Server Error for url: {tts_url}\n"),
        (["chat", "-p", "notify-error:<WORK>/e-chat"], 1, "",
         "Error: 'latin-1' codec can't encode character '\\u20ac' in position 10: ordinal not in range(256)\n"),
        (["chat", "-p", "notify-error:<WORK>/z-chat"], 1, "",
         "Error: 'latin-1' codec can't encode character '\\u200b' in position 10: ordinal not in range(256)\n"),
        (["chat", "-p", "notify-error:<WORK>/c-chat"], 1, "", "Error: MiniMax API error: falla\n"),
    ]
    if len(pl) != len(bl) or len(pl) != len(want_py):
        return False
    for (pa, pc, po, pe), exp in zip(pl, want_py):
        if (pa, pc, po, pe) != exp:
            return False
    for (ba, bc, bo, be), exp in zip(bl, want_py):
        out, err, code = _key_fail_log(exp[0])
        if (ba, bc, bo, be) != (exp[0], code, out, err):
            return False
        if "sk-" in bo or "sk-" in be:
            return False
    want_pf = {
        "<WORK>/n-chat": "request", "<WORK>/n-stream": "request", "<WORK>/n-tts": "request",
        "<WORK>/c-chat": "request",
        "<BOX>/home/" + CONFIG_REL: '{"api_key": "sk-\u00f1"}',
    }
    want_bf = {"<BOX>/home/" + CONFIG_REL: '{"api_key": "sk-\u00f1"}'}
    return pf == want_pf and bf == want_bf

def api_key_newline(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or len(pl) != 4 or pf != bf or pf != {}:
        return False
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa != ba or pc != 1:
            return False
        out, err, code = _key_fail_log(pa)
        if (bc, bo, be) != (code, out, err):
            return False
        if "sk-a" in bo or "sk-a" in be:
            return False
    return True

def tts_output_not_utf8(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if sys.platform == "darwin":
        # macOS refuses a filename that is not UTF-8 with EILSEQ before writing it; Python requests the audio first
        # in the plain command, and refuses before any request in the --json one.
        want_py = [
            (["tts", "-t", "notify:<WORK>/sent-p", "-o", "f\udce9-p.mp3"], 1, "",
             "CRASH OSError: [Errno 92] Illegal byte sequence: 'f\\udce9-p.mp3'\n"),
            (["--json", "tts", "-t", "notify:<WORK>/sent-j", "-o", "f\udce9-j.mp3"], 1, "",
             "CRASH OSError: [Errno 92] Illegal byte sequence: 'f\\udce9-j.mp3'\n"),
        ]
    else:
        want_py = [
            (["tts", "-t", "notify:<WORK>/sent-p", "-o", "f\udce9-p.mp3"], 1, "",
             "Error: 'utf-8' codec can't encode character '\\udce9' in position 18: surrogates not allowed\n"),
            (["--json", "tts", "-t", "notify:<WORK>/sent-j", "-o", "f\udce9-j.mp3"], 0,
             '{\n  "output_file": "f\\udce9-j.mp3",\n  "size_bytes": 12,\n  "model": "speech-2.8-hd",\n  "voice": "English_Graceful_Lady"\n}\n', ""),
        ]
    if len(pl) != len(bl) or len(pl) != len(want_py):
        return False
    for (pa, pc, po, pe), exp in zip(pl, want_py):
        if (pa, pc, po, pe) != exp:
            return False
    for (ba, bc, bo, be), exp in zip(bl, want_py):
        out, err, code = ("", "Error: Output path is not valid UTF-8\n", 1)
        if "--json" in exp[0]:
            out, err, code = json.dumps({"error": "Output path is not valid UTF-8", "type": "RuntimeError"}) + "\n", "", 1
        if (ba, bc, bo, be) != (exp[0], code, out, err):
            return False
    if sys.platform == "darwin":
        want_pf = {"<WORK>/sent-p": "request", "<WORK>/sent-j": "request"}
    else:
        audio_head = "<binary b'\\x00\\x01\\xfe\\xff'>"
        want_pf = {
            "<WORK>/f\udce9-p.mp3": audio_head,
            "<WORK>/f\udce9-j.mp3": audio_head,
            "<WORK>/sent-p": "request",
            "<WORK>/sent-j": "request",
        }
    return pf == want_pf and bf == {}

def interactive_crash_allowed(pc, po, pe, banner, platform=None):
    """Python's prompt_toolkit REPL on macOS crashes with EINVAL at EOF instead of printing Goodbye!."""
    if platform is None: platform = sys.platform
    return platform == "darwin" and pc == 1 and pe == "CRASH OSError: [Errno 22] Invalid argument\n" and po.startswith(banner) and "Goodbye!" not in po

def interactive_exact(python, blood):
    """The not-ported REPL difference, with each side's exact output pinned."""
    if not interactive_not_ported("cli-anything-minimax")(python, blood):
        return False
    (pl, pf), (bl, bf) = python, blood
    if pf != bf or len(pl) != len(bl) or len(pl) != 2:
        return False
    banner = ("\u256d" + "\u2500" * 54 + "\u256e\n"
        "\u2502 \u25c6  cli-anything \u00b7 Minimax                            \u2502\n"
        "\u2502    v1.0.0                                            \u2502\n"
        "\u2502                                                      \u2502\n"
        "\u2502    Type help for commands, quit to exit              \u2502\n"
        "\u2570" + "\u2500" * 54 + "\u256f\n\n")
    linux_out = banner + "  \x1b[38;5;80m\u25b8\x1b[0m Goodbye!\n\n"
    linux_err = "Warning: Input is not a terminal (fd=0).\n"
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa == []:
            if bc != 2 or bo != "" or be != "Error: interactive mode is not available in this build. Run 'cli-anything-minimax --help' for the commands.\n":
                return False
            if pc == 0:
                if (po, pe) != (linux_out, linux_err):
                    return False
            elif pc == 1:
                if not interactive_crash_allowed(pc, po, pe, banner):
                    return False
            else:
                return False
        elif pa == ["repl"]:
            py_ok = (pc, po, pe) == (0, linux_out, linux_err) or interactive_crash_allowed(pc, po, pe, banner)
            if not py_ok:
                return False
            if (bc, bo, be) != (2, "", "Usage: cli-anything-minimax [OPTIONS] COMMAND [ARGS]...\nTry 'cli-anything-minimax --help' for help.\n\nError: No such command 'repl'.\n"):
                return False
        else:
            return False
    return True

DESCRIBE_SHA = "c259466a2169072afbbd6d7ce07ac82e90438ce8bea6c9329f65514651a15cc0"

def describe_exact(python, blood):
    """--describe: Python's exact refusal and Blood's exact deterministic description."""
    commands = [
        "chat", "config delete", "config get", "config path", "config set", "models",
        "session clear", "session history", "session status", "stream", "test", "tts", "voices",
    ]
    if not answers_describe("cli-anything-minimax", commands)(python, blood):
        return False
    (pl, pf), (bl, bf) = python, blood
    if pf != bf or len(pl) != 1 or len(bl) != 1:
        return False
    (pa, pc, po, pe), (ba, bc, bo, be) = pl[0], bl[0]
    if pa != ba or pa != ["--describe"]:
        return False
    if (pc, po, pe) != (2, "", "Usage: cli-anything-minimax [OPTIONS] COMMAND [ARGS]...\nTry 'cli-anything-minimax --help' for help.\n\nError: No such option: --describe\n"):
        return False
    import hashlib
    return bc == 0 and be == "" and hashlib.sha256(bo.encode()).hexdigest() == DESCRIBE_SHA

CASES = [
    ("help everywhere", [["--help"], ["chat", "--help"], ["stream", "--help"], ["tts", "--help"],
        ["config", "--help"], ["config", "set", "--help"], ["config", "get", "--help"], ["config", "delete", "--help"],
        ["config", "path", "--help"], ["session", "--help"], ["session", "status", "--help"],
        ["session", "history", "--help"], ["session", "clear", "--help"], ["models", "--help"], ["voices", "--help"],
        ["test", "--help"], ["--json", "--help"], ["--help", "--json"]]),
    ("usage errors", [["nope"], ["chat"], ["chat", "-p"], ["tts"], ["tts", "-t", "x", "--speed", "0.4"],
        ["tts", "-t", "x", "--speed", "2.1"], ["tts", "-t", "x", "--vol", "-0.1"], ["tts", "-t", "x", "--pitch", "13"],
        ["tts", "-t", "x", "--sample-rate", "123"],
        ["tts", "-t", "x", "--bitrate", "123"], ["tts", "-t", "x", "--format", "wav"], ["tts", "-t", "x", "--channel", "3"],
        ["chat", "-p", "x", "--temperature", "hot"], ["chat", "-p", "x", "--max-tokens", "1.5"],
        ["--api-key"], ["-x"], ["config"], ["config", "set", "bad", "v"], ["config", "set", "api_key"],
        ["config", "delete"], ["session", "nope"], ["--json=1", "models"], ["chat", "-p", "x", "--model"]]),
    ("catalogues", both("models") + both("models", "--tts") + both("voices") + [["models", "extra"]]),
    ("chat", [setenv(), *both("chat", "-p", "hola"), *both("chat", "-p", "hola", "--model", "MiniMax-M2.7"),
        *both("--model", "RAIZ", "chat", "-p", "echo"), *both("--model", "RAIZ", "chat", "-p", "echo", "--model", "CMD"),
        *both("chat", "-p", "echo", "--temperature", "0.25", "--max-tokens", "9", "--model", "echomodel"),
        *both("chat", "-p", "echo", "--temperature", "1"), *both("chat", "-p", "echo", "--max-tokens", "-3"),
        *both("--api-key", "sk-otra-clave", "chat", "-p", "echo"), *both("chat", "-p", "echo", "--model", "")]),
    ("chat shapes", [setenv(), *[step for p in ["usage-empty", "usage-null", "no-choices", "choices-null", "choices-empty",
        "msg-missing", "content-num", "content-dict", "content-multiline", "result-list"] for step in both("chat", "-p", p)]]),
    ("chat errors", [setenv(), *[step for p in ["bad-json", "bad-json-long", "status-404", "status-500", "status-204"]
        for step in both("chat", "-p", p)]]),
    ("session work", [setenv(), ["chat", "-p", "uno"], ["chat", "-p", "dos"], *both("session", "status"),
        *both("session", "history"), *both("session", "history", "--limit", "1"), *both("session", "history", "--limit", "0"),
        *both("session", "history", "-n", "-1"), *both("session", "history", "--limit", "99"),
        *both("session", "history", "--limit", "-9223372036854775808"),
        *both("session", "history", "--limit", "-99999999999999999999"),
        *both("session", "history", "--limit", "9223372036854775807"),
        *both("session", "clear"), *both("session", "status"), *both("session", "history"), ["chat", "-p", "tres"]]),
    ("stream", [setenv(), ["stream", "-p", "hola"], ["--json", "stream", "-p", "hola"],
        ["stream", "-p", "hola", "--model", "M2", "--temperature", "0.5", "--max-tokens", "4"],
        ["--model", "RAIZ", "stream", "-p", "hola"], ["stream", "-p", "no-data-prefix"], ["stream", "-p", "nodelta"],
        ["stream", "-p", "empty"], ["stream", "-p", "nochoices"], ["stream", "-p", "content-num"],
        ["--json", "stream", "-p", "nochoices"], ["stream", "-p", "status-500"], ["--json", "stream", "-p", "status-404"],
        ["session", "status"], ["session", "history"]]),
    ("tts", [setenv(), *tts2("hola", "hola"), *tts2("hola", "out2", "--model", "speech-2.6-hd",
        "--voice", "English_Lucky_Robot", "--speed", "1.5", "--vol", "0.5", "--pitch", "-5", "--sample-rate", "44100",
        "--bitrate", "256000", "--format", "pcm", "--channel", "2"),
        *tts2("echo-request", "req"),
        *tts2("empty", "empty1"),
        *tts2("api-error", "e1"), *tts2("api-error-missing", "e2"),
        *tts2("api-error-string", "e3"), *tts2("api-error-zero-float", "e4"),
        *tts2("badhex", "h1"), *tts2("oddhex", "h2"),
        *tts2("mixed", "h3"), *tts2("data-null", "h4"),
        *tts2("audio-num", "h5"), *tts2("bad-event", "h6"),
        *tts2("status-500", "h7"), *tts2("status-404", "h8")]),
    ("session broken files", [setenv(),
        whome(".cli-anything-minimax/session.json", '{"messages": 5}'), *both("session", "status"), ["session", "clear"],
        whome(".cli-anything-minimax/session.json", '{"messages": "abc", "history": "xyz"}'), *both("session", "status"),
        *both("session", "history", "--limit", "2"), ["chat", "-p", "hola"],
        whome(".cli-anything-minimax/session.json", "[1, 2]"), *both("session", "status"), ["chat", "-p", "hola"],
        whome(".cli-anything-minimax/session.json", b"\xff\xfe"), *both("session", "status"), *both("session", "history")]),
    ("config", [setenv(),
        *both("config", "path"), *both("config", "get"), *both("config", "get", "api_key"), *both("config", "get", ""),
        *both("config", "set", "default_model", "MiniMax-M2.7"), *both("config", "get"), *both("config", "get", "default_model"),
        *both("config", "get", "api_key"),
        *both("config", "delete", "default_model"), *both("config", "delete", "default_model"),
        *both("config", "delete", "api_key"), *both("config", "get"), *both("config", "delete", "api_key"),
        whome(".config/cli-anything-minimax/config.json", b"\xff"), *both("config", "get"), *both("config", "set", "default_model", "x")]),
    ("config api key", [setenv(),
        *both("config", "set", "api_key", "sk-corta"),
        *both("config", "get"), *both("config", "get", "api_key"),
        *both("config", "set", "api_key", "sk-una-clave-muy-larga-123456"),
        *both("config", "get"), *both("config", "get", "api_key"),
        *both("config", "delete", "api_key"), *both("config", "get")]),
    ("api key and base", [setenv(MINIMAX_API_KEY=""),
        ["chat", "-p", "echo"], ["--json", "chat", "-p", "echo"],
        whome(".config/cli-anything-minimax/config.json", '{"api_key": "sk-de-config"}'),
        ["chat", "-p", "echo"], ["--json", "chat", "-p", "echo"],
        *both("--api-key", "sk-cli", "chat", "-p", "echo"),
        setenv(MINIMAX_API_KEY="sk-de-env"),
        *both("chat", "-p", "echo"),
        *both("--model", "MROOT", "chat", "-p", "echo", "--model", ""),
        ("env", {**ENV, "MINIMAX_API_KEY": "", "MINIMAX_BASE_URL": BASE + "///"}),
        *both("chat", "-p", "echo"),
        ("env", {**ENV, "MINIMAX_API_KEY": "", "MINIMAX_BASE_URL": BASE + "/prefijo/"}),
        *both("chat", "-p", "echo"),
        ("write", "s.txt", b"\x00")]),
    ("base url not utf-8", [setenv(MINIMAX_BASE_URL=BASE + "/caf\udce9"),
        *both("chat", "-p", "echo"),
        setenv(MINIMAX_BASE_URL=BASE + "/\udce9/"),
        ["--json", "chat", "-p", "echo"],
        ["tts", "-t", "echo-request", "-o", "u8-p.mp3"], ["--json", "tts", "-t", "echo-request", "-o", "u8-j.mp3"]]),
    ("api key not utf-8", [setenv(MINIMAX_API_KEY="sk-\udcff"),
        *both("chat", "-p", "echo"), *both("tts", "-t", "hola", "-o", "k.mp3")]),
    ("redirects drop the key", [setenv(),
        ["chat", "-p", "redirect-same"],
        ["chat", "-p", f"redirect:{PORT2}"],
        ["--json", "chat", "-p", f"redirect:{PORT2}"],
        ["stream", "-p", "redirect-same"],
        ["stream", "-p", f"redirect:{PORT2}"],
        ["tts", "-t", "redirect-same", "-o", "r1.mp3"],
        ["tts", "-t", f"redirect:{PORT2}", "-o", "r2.mp3"]]),
    ("server absent", [setenv(MINIMAX_BASE_URL="http://127.0.0.1:1"),
        *both("chat", "-p", "x"), *both("--api-key", "sk-secreto", "chat", "-p", "x")]),
    ("server absent streaming", [setenv(MINIMAX_BASE_URL="http://127.0.0.1:1"),
        ["stream", "-p", "x"], ["--json", "--api-key", "sk-secreto", "stream", "-p", "x"],
        ["tts", "-t", "x", "-o", "down.mp3"], ["--json", "--api-key", "sk-secreto", "tts", "-t", "x", "-o", "down2.mp3"]]),
    ("IntRange float message", [["tts", "-t", "x", "--pitch", "1.5"]]),
    ("missing key", [setenv(MINIMAX_API_KEY="", MINIMAX_BASE_URL=""),
        ["chat", "-p", "x"], ["--json", "chat", "-p", "x"], ["stream", "-p", "x"],
        ["tts", "-t", "x", "-o", "nope.mp3"], ["test"], ["--json", "test"],
        ["models"], ["voices"], ["config", "get", "api_key"]]),
    ("stdin is ignored", [setenv(), ("stdin", "texto de entrada\n"), ["chat", "-p", "echo"],
        ("stdin", None), ["chat", "-p", "hola"], ("stdin", ""), ["tts", "-t", "hola", "-o", "stdin.mp3"]]),
    ("tts endings and cut", [setenv(),
        *tts2("tts-no-newline", "nn"), *tts2("tts-cr-only", "cr"),
        *tts2("tts-trailing-error", "te"), *tts2("tts-hex-space", "hs"),
        *tts2("tts-cut", "cut")]),
    ("non-finite floats", [setenv(),
        ["chat", "-p", "notify:{WORK}/nc", "--temperature", "nan"],
        ["--json", "chat", "-p", "notify:{WORK}/ncj", "--temperature", "inf"],
        ["stream", "-p", "notify:{WORK}/ns", "--temperature", "nan"],
        ["--json", "stream", "-p", "notify:{WORK}/nsj", "--temperature", "inf"],
        ["chat", "-p", "notify:{WORK}/nci", "--temperature=-inf"],
        ["--json", "stream", "-p", "notify:{WORK}/nsji", "--temperature=-inf"],
        ["tts", "-t", "notify:{WORK}/nts", "-o", "ns.mp3", "--speed", "nan"],
        ["--json", "tts", "-t", "notify:{WORK}/ntsj", "-o", "nsj.mp3", "--speed", "inf"],
        ["tts", "-t", "notify:{WORK}/ntv", "-o", "nv.mp3", "--vol", "nan"],
        ["--json", "tts", "-t", "notify:{WORK}/ntvj", "-o", "nvj.mp3", "--vol", "inf"]]),
    ("api key non-ascii", [setenv(),
        ("env", {**ENV, "MINIMAX_API_KEY": "sk-\u00f1"}),
        ["chat", "-p", "notify-error:{WORK}/n-chat"],
        ["--json", "stream", "-p", "notify-error:{WORK}/n-stream"],
        ["tts", "-t", "notify-error:{WORK}/n-tts", "-o", "n.mp3"],
        ("env", {**ENV, "MINIMAX_API_KEY": "sk-\u20ac"}),
        ["chat", "-p", "notify-error:{WORK}/e-chat"],
        ("env", {**ENV, "MINIMAX_API_KEY": "sk-\u200b"}),
        ["chat", "-p", "notify-error:{WORK}/z-chat"],
        ("env", {**ENV, "MINIMAX_API_KEY": ""}),
        whome(CONFIG_REL, '{"api_key": "sk-\u00f1"}'),
        ["chat", "-p", "notify-error:{WORK}/c-chat"]]),
    ("api key newline", [setenv(),
        ("env", {**ENV, "MINIMAX_API_KEY": "sk-a\nb"}),
        ["chat", "-p", "notify-error:{WORK}/lf-chat"],
        ["--json", "stream", "-p", "notify-error:{WORK}/lf-stream"],
        ["tts", "-t", "notify-error:{WORK}/lf-tts", "-o", "lf.mp3"],
        ("env", {**ENV, "MINIMAX_API_KEY": "sk-a\rb"}),
        ["chat", "-p", "notify-error:{WORK}/cr-chat"]]),
    ("tts output non-utf8", [setenv(),
        ["tts", "-t", "notify:{WORK}/sent-p", "-o", "f\udce9-p.mp3"],
        ["--json", "tts", "-t", "notify:{WORK}/sent-j", "-o", "f\udce9-j.mp3"]]),
    ("tts output missing parent and directory", [setenv(),
        ["tts", "-t", "hola", "-o", "nodir/out.mp3"], ["--json", "tts", "-t", "hola", "-o", "nodir/out2.mp3"],
        ("sh", "mkdir outdir"), ["tts", "-t", "hola", "-o", "outdir"],
        ["tts", "-t", "hola", "-o", ""], ["tts", "-t", "hola", "-o", "/dev/null"],
        ("sh", "mkdir rodir && chmod 555 rodir"), ["tts", "-t", "hola", "-o", "rodir/out.mp3"]]),
    ("tts output exists", [setenv(), ("write", "out.mp3", "old"), ["tts", "-t", "hola", "-o", "out.mp3"]]),
    ("tts output exists json", [setenv(), ("write", "out.mp3", "old"), ["--json", "tts", "-t", "hola", "-o", "out.mp3"]]),
    ("tts output symlink", [setenv(), ("write", "victim.txt", "victim"),
        ("sh", "ln -s victim.txt link.mp3"), ["tts", "-t", "hola", "-o", "link.mp3"]]),
    ("tts output dangling symlink", [setenv(),
        ("sh", "ln -s missing.mp3 dangling.mp3"), ["tts", "-t", "hola", "-o", "dangling.mp3"]]),
    ("tts output read-only", [setenv(), ("write", "ro.mp3", "ro"),
        ("sh", "chmod 444 ro.mp3"), ["tts", "-t", "hola", "-o", "ro.mp3"]]),
    ("config damaged file", [setenv(), whome(CONFIG_REL, CONFIG_BAD),
        ["config", "get"], ["config", "set", "default_model", "MiniMax-M2.7"],
        ["config", "delete", "api_key"], ["--json", "config", "get"]]),
    ("config protected file", [setenv(), whome(CONFIG_REL, CONFIG_OK),
        ("sh", 'chmod 000 "$HOME/.config/cli-anything-minimax/config.json"'),
        ["config", "get"], ["config", "set", "default_model", "x"],
        ["config", "delete", "api_key"], ["--json", "config", "get"],
        ("sh", 'chmod 600 "$HOME/.config/cli-anything-minimax/config.json"')]),
    ("config write-only file", [setenv(), whome(CONFIG_REL, CONFIG_OK),
        ("sh", 'chmod 200 "$HOME/.config/cli-anything-minimax/config.json"'),
        ["config", "get"], ["config", "set", "default_model", "MiniMax-M2.7"],
        ["--json", "config", "get"],
        ("sh", 'chmod 600 "$HOME/.config/cli-anything-minimax/config.json"')]),
    ("session damaged file", [setenv(), whome(SESSION_REL, SESSION_BAD),
        ["session", "status"], ["session", "history"], ["session", "clear"]]),
    ("session damaged request", [setenv(), whome(SESSION_REL, SESSION_BAD),
        ["chat", "-p", "notify:{WORK}/chat-sent"],
        ["--json", "stream", "-p", "notify:{WORK}/stream-sent"]]),
    ("session protected file", [setenv(), whome(SESSION_REL, SESSION_OK),
        ("sh", 'chmod 000 "$HOME/.cli-anything-minimax/session.json"'),
        ["session", "status"], ["session", "history"], ["session", "clear"],
        ["chat", "-p", "notify:{WORK}/chat-sent"],
        ["--json", "stream", "-p", "notify:{WORK}/stream-sent"],
        ("sh", 'chmod 600 "$HOME/.cli-anything-minimax/session.json"')]),
    ("session write-only file", [setenv(), whome(SESSION_REL, SESSION_OK),
        ("sh", 'chmod 200 "$HOME/.cli-anything-minimax/session.json"'),
        ["session", "status"], ["session", "history"], ["session", "clear"],
        ["chat", "-p", "notify:{WORK}/chat-sent"],
        ["--json", "stream", "-p", "notify:{WORK}/stream-sent"],
        ("sh", 'chmod 600 "$HOME/.cli-anything-minimax/session.json"')]),
    ("read-only config and session", [setenv(),
        whome(".config/cli-anything-minimax/config.json", '{"default_model": "x"}'),
        ("sh", 'chmod 444 "$HOME/.config/cli-anything-minimax/config.json"'),
        *both("config", "set", "default_model", "y"), *both("config", "get"),
        whome(".cli-anything-minimax/session.json", '{"messages": [], "history": []}'),
        ("sh", 'chmod 444 "$HOME/.cli-anything-minimax/session.json"'),
        *both("session", "clear"), ["chat", "-p", "hola"], *both("session", "status")]),
    ("config file mode is 600", [setenv(), ["config", "set", "default_model", "MiniMax-M2.7"],
        ("sh", f'"{sys.executable}" -c \'import os, pathlib; p = pathlib.Path(os.environ["HOME"]) / ".config/cli-anything-minimax/config.json"; pathlib.Path("mode.txt").write_text(oct(p.stat().st_mode & 0o777))\'')]),
    ("invalid utf-8 from server", [setenv(), *both("chat", "-p", "bad-utf8-body"), *both("chat", "-p", "bad-utf8-text"),
        *both("stream", "-p", "bad-utf8")]),
    ("home empty", [setenv(), ("env", {"HOME": ""}),
        ["config", "path"], ["--json", "config", "path"],
        ["session", "status"], ["--json", "session", "status"],
        ["chat", "-p", "notify-error:{WORK}/chat-sent"],
        ["stream", "-p", "notify-error:{WORK}/stream-sent"]]),
    ("home not utf-8", [setenv(), ("env", {"HOME": "caf\udce9"}),
        ["config", "path"], ["--json", "config", "path"],
        ["session", "status"], ["--json", "session", "status"],
        ["chat", "-p", "notify-error:{WORK}/chat-sent"],
        ["stream", "-p", "notify-error:{WORK}/stream-sent"]]),
    ("interactive", [[], ["repl"]]),
    ("--describe", [["--describe"]]),
]

CTRL_SRC = r'''import os, signal, subprocess, sys, time
from pathlib import Path
mode, outname = sys.argv[1], sys.argv[2]
BLOOD = __BLOOD__
if os.environ.get("PYTHONPATH"):
    cmd = [sys.executable, "-c", "import sys; sys.argv[0]='cli-anything-minimax'; from cli_anything.minimax.minimax_cli import main; sys.exit(main())"]
else:
    cmd = [BLOOD]
cwd = Path.cwd()
if mode == "chat":
    args = ["chat", "-p", f"marker:{cwd}/started-chat"]
elif mode == "stream":
    args = ["stream", "-p", f"stream-marker:{cwd}/started-stream"]
elif mode == "ignored":
    args = ["chat", "-p", f"marker-delay:{cwd}/started-ignored"]
else:
    args = ["tts", "-t", f"tts-marker:{cwd}/started-tts", "-o", "slow.mp3"]
marker = cwd / f"started-{mode}"
def default_sigint():
    signal.signal(signal.SIGINT, signal.SIG_IGN if mode == "ignored" else signal.SIG_DFL)
proc = subprocess.Popen(cmd + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, start_new_session=True, preexec_fn=default_sigint)
deadline = time.time() + 10
while not marker.exists() and time.time() < deadline:
    time.sleep(0.02)
seen = marker.exists()
time.sleep(0.2)
if seen:
    os.killpg(proc.pid, signal.SIGINT)
try:
    out, err = proc.communicate(timeout=5)
except subprocess.TimeoutExpired:
    os.killpg(proc.pid, signal.SIGKILL)
    out, err = proc.communicate()
    out += b"<TIMEOUT>"
try:
    marker.unlink()
except FileNotFoundError:
    pass
Path(outname).write_text(f"seen={seen}\nrc={proc.returncode}\nout={out!r}\nerr={err!r}\n")
'''
CTRL = CTRL_SRC.replace("__BLOOD__", repr(str(pathlib.Path(__file__).resolve().parents[2] / "dist" / "cli-anything-minimax")))
CASES.append(("ctrl-c mid request", [setenv(), ("write", "ctrl.py", CTRL),
    ("sh", f'"{sys.executable}" ctrl.py chat chat.txt'),
    ("sh", f'"{sys.executable}" ctrl.py stream stream.txt'),
    ("sh", f'"{sys.executable}" ctrl.py tts tts.txt'),
    ("sh", f'"{sys.executable}" ctrl.py ignored ignored.txt')]))

ACCEPTED = {
    "tts output exists": ("an existing audio file is refused", tts_existing_output),
    "tts output exists json": ("an existing audio file is refused", tts_existing_output_json),
    "tts output symlink": ("an output that is a link is refused", tts_symlink_output),
    "tts output dangling symlink": ("an output that is a dangling link is refused", tts_dangling_symlink),
    "tts output read-only": ("Python fails with an uncaught PermissionError; Blood refuses the existing file with a clean error", tts_readonly_output),
    "api key not utf-8": ("A non-UTF-8 MINIMAX_API_KEY is refused before any request", api_key_not_utf8),
    "config damaged file": ("Blood refuses to read or overwrite a config file it cannot parse", config_damaged_file),
    "config protected file": ("Blood refuses an unreadable config file with a clear error and leaves it untouched", config_protected_file),
    "config write-only file": ("Blood refuses an unreadable config file before overwriting it", config_writeonly_file),
    "session damaged file": ("Blood refuses to read or overwrite a session file it cannot parse", session_damaged_file),
    "session damaged request": ("Blood refuses a damaged session before sending a paid request", session_damaged_request),
    "session protected file": ("Blood refuses an unreadable session before sending a request and leaves it untouched", session_protected_file),
    "session write-only file": ("Blood refuses a write-only session before sending a request and leaves it untouched", session_writeonly_file),
    "api key non-ascii": ("Blood refuses a non-ASCII API key before any request and never shows the key", api_key_non_ascii),
    "api key newline": ("Blood refuses an API key with a line break before any request and never shows the key", api_key_newline),
    "tts output non-utf8": ("Blood refuses a non-UTF-8 output filename before any request instead of writing another name", tts_output_not_utf8),
    "config api key": ("Blood shows an API key only as *** in config output", config_api_key_masked),
    "invalid utf-8 from server": ("Python raises UnicodeDecodeError on a streamed line; net.stream_lines decodes it with U+FFFD and Blood finishes", stream_invalid_utf8),
    "home empty": ("Blood refuses an empty HOME before any request instead of using /", home_empty),
    "home not utf-8": ("Blood refuses a non-UTF-8 HOME before any request instead of using /", home_not_utf8),
    "interactive": ("Blood refuses the interactive mode (kit.no_repl, exit 2) where Python opens the REPL", interactive_exact),
    "server absent streaming": ("requests' connection error text differs from Blood's detail", only_request_detail),
    "IntRange float message": ("Click 8.3 says 'integer range' for a float given to an IntRange; kit's Click says 'integer'", int_range_message),
    "--describe": ("Blood answers its own description; Python has no such option", describe_exact),
}

DEV_ENV = {"MINIMAX_BASE_URL": BASE, "MINIMAX_API_KEY": KEY, "PATH": "/usr/bin:/bin"}
IO = {
    "plain": ["models"],
    "json": ["--json", "models"],
    "bad": ["nope"],
    "env": {"PATH": "/usr/bin:/bin"},
    "own": [
        {"name": "stream plain stdout /dev/full", "args": ["stream", "-p", "hola"], "env": DEV_ENV, "out": "full", "exit": 120},
        {"name": "stream plain stdout closed pipe", "args": ["stream", "-p", "hola"], "env": DEV_ENV, "out": "closed", "exit": 1},
        {"name": "stream json stdout /dev/full", "args": ["--json", "stream", "-p", "hola"], "env": DEV_ENV, "out": "full", "exit": 120},
        {"name": "stream json stdout closed pipe", "args": ["--json", "stream", "-p", "hola"], "env": DEV_ENV, "out": "closed", "exit": 1},
        {"name": "stream error stderr /dev/full", "args": ["stream", "-p", "status-500"], "env": DEV_ENV, "err": "full", "exit": 120},
        {"name": "stream error stderr closed pipe", "args": ["stream", "-p", "status-500"], "env": DEV_ENV, "err": "closed", "exit": 120},
        {"name": "tts plain stdout /dev/full", "args": ["tts", "-t", "hola", "-o", "full.mp3"], "env": DEV_ENV, "out": "full", "exit": 120},
        {"name": "tts plain stdout closed pipe", "args": ["tts", "-t", "hola", "-o", "closed.mp3"], "env": DEV_ENV, "out": "closed", "exit": 1},
        {"name": "tts json stdout /dev/full", "args": ["--json", "tts", "-t", "hola", "-o", "jfull.mp3"], "env": DEV_ENV, "out": "full", "exit": 120},
        {"name": "tts json stdout closed pipe", "args": ["--json", "tts", "-t", "hola", "-o", "jclosed.mp3"], "env": DEV_ENV, "out": "closed", "exit": 1},
        {"name": "missing key stderr /dev/full", "args": ["chat", "-p", "x"], "env": {"PATH": "/usr/bin:/bin", "MINIMAX_BASE_URL": "", "MINIMAX_API_KEY": ""}, "err": "full", "exit": 120},
        {"name": "missing key stderr closed pipe", "args": ["chat", "-p", "x"], "env": {"PATH": "/usr/bin:/bin", "MINIMAX_BASE_URL": "", "MINIMAX_API_KEY": ""}, "err": "closed", "exit": 120},
    ],
}
