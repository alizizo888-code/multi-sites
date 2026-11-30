# يسحب app_v4.py من GitHub كل دقيقة ويعيد تشغيل اللوحة لو اتغير
import os, sys, time, subprocess, urllib.request, hashlib
URL = os.environ.get("CODE_URL", "https://raw.githubusercontent.com/alizizo888-code/multi-sites/main/local/app_v4.py")
DST = "/app/app.py"
def fetch():
    try:
        with urllib.request.urlopen(URL + "?t=%d" % time.time(), timeout=30) as r:
            return r.read()
    except Exception as e:
        print("fetch error:", e, flush=True); return None
proc, cur = None, None
while True:
    data = fetch()
    if data and b"HTML_CONTENT" in data:
        h = hashlib.sha256(data).hexdigest()
        if h != cur:
            os.makedirs("/app", exist_ok=True)
            open(DST, "wb").write(data)
            if proc: proc.terminate(); proc.wait(10)
            proc = subprocess.Popen([sys.executable, "-u", DST]); cur = h
            print("started version", h[:8], flush=True)
    if proc and proc.poll() is not None:
        proc = subprocess.Popen([sys.executable, "-u", DST]); print("restarted after crash", flush=True)
    time.sleep(60)
