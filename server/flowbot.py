# مشغّل Google Flow الأوتوماتيك — بيشتغل جوّه حاوية الكروم على السيرفر (مكتبات بايثون العادية بس).
# - بروفايل أتمتة منفصل (/config/profiles/flow-bot) منسوخ من جلسة كروم السيرفر الأساسية، علشان جوجل يفضل داخل
#   وكروم يسمح بالتحكم (كروم بيمنع التحكم في البروفايل الافتراضي).
# - بيكلّم الكروم عن طريق CDP على 127.0.0.1:9222.
import os, json, time, base64, socket, struct, shutil, subprocess, urllib.request, threading, re

PORT = 9222
SRC = "/config/.config/chromium"            # جلسة كروم السيرفر الأساسية (اللي علي سجّل فيها)
BOT = "/config/profiles/flow-bot"
LOG = []


def log(*a):
    s = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    LOG.append(s); del LOG[:-300]
    print("[flowbot]", s, flush=True)


# ---------- websocket صغير (RFC 6455) ----------
class WS:
    def __init__(self, url):
        m = re.match(r"ws://([^/:]+):(\d+)(/.*)", url)
        self.s = socket.create_connection((m.group(1), int(m.group(2))), timeout=60)
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall((f"GET {m.group(3)} HTTP/1.1\r\nHost: {m.group(1)}:{m.group(2)}\r\nUpgrade: websocket\r\n"
                        f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            buf += self.s.recv(4096)
        self.rest = buf.split(b"\r\n\r\n", 1)[1]

    def _read(self, n):
        while len(self.rest) < n:
            c = self.s.recv(1 << 20)
            if not c: raise ConnectionError("ws closed")
            self.rest += c
        d, self.rest = self.rest[:n], self.rest[n:]
        return d

    def send(self, text):
        b = text.encode(); hdr = bytearray([0x81]); mask = os.urandom(4)
        n = len(b)
        if n < 126: hdr.append(0x80 | n)
        elif n < 65536: hdr.append(0x80 | 126); hdr += struct.pack(">H", n)
        else: hdr.append(0x80 | 127); hdr += struct.pack(">Q", n)
        self.s.sendall(bytes(hdr) + mask + bytes(x ^ mask[i % 4] for i, x in enumerate(b)))

    def recv(self):
        msg = b""
        while True:
            h = self._read(2); fin = h[0] & 0x80; op = h[0] & 0x0F; n = h[1] & 0x7F
            if n == 126: n = struct.unpack(">H", self._read(2))[0]
            elif n == 127: n = struct.unpack(">Q", self._read(8))[0]
            data = self._read(n)
            if op == 9: continue
            msg += data
            if fin: return msg.decode("utf-8", "replace")


class CDP:
    def __init__(self, ws_url):
        self.ws = WS(ws_url); self.i = 0

    def call(self, method, params=None, timeout=120):
        self.i += 1; mid = self.i
        self.ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
        end = time.time() + timeout
        while time.time() < end:
            r = json.loads(self.ws.recv())
            if r.get("id") == mid:
                if "error" in r: raise RuntimeError(str(r["error"]))
                return r.get("result", {})
        raise TimeoutError(method)

    def js(self, expr, timeout=120):
        r = self.call("Runtime.evaluate", {"expression": expr, "awaitPromise": True, "returnByValue": True}, timeout)
        if r.get("exceptionDetails"): raise RuntimeError(str(r["exceptionDetails"])[:300])
        return r.get("result", {}).get("value")


# ---------- الكروم ----------
PROC = None


def _http(path):
    return json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}{path}", timeout=10))


def browser_up():
    try: _http("/json/version"); return True
    except Exception: return False


def start_browser(chrome_bin, env):
    global PROC
    if browser_up(): return True
    if not os.path.exists(os.path.join(BOT, "Default")):
        if not os.path.exists(SRC):
            log("مفيش جلسة كروم أساسية في", SRC); return False
        log("بنسخ جلسة جوجل من كروم السيرفر للبروفايل الآلي…")
        shutil.copytree(SRC, BOT, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("Singleton*", "*.lock", "lockfile", "Cache", "Code Cache", "GPUCache", "Service Worker"))
    for f in ("SingletonLock", "SingletonCookie", "SingletonSocket"):
        try: os.remove(os.path.join(BOT, f))
        except Exception: pass
    # استنى شاشة السيرفر (Wayland) تقوم — الكروم بيقع لو اتفتح قبلها
    for _ in range(90):
        if os.path.exists("/config/.XDG/wayland-0"): break
        time.sleep(1)
    env = dict(env)
    if os.path.exists("/config/.XDG/wayland-0"):
        env["WAYLAND_DISPLAY"] = "wayland-0"; env.setdefault("XDG_RUNTIME_DIR", "/config/.XDG")
    base = [chrome_bin, f"--user-data-dir={BOT}", f"--remote-debugging-port={PORT}", "--remote-allow-origins=*",
            "--no-first-run", "--no-default-browser-check", "--lang=ar", "--window-size=1600,950"]
    for extra in ([], ["--headless=new", "--no-sandbox", "--disable-gpu"]):
        PROC = subprocess.Popen(base + extra + ["https://flow.google.com/"], env=env, stdout=subprocess.DEVNULL,
                                stderr=open("/config/flowbot-chrome.log", "a"))
        for _ in range(45):
            time.sleep(1)
            if browser_up(): log("الكروم الآلي شغال", "(headless)" if extra else "(على الشاشة)"); return True
        try: PROC.kill()
        except Exception: pass
        try: log("كروم وقع:", open("/config/flowbot-chrome.log").read()[-600:].replace("\n", " | "))
        except Exception: pass
    log("الكروم الآلي ما اشتغلش"); return False


def page():
    tabs = [t for t in _http("/json") if t.get("type") == "page"]
    for t in tabs:
        if "flow.google.com" in t.get("url", ""): return CDP(t["webSocketDebuggerUrl"])
    return CDP(tabs[0]["webSocketDebuggerUrl"])


def goto(c, url, wait=6):
    c.call("Page.navigate", {"url": url}); time.sleep(wait)


def status(c):
    return c.js("""(()=>({url:location.href, title:document.title,
      signedIn: !/accounts\\.google\\.com|signin|ServiceLogin/.test(location.href) && !!document.querySelector('img[src*="googleusercontent"],[aria-label*="حساب Google"],[aria-label*="Google Account"]'),
      credits: (document.body.innerText.match(/(\\d+)\\s*وحدة/)||[])[1]||null}))()""")


# ---------- وكيل Flow ----------
JS_SEND = """(async (txt)=>{
  const box=[...document.querySelectorAll('[contenteditable="true"],textarea')].find(e=>/ما المطلوب|What do you want/.test(e.getAttribute('aria-label')||e.getAttribute('placeholder')||e.innerText||''))
            || [...document.querySelectorAll('[contenteditable="true"]')].pop();
  if(!box) return 'no-box';
  box.focus(); document.execCommand('selectAll'); document.execCommand('insertText', false, txt);
  await new Promise(r=>setTimeout(r,500));
  const btn=[...document.querySelectorAll('button')].find(b=>/بدء الإنشاء|إرسال|Send|arrow_forward/.test((b.getAttribute('aria-label')||'')+b.innerText) && !b.disabled);
  if(btn){btn.click(); return 'sent-btn';}
  box.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',code:'Enter',keyCode:13,bubbles:true})); return 'sent-enter';
})(%s)"""

JS_APPROVE = """(()=>{const b=[...document.querySelectorAll('button,[role=button],div')].find(e=>/^\\s*(check\\s*)?(الموافقة دائمًا في المشروع|Always approve)/.test(e.innerText||'') && e.offsetParent);
  if(b){b.click(); return 'approved-always';}
  const c=[...document.querySelectorAll('button,[role=button]')].find(e=>/^\\s*(check\\s*)?(موافقة|Approve)\\s*$/.test(e.innerText||'') && e.offsetParent);
  if(c){c.click(); return 'approved';} return null;})()"""

JS_BUSY = """(()=>!!document.querySelector('button[aria-label*="إيقاف"],button[aria-label*="Stop"]') || /%\\d+|\\d+%/.test([...document.querySelectorAll('main *')].map(e=>e.childElementCount?'':e.innerText).join(' ')))()"""

JS_LAST_REPLY = """(()=>{const t=document.body.innerText; return t.slice(-1500);})()"""


def agent(c, text, wait_max=900):
    log("→ للوكيل:", text[:120].replace("\n", " "))
    log("  ", c.js(JS_SEND % json.dumps(text)))
    t0 = time.time(); idle = 0
    while time.time() - t0 < wait_max:
        time.sleep(8)
        a = c.js(JS_APPROVE)
        if a: log("  موافقة:", a); idle = 0; continue
        if c.js(JS_BUSY): idle = 0; continue
        idle += 1
        if idle >= 3: break
    reply = c.js(JS_LAST_REPLY) or ""
    log("  ← الوكيل:", reply[-300:].replace("\n", " "))
    return reply


def new_project(c, title):
    goto(c, "https://flow.google.com/", 6)
    r = c.js("""(()=>{const b=[...document.querySelectorAll('button')].find(b=>/مشروع جديد|New project/.test(b.innerText)); if(b){b.click(); return true} return false})()""")
    time.sleep(6)
    url = c.js("location.href")
    log("مشروع جديد:", r, url)
    return url


def run_film(film, model="Veo 3.1 - Fast"):
    """يولّد أجزاء الفيلم واحد ورا التاني في مشروع Flow جديد، ويضيفهم لمشهد واحد."""
    c = page()
    st = status(c); log("الحالة:", st)
    if not st or not st.get("signedIn"):
        log("جوجل مش داخل في البروفايل الآلي — محتاج نسخ الجلسة من جديد"); return {"ok": False, "why": "not-signed-in", "status": st}
    purl = new_project(c, film["id"])
    sc = film["script"]
    voices = "; ".join(f"{k}: {v}" for k, v in film["voices"].items())
    agent(c, f"Project: «{sc.get('title','')}». Create the recurring characters first as images (Nano Banana 2.1, 9:16) exactly as described, "
             f"and keep them for every video: {film['flow_prompts'][0].split('SAME LOCATION')[0]}. Fixed voices for the whole film: {voices}.")
    for i, p in enumerate(film["flow_prompts"]):
        how = "Start a new scene called " + film["id"] if i == 0 else "Continue the SAME scene from the last frame of the previous clip and add it to the same scene"
        agent(c, f"{how}. Generate ONE 8-second video with {model}, vertical 9:16, 1 result. {p}")
    return {"ok": True, "project": purl}


def selftest(chrome_bin, env):
    try:
        if start_browser(chrome_bin, env):
            c = page(); goto(c, "https://flow.google.com/", 8)
            log("اختبار الدخول:", status(c))
    except Exception as e:
        log("selftest error:", e)
