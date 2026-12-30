"""Stands in for `quietshrink`, `ffprobe` and `ffmpeg`, one wrapper script each in a temporary PATH.

Environment (raw bytes, so cut UTF-8 can reach the harness):
  QS_OUT, QS_ERR, QS_EXIT   what the program writes to stdout/stderr and exits with; unset means the role's default
  QS_OP=sleep|close         sleeps instead of answering (close also closes stdout); writes its pid to QS_MARKER,
                            ignores SIGINT with QS_IGNORE_INT, or catches it with QS_TRAP_INT: sleeps QS_SIGINT_CLEANUP
                            seconds (0.1 default), writes QS_CLEANUP_MARKER and exits 0
  QS_READ_STDIN             the quietshrink role reads stdin and adds {"stdin": hex} to its JSON answer
  QS_WEIRD                  the quietshrink role adds {"weird": hex of QS_WEIRD} to its JSON answer
"""
import json, os, pathlib, signal, sys, time

CANNED = {"streams": [{"codec_name": "h264", "width": 1920, "height": 1080, "r_frame_rate": "60/1"}],
          "format": {"duration": "12.5", "bit_rate": "5000000", "size": "1024"}}


def envb(name, default=b""):
    return os.environb.get(name.encode("utf8"), default)


def has_env(name):
    return name.encode("utf8") in os.environb


def run(role, args):
    if envb("QS_TTY"):
        marker = envb("QS_TTY_MARKER")
        if marker:
            pathlib.Path(os.fsdecode(marker)).write_bytes(str(os.getpid()).encode())
        import termios
        attrs = termios.tcgetattr(0)
        termios.tcsetattr(0, termios.TCSADRAIN, attrs)
    op = envb("QS_OP").decode("utf8", "replace")
    if op in ("sleep", "close"):
        marker = envb("QS_MARKER")
        if marker:
            pathlib.Path(os.fsdecode(marker)).write_bytes(str(os.getpid()).encode())
        if envb("QS_IGNORE_INT"):
            signal.signal(signal.SIGINT, signal.SIG_IGN)
        elif envb("QS_TRAP_INT"):
            def caught(signum, frame):
                time.sleep(float(envb("QS_SIGINT_CLEANUP", b"0.1") or b"0.1"))
                cleaned = envb("QS_CLEANUP_MARKER")
                if cleaned:
                    pathlib.Path(os.fsdecode(cleaned)).write_bytes(b"cleaned\n")
                os._exit(0)
            signal.signal(signal.SIGINT, caught)
        if op == "close":
            os.close(1)
        time.sleep(float(envb("QS_SLEEP", b"30") or b"30"))
        os._exit(0)

    if has_env("QS_UNLINK") and args:
        try:
            pathlib.Path(args[-1]).unlink()
        except OSError:
            pass

    if role == "ffprobe":
        want = ["-v", "error", "-show_entries", "stream=codec_name,width,height,r_frame_rate",
                "-show_entries", "format=duration,bit_rate,size", "-of", "json"]
        if len(args) != len(want) + 1 or args[:-1] != want:
            os.write(2, f"ffprobe fake: unexpected arguments {args[:-1]!r}\n".encode("utf8"))
            os._exit(64)
        out = envb("QS_OUT") if has_env("QS_OUT") else json.dumps(CANNED).encode("utf8")
    elif role == "ffmpeg":
        if args != ["-hide_banner", "-encoders"]:
            os.write(2, f"ffmpeg fake: unexpected arguments {args!r}\n".encode("utf8"))
            os._exit(64)
        out = envb("QS_OUT") if has_env("QS_OUT") else b"Encoders:\n V....D hevc_videotoolbox  VideoToolbox H.265\n"
    else:
        out = envb("QS_OUT") if has_env("QS_OUT") else None
        if out is None:
            answer = {"argv": list(args)}
            if has_env("QS_WEIRD"):
                answer["weird"] = envb("QS_WEIRD").hex()
            if envb("QS_READ_STDIN"):
                answer["stdin"] = sys.stdin.buffer.read().hex()
            out = json.dumps(answer, ensure_ascii=False).encode("utf8")

    if has_env("QS_ERR"):
        os.write(2, envb("QS_ERR"))
    os.write(1, out)
    code = int(envb("QS_EXIT", b"0") or b"0")
    os._exit(code)
