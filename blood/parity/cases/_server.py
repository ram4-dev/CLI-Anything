"""start(script) runs parity/<script> on a free port until the comparison ends."""
import atexit, pathlib, socket, subprocess, sys, time
def start(script):
    with socket.socket() as s: s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
    p = subprocess.Popen([sys.executable, str(pathlib.Path(__file__).parent.parent / script), str(port)]); atexit.register(p.kill)
    for _ in range(200):
        try: socket.create_connection(("127.0.0.1", port), 0.1).close(); return port
        except OSError: time.sleep(0.03)
    raise RuntimeError("server did not start")
