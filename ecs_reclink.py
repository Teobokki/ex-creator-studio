"""EX CREATOR STUDIO 1.6.4 - remote control of EX SCREEN RECORDER 2026 for the HYPERION DIGITAL EX in-game overlay.

  "EX CREATOR STUDIO.exe" --record-start [--out <folder>]   start recording the desktop (system sound as the recorder does)
  "EX CREATOR STUDIO.exe" --record-stop                     stop and save

If EX CREATOR STUDIO is already running, the command is sent to that instance through a loopback socket (127.0.0.1, port file in
%LOCALAPPDATA%\\EX CREATOR STUDIO\\recorder_link.json, protected by a random token) and no second window is opened.
Status: %LOCALAPPDATA%\\EX CREATOR STUDIO\\recorder_status.json
  {"recording": bool, "started_at": ISO-8601 UTC or null, "file": path or null, "version": "1.6.4"}
(c)2026 EX Inc./HYPERION DIGITAL (c)2026"""
import os, sys, json, time, socket, secrets, threading, datetime

VERSION = "1.6.4"
HOST = "127.0.0.1"


def data_dir():
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    d = os.path.join(base, "EX CREATOR STUDIO"); os.makedirs(d, exist_ok=True); return d


def status_path(): return os.path.join(data_dir(), "recorder_status.json")
def link_path(): return os.path.join(data_dir(), "recorder_link.json")


def _now_iso():
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


_last = {"recording": None, "file": None}


def write_status(recording, started_at=None, file=None):
    d = {"recording": bool(recording), "started_at": started_at if recording else None, "file": file, "version": VERSION}
    p = status_path(); tmp = p + ".%d.tmp" % os.getpid()
    try:
        with open(tmp, "w", encoding="utf-8") as f: json.dump(d, f, ensure_ascii=False)
        os.replace(tmp, p)
        _last["recording"], _last["file"] = d["recording"], d["file"]
    except Exception:
        try: os.remove(tmp)
        except Exception: pass


def other_instance_alive():
    return _send({"cmd": "ping"}, timeout=1.5)


def read_status():
    try: return json.load(open(status_path(), encoding="utf-8"))
    except Exception: return None


# ============================================================================ running instance side
class Link:
    """Loopback server in the running app. Commands are queued and run on the Tk thread."""
    def __init__(self, app):
        self.app = app; self.cmds = []; self.lock = threading.Lock(); self.srv = None
        self.token = secrets.token_hex(16)
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM); s.bind((HOST, 0)); s.listen(8); s.settimeout(1.0)
            self.srv = s
            if other_instance_alive():      # a second copy was opened by hand: keep pointing commands at the first one
                self.token = None; return
            with open(link_path(), "w", encoding="utf-8") as f:
                json.dump({"port": s.getsockname()[1], "token": self.token, "pid": os.getpid()}, f)
            threading.Thread(target=self._serve, daemon=True).start()
            app.after(200, self._poll)
        except Exception:
            self.srv = None

    def _serve(self):
        while self.srv is not None:
            try: c, _ = self.srv.accept()
            except socket.timeout: continue
            except Exception: break
            try:
                c.settimeout(5.0); buf = b""
                while b"\n" not in buf and len(buf) < 65536:
                    d = c.recv(4096)
                    if not d: break
                    buf += d
                msg = json.loads(buf.split(b"\n", 1)[0].decode("utf-8"))
                if msg.get("token") != self.token: c.sendall(b'{"ok": false, "error": "bad token"}\n'); continue
                if msg.get("cmd") == "ping": c.sendall(b'{"ok": true}\n'); continue
                with self.lock: self.cmds.append(msg)
                c.sendall(b'{"ok": true}\n')
            except Exception:
                pass
            finally:
                try: c.close()
                except Exception: pass

    def _poll(self):
        with self.lock: cmds, self.cmds = self.cmds, []
        for m in cmds:
            try:
                if m.get("cmd") == "start": self.app.remote_record_start(m.get("out"))
                elif m.get("cmd") == "stop": self.app.remote_record_stop()
            except Exception:
                pass
        try: self.app.after(200, self._poll)
        except Exception: pass

    def close(self):
        s, self.srv = self.srv, None
        try:
            if s is not None: s.close()
        except Exception: pass
        try:
            d = json.load(open(link_path(), encoding="utf-8"))
            if self.token is not None and d.get("token") == self.token: os.remove(link_path())
        except Exception: pass


# ============================================================================ command-line side
def _send(msg, timeout=3.0):
    """True if a running instance accepted the message."""
    try: d = json.load(open(link_path(), encoding="utf-8"))
    except Exception: return False
    try:
        c = socket.create_connection((HOST, int(d["port"])), timeout=timeout); c.settimeout(timeout)
        msg = dict(msg, token=d.get("token"))
        c.sendall((json.dumps(msg) + "\n").encode("utf-8"))
        buf = b""
        while b"\n" not in buf:
            r = c.recv(4096)
            if not r: break
            buf += r
        c.close()
        return bool(json.loads(buf.split(b"\n", 1)[0].decode("utf-8")).get("ok"))
    except Exception:
        return False


def parse(argv):
    """-> (cmd, out) with cmd 'start' | 'stop' | None."""
    if "--record-start" in argv:
        out = None
        if "--out" in argv:
            i = argv.index("--out")
            if i + 1 < len(argv): out = os.path.abspath(argv[i + 1])
        return "start", out
    if "--record-stop" in argv: return "stop", None
    return None, None


def handle_cli(argv):
    """Called before any window exists. Returns (launch, out): launch=True if this process must start the app (minimised)."""
    cmd, out = parse(argv)
    if cmd is None: return False, None
    for _ in range(3):
        if _send({"cmd": cmd, "out": out}): return False, None
        if not os.path.exists(link_path()): break
        time.sleep(0.7)          # the running instance may still be starting up
    if cmd == "stop":
        # nothing is running: make sure the status says so
        st = read_status() or {}
        write_status(False, None, st.get("file"))
        return False, None
    return True, out
