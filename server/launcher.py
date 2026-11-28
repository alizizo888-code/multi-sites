# يفتح كروم منفصل لكل حساب داخل حاوية الكروم (user-data-dir خاص بكل حساب)
import os, re, json, shutil, subprocess, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
TOKEN = os.environ.get("LAUNCHER_TOKEN", "")
BASE = "/config/profiles"
MAX_OPEN = int(os.environ.get("MAX_OPEN", "1"))   # كروم واحد بس في المرة — علشان السيرفر ما يهنجش
RUNNING = []   # [(profile, Popen)]
os.makedirs(BASE, exist_ok=True)
def chrome_bin():
    for b in ("wrapped-chromium", "chromium", "chromium-browser"):
        p = shutil.which(b)
        if p: return p
    return "chromium"
def env():
    e = dict(os.environ)
    e.setdefault("HOME", "/config")
    e.setdefault("XDG_RUNTIME_DIR", "/config/.XDG")
    if os.path.exists("/config/.XDG/wayland-0"): e["WAYLAND_DISPLAY"] = "wayland-0"
    return e
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _j(self, code, obj):
        b = json.dumps(obj).encode(); self.send_response(code)
        self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        u = urllib.parse.urlparse(self.path); q = urllib.parse.parse_qs(u.query)
        if TOKEN and q.get("token", [""])[0] != TOKEN: return self._j(403, {"error": "token"})
        if u.path == "/profiles":
            return self._j(200, sorted(os.listdir(BASE)))
        if u.path == "/open":
            pid = re.sub(r"[^A-Za-z0-9_.@-]", "_", q.get("id", ["default"])[0])[:80]
            url = q.get("url", ["https://www.google.com"])[0] or "https://www.google.com"
            if not url.startswith(("http://", "https://")): url = "https://www.google.com"
            d = os.path.join(BASE, pid)
            # اقفل الأقدم لو وصلنا للحد (ونفس الحساب لو مفتوح يتقفل ويتفتح من جديد)
            RUNNING[:] = [(n, p) for n, p in RUNNING if p.poll() is None]
            for n, p in list(RUNNING):
                if n == pid or len(RUNNING) >= MAX_OPEN:
                    p.terminate()
                    try: p.wait(8)
                    except Exception: p.kill()
                    RUNNING.remove((n, p))
            cmd = [chrome_bin(), f"--user-data-dir={d}", "--no-first-run", "--no-default-browser-check",
                   "--lang=ar", "--new-window", url]
            try:
                proc = subprocess.Popen(cmd, env=env(), stdout=subprocess.DEVNULL, stderr=open("/config/launcher.log", "a"))
                RUNNING.append((pid, proc))
                print("open", pid, url, flush=True)
                return self._j(200, {"status": "ok", "profile": pid})
            except Exception as e:
                return self._j(500, {"error": str(e)})
        self._j(404, {"error": "not found"})
print("launcher on :8090 using", chrome_bin(), flush=True)
ThreadingHTTPServer(("0.0.0.0", 8090), H).serve_forever()
