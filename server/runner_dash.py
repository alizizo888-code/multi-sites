# serves dashboard/index.html from GitHub (refreshed every minute)
import time, threading, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
URL = "https://raw.githubusercontent.com/alizizo888-code/multi-sites/main/dashboard/index.html"
page = [b"loading..."]
def loop():
    while True:
        try:
            with urllib.request.urlopen(URL + "?t=%d" % time.time(), timeout=30) as r: page[0] = r.read()
        except Exception as e: print("fetch error", e, flush=True)
        time.sleep(60)
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.end_headers(); self.wfile.write(page[0])
threading.Thread(target=loop, daemon=True).start()
ThreadingHTTPServer(("0.0.0.0", 8000), H).serve_forever()
