# يفتح كروم منفصل لكل حساب داخل حاوية الكروم (user-data-dir خاص بكل حساب)
import os, re, json, shutil, subprocess, urllib.parse, urllib.request, threading, time, sys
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
        if u.path == "/flow/status" and FB:
            try: return self._j(200, FB.status(FB.page()))
            except Exception as e: return self._j(500, {"error": str(e)})
        if u.path == "/flow/log" and FB:
            return self._j(200, FB.LOG[-120:])
        if u.path == "/flow/run" and FB:
            fid = q.get("film", [""])[0]
            threading.Thread(target=flow_job, args=(fid,), daemon=True).start()
            return self._j(200, {"status": "started", "film": fid})
        self._j(404, {"error": "not found"})
# ---- مشغّل Flow الآلي (flowbot.py من GitHub) ----
FB = None
STUDIO = os.environ.get("STUDIO_URL", "http://video-studio-studio-1:8000")
DONE = "/config/flowbot-done.json"
try:
    open("/tmp/flowbot.py", "wb").write(urllib.request.urlopen(
        "https://raw.githubusercontent.com/alizizo888-code/multi-sites/main/server/flowbot.py?t=%d" % time.time(), timeout=30).read())
    sys.path.insert(0, "/tmp"); import flowbot as FB
except Exception as e:
    print("flowbot load error:", e, flush=True)

def films():
    return json.load(urllib.request.urlopen(STUDIO + "/api/films", timeout=30))

def flow_job(fid=""):
    try:
        if not FB.start_browser(chrome_bin(), env()): return
        done = json.load(open(DONE)) if os.path.exists(DONE) else []
        fl = [f for f in films() if (f["id"] == fid if fid else f["id"] not in done)]
        if not fl: FB.log("مفيش فيلم جديد"); return
        f = fl[-1] if not fid else fl[0]
        FB.log("بدأ فيلم", f["id"], f["script"].get("title"))
        r = FB.run_film(f)
        FB.log("نتيجة", r)
        if r.get("ok"): done.append(f["id"]); json.dump(done, open(DONE, "w"))
    except Exception as e:
        FB.log("flow_job error:", e)

def daily():
    last = ""
    while True:
        now = time.gmtime(time.time() + 3 * 3600)   # توقيت مكة
        day = time.strftime("%Y-%m-%d", now)
        if (now.tm_hour, now.tm_min) >= (17, 50) and last != day:   # الرصيد بيتجدد 5:41 العصر
            last = day; flow_job()
        time.sleep(300)

if FB:
    threading.Thread(target=FB.selftest, args=(chrome_bin(), env()), daemon=True).start()
    threading.Thread(target=daily, daemon=True).start()
print("launcher on :8090 using", chrome_bin(), flush=True)
ThreadingHTTPServer(("0.0.0.0", 8090), H).serve_forever()
