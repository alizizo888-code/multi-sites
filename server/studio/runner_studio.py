# استوديو أكسجين على السيرفر: يسحب أحدث كود من GitHub، يولّد سكربتات يوميًا، ويعرضها على صفحة.
# STUDIO_DAILY = عدد الأفلام في اليوم، STUDIO_HOUR = الساعة (توقيت مكة).
import os, sys, json, time, glob, html, threading, subprocess, urllib.request, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

RAW = "https://raw.githubusercontent.com/alizizo888-code/multi-sites/main/server/studio/"
CODE = "/app"; DATA = os.environ.get("STUDIO_DIR", "/data/studio")
DAILY = int(os.environ.get("STUDIO_DAILY", "3")); HOUR = int(os.environ.get("STUDIO_HOUR", "6"))
os.makedirs(CODE, exist_ok=True); os.makedirs(DATA, exist_ok=True)


def sync():
    for f in ("gen_script.py", "bible.json"):
        try:
            b = urllib.request.urlopen(RAW + f + "?t=%d" % time.time(), timeout=30).read()
            if b: open(os.path.join(CODE, f), "wb").write(b)
        except Exception as e:
            print("sync", f, e, flush=True)


def generate(n=1, service=None):
    sync()
    for _ in range(n):
        cmd = [sys.executable, "-u", os.path.join(CODE, "gen_script.py"), "--out", DATA]
        if service: cmd += ["--service", service]
        subprocess.run(cmd, timeout=900)


def loop():
    last = ""
    while True:
        now = datetime.datetime.utcnow() + datetime.timedelta(hours=3)
        day = now.strftime("%Y-%m-%d")
        if now.hour >= HOUR and last != day:
            try: generate(DAILY)
            except Exception as e: print("generate", e, flush=True)
            last = day
        time.sleep(300)


def films():
    out = []
    for f in sorted(glob.glob(os.path.join(DATA, "2*.json")), reverse=True)[:60]:
        try: out.append(json.load(open(f, encoding="utf-8")))
        except Exception: pass
    return out


class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _send(self, code, body, ctype):
        b = body.encode() if isinstance(body, str) else body
        self.send_response(code); self.send_header("Content-Type", ctype); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path.startswith("/api/films"):
            return self._send(200, json.dumps(films(), ensure_ascii=False), "application/json; charset=utf-8")
        if self.path.startswith("/api/new"):
            svc = self.path.split("service=")[1].split("&")[0] if "service=" in self.path else None
            threading.Thread(target=generate, args=(1, svc), daemon=True).start()
            return self._send(200, '{"status":"started"}', "application/json")
        rows = []
        for f in films():
            s = f["script"]
            parts = "".join(
                f'<details><summary>جزء {p["n"]}: {html.escape(" / ".join(d["speaker"] + ": " + d["line"] for d in p.get("dialogue", [])) or "—")}</summary>'
                f'<pre>{html.escape(f["flow_prompts"][i])}</pre></details>' for i, p in enumerate(s["parts"]))
            voices = "<br>".join(f"<b>{html.escape(k)}</b>: {html.escape(v)}" for k, v in f["voices"].items())
            rows.append(f'<section><h2>{html.escape(s.get("title",""))}</h2><p>{html.escape(s.get("logline",""))}</p>'
                        f'<p class=m>{f["id"]} · {f["service"]} · {f["set"]} · {f["style"]} · {f["status"]}</p>'
                        f'<p class=m>{voices}</p>{parts}</section>')
        page = ('<!doctype html><html lang=ar dir=rtl><meta charset=utf-8><meta name=viewport content="width=device-width">'
                '<title>استوديو أكسجين</title><style>body{font-family:system-ui;background:#0b1220;color:#e2e8f0;max-width:900px;margin:auto;padding:16px}'
                'section{background:#111a2e;border-radius:12px;padding:14px;margin:12px 0}pre{white-space:pre-wrap;direction:ltr;text-align:left;font-size:12px;background:#0b1220;padding:8px;border-radius:8px}'
                '.m{color:#94a3b8;font-size:13px}a{color:#38bdf8}</style><h1>🎬 استوديو أكسجين</h1>'
                '<p><a href="/api/new">➕ سكربت جديد</a> · <a href="/api/new?service=washing">غسيل</a> · <a href="/api/new?service=cold_room">غرف تبريد</a> · '
                '<a href="/api/new?service=ice_maker">آيس ميكر</a> · <a href="/api/new?service=warehouse">مستودعات</a> · <a href="/api/new?service=installation">تركيب</a></p>'
                + ("".join(rows) or "<p>لسه مفيش سكربتات.</p>"))
        self._send(200, page, "text/html; charset=utf-8")


sync()
if not films():  # أول تشغيل: سكربت تجربة فورًا
    threading.Thread(target=generate, args=(1,), daemon=True).start()
threading.Thread(target=loop, daemon=True).start()
print("studio on :8000", flush=True)
ThreadingHTTPServer(("0.0.0.0", 8000), H).serve_forever()
