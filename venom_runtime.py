"""Termux process supervisor and temporary HTTPS tunnel manager.

Run 'python -u venom_runtime.py bot' and 'python -u venom_runtime.py tunnel'
in separate tmux sessions. No credentials are printed or written to tunnel state.
"""
import argparse
import fcntl
import json
import os
from pathlib import Path
import queue
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import URLError

ROOT = Path(__file__).resolve().parent
STATE = ROOT / ".venom-tunnel.json"
TITLE = b"<title>Venom \xe2\x80\x94 Nexus</title>"
URL_RE = re.compile(r"https://[a-z0-9-]+\.app\.lhr\.life(?=\s|$|[,;])", re.I)
TTL = 240

def observed_url(line):
    # Ignore links to support, admin and docs. Only use the reported forwarding URL.
    if "tunneled with tls termination" not in line.lower():
        return ""
    match = URL_RE.search(line)
    return match.group(0).lower() if match else ""

def valid_url(url):
    return isinstance(url, str) and re.fullmatch(r"https://[a-z0-9-]+\.app\.lhr\.life", url) is not None

def publish(url, state=STATE, now=None):
    # Atomic replacement so the reader never sees partly written JSON.
    now = time.time() if now is None else now
    with tempfile.NamedTemporaryFile(mode="w", dir=state.parent, prefix=".tunnel-", delete=False) as f:
        temp = f.name
        json.dump({"url": url if valid_url(url) else "", "expires": now + TTL}, f)
    try:
        os.replace(temp, state)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)

def active_url(state=STATE, now=None):
    now = time.time() if now is None else now
    try:
        d = json.loads(state.read_text())
        if valid_url(d["url"]) and now < float(d["expires"]) <= now + TTL + 10:
            return d["url"]
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return ""

def current_url():
    if os.getenv("MINI_APP_ENABLED", "1") != "1":
        return ""
    if os.getenv("VENOM_MANAGED_TUNNEL") == "1":
        return active_url()
    url = os.getenv("MINI_APP_URL", "")
    return url if url.startswith("https://") else ""

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def healthy(url, timeout=12):
    # No auth data sent. Check real application content, not just HTTP status.
    try:
        request = Request(url.rstrip("/") + "/", headers={"User-Agent": "VenomHealth/1.0"})
        with build_opener(NoRedirect()).open(request, timeout=timeout) as r:
            return r.status == 200 and TITLE in r.read(8192)
    except (OSError, URLError, ValueError):
        return False

def stop_child(proc):
    if proc and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()

def note(msg):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), msg, flush=True)

def supervisor(stop):
    delay = 5
    env = dict(os.environ, VENOM_MANAGED_TUNNEL="0" if os.getenv("VENOM_TUNNEL_MODE")=="static" else "1")
    while not stop.is_set():
        p = subprocess.Popen([sys.executable, "-u", str(ROOT / "bot.py")], cwd=ROOT, env=env)
        started = time.monotonic()
        try:
            while p.poll() is None and not stop.wait(1):
                pass
            if stop.is_set():
                break
            rc = p.returncode
            if rc in (73, 78):
                note("Bot already running or configuration missing. Resolve this before starting again.")
                return rc
            if time.monotonic() - started > 120:
                delay = 5
            note(f"Bot exited ({rc}). Restarting in {delay}s.")
        finally:
            stop_child(p)
        stop.wait(delay)
        delay = min(delay * 2, 120)
    return 0

def tunnel(stop, port):
    delay = 5
    command = ["ssh", "-4", "-T", "-o", "BatchMode=yes",
               "-o", "StrictHostKeyChecking=yes", "-o", "ServerAliveInterval=15",
               "-o", "ServerAliveCountMax=4", "-o", "ConnectTimeout=20",
               "-o", "ExitOnForwardFailure=yes", "-R", f"80:127.0.0.1:{port}",
               "nokey@localhost.run"]
    publish("")
    try:
        while not stop.is_set():
            note("Waiting for local Mini App backend...")
            if not healthy(f"http://127.0.0.1:{port}", 5):
                stop.wait(10)
                continue
            note("Connecting to localhost.run...")
            p = subprocess.Popen(command, cwd=ROOT, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 text=True, errors="replace", bufsize=1)
            lines = queue.Queue()
            def reader(pipe, output):
                try:
                    for line in pipe:
                        output.put(line.rstrip())
                finally:
                    pipe.close()
            threading.Thread(target=reader, args=(p.stdout, lines), daemon=True).start()
            candidate = ""
            next_probe = 0
            failures = 0
            started = time.monotonic()
            try:
                while p.poll() is None and not stop.is_set():
                    try:
                        line = lines.get(timeout=1)
                        print(line, flush=True)
                        url = observed_url(line)
                        if url and url != candidate:
                            candidate = url
                            failures = 0
                            next_probe = 0
                            publish("")
                        elif "tunnel " in line.lower() and " removed" in line.lower():
                            if candidate and candidate.split("://")[1] in line:
                                candidate = ""
                                publish("")
                    except queue.Empty:
                        pass
                    if candidate and time.monotonic() >= next_probe:
                        if healthy(candidate, 25):
                            if active_url() != candidate:
                                note("Verified Mini App: " + candidate)
                            publish(candidate)
                            delay = 5
                            failures = 0
                        else:
                            failures += 1
                            note(f"Public check failed ({failures}/3); waiting for recovery.")
                        next_probe = time.monotonic() + 60
                        if failures >= 3:
                            note("Tunnel unresponsive; reconnecting.")
                            break
                    elif not candidate and time.monotonic() - started > 120:
                        note("No active tunnel address; reconnecting.")
                        break
            finally:
                publish("")
                stop_child(p)
            if not stop.is_set():
                note(f"Tunnel disconnected. Reconnecting in {delay}s.")
                stop.wait(delay)
                delay = min(delay * 2, 120)
    finally:
        publish("")
    return 0

def main():
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["bot", "tunnel", "status"])
    args = parser.parse_args()
    port = int(os.getenv("MINI_APP_PORT", "8765"))
    if args.mode == "status":
        print("Local backend:", "OK" if healthy(f"http://127.0.0.1:{port}", 5) else "unreachable")
        print("Verified URL:", active_url() or "not available")
        return 0
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    with open(ROOT / (".venom-" + args.mode + ".lock"), "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            note("This supervisor is already running.")
            return 73
        return supervisor(stop) if args.mode == "bot" else tunnel(stop, port)

if __name__ == "__main__":
    raise SystemExit(main())
