# -*- coding: utf-8 -*-
"""
نظام المواقع المتعددة - الإصدار 4
- حسابات متعددة المنصات: Gmail / Google / Facebook / TikTok / WhatsApp / Instagram / أخرى
- بروفايل متصفح منفصل لكل حساب
- حقول إضافية حرة + ملاحظات + ملفات مرفقة لكل حساب
- متوافق مع ملف accounts_permanent.json القديم (بيتحول تلقائياً)
"""
import os
import re
import json
import base64
import random
import shutil
import subprocess
import platform
import webbrowser
import threading
import time
import urllib.parse
import urllib.request
import urllib.error
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

# المشروع = نفس فولدر السكربت
# SERVER_MODE=1 على الـ VPS: البيانات في DATA_DIR والبروفايلات في كروم السيرفر
SERVER_MODE = os.environ.get("SERVER_MODE") == "1"
PROFILES_URL = os.environ.get("PROFILES_URL", "https://profiles.vps.oxygen11.com")
LAUNCHER_URL = os.environ.get("LAUNCHER_URL", "")
LAUNCHER_TOKEN = os.environ.get("LAUNCHER_TOKEN", "")
PROJECT_ROOT = os.environ.get("DATA_DIR") or os.path.dirname(os.path.abspath(__file__))
PROFILES_DIR = os.path.join(PROJECT_ROOT, "chrome_profiles")
FILES_DIR = os.path.join(PROJECT_ROOT, "account_files")
DATA_FILE = os.path.join(PROJECT_ROOT, "accounts_permanent.json")
for d in (PROFILES_DIR, FILES_DIR):
    os.makedirs(d, exist_ok=True)

LOCK = threading.Lock()

# مزامنة الكمبيوتر مع السيرفر: ملف sync_config.json جنب البرنامج (مش بيترفع على GitHub)
SYNC_FILE = os.path.join(PROJECT_ROOT, "sync_config.json")
SYNC_STATUS = {"last": "", "error": "", "enabled": False}


def sync_cfg():
    try:
        with open(SYNC_FILE, "r", encoding="utf-8") as f:
            c = json.load(f)
        if c.get("url") and c.get("user") and c.get("password"):
            return c
    except Exception:
        pass
    return None


def now_iso():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def merge_lists(a, b):
    """دمج قائمتين حسب id — الأحدث updated_at يكسب (والحذف بيتسجل deleted)."""
    out = {}
    for acc in list(a) + list(b):
        if not isinstance(acc, dict) or not acc.get("id"):
            continue
        cur = out.get(acc["id"])
        if cur is None or (acc.get("updated_at") or "") > (cur.get("updated_at") or ""):
            out[acc["id"]] = acc
    return list(out.values())

DEFAULT_PROXY_POOL = [
    "http://185.199.229.156:7492",
    "http://198.23.239.134:6540",
    "http://207.244.217.165:6712",
    "http://64.225.8.117:9994",
    "http://167.172.189.17:8080",
    "http://51.158.154.173:8888",
]

PLATFORMS = ["gmail", "google", "facebook", "tiktok", "whatsapp", "instagram", "other"]


def safe_id(text):
    return re.sub(r"[^a-zA-Z0-9]", "_", text or "")[:80] or "acc_%d" % int(time.time() * 1000)


def safe_name(name):
    name = os.path.basename(name or "file")
    name = re.sub(r'[\\/:*?"<>|]', "_", name).strip() or "file"
    return name[:150]


def normalize(acc):
    """يحول السجل القديم (gmail فقط) للشكل الجديد ويكمّل الحقول الناقصة."""
    acc = dict(acc)
    acc.setdefault("platform", "gmail")
    acc.setdefault("login", acc.get("email", ""))
    acc.setdefault("email", acc.get("login", "") if "@" in acc.get("login", "") else "")
    acc.setdefault("label", "")
    acc.setdefault("password", "")
    acc.setdefault("recovery", "")
    acc.setdefault("phone", "")
    acc.setdefault("codes", [])
    acc.setdefault("notes", "")
    acc.setdefault("fields", [])        # [{k:"", v:""}]
    acc.setdefault("files", [])         # أسماء الملفات المرفقة
    acc.setdefault("is_active", False)
    acc.setdefault("proxy", "")
    acc.setdefault("chrome_profile", "")   # اسم البروفايل في كروم السيرفر
    if not acc.get("id"):
        acc["id"] = safe_id(acc["platform"] + "_" + acc["login"])
    return acc


def load_data():
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, list):
            data = []
    except Exception:
        data = []
    return [normalize(a) for a in data]


def save_data(data):
    tmp = DATA_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, DATA_FILE)


# ---------- النسخ الاحتياطية: عند كل تشغيل + كل 6 ساعات، بنحتفظ بآخر 40 ----------
BACKUP_DIR = os.path.join(PROJECT_ROOT, "backups")
os.makedirs(BACKUP_DIR, exist_ok=True)


def make_backup(tag="auto"):
    if not os.path.exists(DATA_FILE):
        return None
    name = time.strftime("accounts_%Y-%m-%d_%H-%M-%S") + f"_{tag}.json"
    shutil.copy2(DATA_FILE, os.path.join(BACKUP_DIR, name))
    files = sorted(f for f in os.listdir(BACKUP_DIR) if f.endswith(".json") and "_0000_" not in f)
    for old in files[:-40]:
        try:
            os.remove(os.path.join(BACKUP_DIR, old))
        except Exception:
            pass
    return name


def backup_loop():
    while True:
        time.sleep(6 * 3600)
        try:
            make_backup("6h")
        except Exception as e:
            print("backup error:", e, flush=True)


# نسخة احتياطية مرة واحدة قبل أول تحويل
if os.path.exists(DATA_FILE) and not os.path.exists(DATA_FILE + ".v3_backup"):
    shutil.copy2(DATA_FILE, DATA_FILE + ".v3_backup")
# النسخة القديمة (قبل v4) تظهر في قائمة النسخ الاحتياطية علشان تقدر ترجع منها
_v3 = DATA_FILE + ".v3_backup"
if os.path.exists(_v3) and not os.path.exists(os.path.join(BACKUP_DIR, "accounts_0000_v3_original.json")):
    shutil.copy2(_v3, os.path.join(BACKUP_DIR, "accounts_0000_v3_original.json"))
if not os.path.exists(DATA_FILE):
    save_data([])
else:
    make_backup("start")
    save_data(load_data())


def get_chrome():
    if platform.system() == "Windows":
        for p in [
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        ]:
            if os.path.exists(p):
                return p
    elif platform.system() == "Darwin":
        return "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    return "google-chrome"


def setup_arabic_profile(profile_path):
    default_dir = os.path.join(profile_path, "Default")
    os.makedirs(default_dir, exist_ok=True)
    pref_file = os.path.join(default_dir, "Preferences")
    prefs = {}
    if os.path.exists(pref_file):
        try:
            with open(pref_file, "r", encoding="utf-8") as f:
                prefs = json.load(f)
        except Exception:
            prefs = {}
    prefs.setdefault("intl", {})
    prefs["intl"]["accept_languages"] = "ar,ar-SA,en"
    prefs["intl"]["selected_languages"] = "ar"
    try:
        with open(pref_file, "w", encoding="utf-8") as f:
            json.dump(prefs, f, ensure_ascii=False)
    except Exception:
        pass


HTML_CONTENT = r"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="UTF-8">
<title>🛡️ نظام المواقع المتعددة - مؤسسة أكسجين</title>
<style>
*{box-sizing:border-box;font-family:Tahoma,'Segoe UI',Arial,sans-serif}
body{background:#080c16;color:#f1f5f9;margin:0;padding:20px}
.wrapper{max-width:1450px;margin:auto}
.header{display:flex;justify-content:space-between;align-items:center;background:#0f172a;padding:16px 22px;border-radius:10px;border:1px solid #1e293b;margin-bottom:16px;flex-wrap:wrap;gap:10px}
.corp{font-size:13px;color:#38bdf8;font-weight:bold;margin-top:4px}
.badges{display:flex;gap:8px;flex-wrap:wrap}
.badge{background:#2563eb;color:#fff;padding:6px 12px;border-radius:20px;font-weight:bold;font-size:12px}
.tabs{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:14px}
.tab{background:#0f172a;border:1px solid #334155;color:#cbd5e1;padding:8px 14px;border-radius:20px;cursor:pointer;font-size:13px;font-weight:bold}
.tab.on{background:#2563eb;border-color:#60a5fa;color:#fff}
.bar{display:flex;gap:10px;margin-bottom:14px;flex-wrap:wrap}
input,select,textarea{background:#020617;border:1px solid #334155;border-radius:8px;padding:9px 12px;color:#e2e8f0;font-size:13px;outline:none}
input:focus,select:focus,textarea:focus{border-color:#38bdf8}
.search{flex:2;min-width:240px}
.panel{background:#0f172a;padding:16px;border-radius:10px;border:1px solid #1e293b;margin-bottom:16px}
.panel h3{margin:0 0 10px;font-size:15px;color:#38bdf8}
.grid2{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:8px}
textarea{width:100%;min-height:80px;font-family:monospace;resize:vertical}
.btn{background:#2563eb;color:#fff;border:none;padding:8px 14px;border-radius:6px;cursor:pointer;font-weight:bold;font-size:12px}
.btn:hover{opacity:.88}
.g{background:#059669}.r{background:#dc2626}.d{background:#334155}.p{background:#7c3aed}.v{background:#8b5cf6}
.mini{background:#1e293b;color:#cbd5e1;border:1px solid #334155;padding:3px 8px;border-radius:4px;font-size:11px;cursor:pointer}
.mini.copied{background:#059669;color:#fff}.mini.used{text-decoration:line-through;opacity:.45}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(430px,1fr));gap:14px}
.card{background:#0f172a;border:2px solid #1e293b;border-radius:10px;padding:14px;border-top-width:5px}
.card.act{box-shadow:0 0 12px rgba(16,185,129,.25)}
.top{display:flex;justify-content:space-between;align-items:center;gap:8px;border-bottom:1px solid #1e293b;padding-bottom:8px;margin-bottom:8px}
.ttl{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.plat{padding:3px 9px;border-radius:12px;font-size:11px;font-weight:bold;color:#fff}
.login{color:#38bdf8;font-weight:bold;font-size:13px;direction:ltr;word-break:break-all}
.lbl{color:#fbbf24;font-size:12px}
.st{padding:3px 9px;border-radius:12px;font-size:11px;font-weight:bold;cursor:pointer}
.st.on{background:#059669}.st.off{background:#334155;color:#94a3b8}
.row{display:flex;justify-content:space-between;align-items:center;background:#020617;padding:6px 10px;border-radius:6px;margin-bottom:4px;font-size:12px;gap:6px}
.row code{color:#fbbf24;direction:ltr;word-break:break-all}
.sec{margin-top:8px;background:#020617;padding:8px;border-radius:6px;border:1px solid #1e293b}
.sl{font-size:11px;color:#94a3b8;font-weight:bold;margin-bottom:6px;display:flex;justify-content:space-between}
.svc{display:grid;grid-template-columns:1fr 1fr;gap:5px}
.sbtn{background:#1e293b;color:#e2e8f0;border:1px solid #334155;font-size:11px;padding:6px;border-radius:5px;cursor:pointer}
.sbtn:hover{border-color:#38bdf8;color:#38bdf8}
.codes{display:flex;flex-wrap:wrap;gap:4px}
.vpn{font-size:11px;font-family:monospace;direction:ltr;color:#94a3b8}
.acts{display:flex;gap:6px;margin-top:10px;border-top:1px solid #1e293b;padding-top:8px;flex-wrap:wrap}
.acts .btn{flex:1;min-width:110px}
.x{background:transparent;color:#ef4444;border:none;cursor:pointer;font-size:15px}
.file{display:flex;justify-content:space-between;align-items:center;font-size:12px;padding:3px 0}
.file a{color:#38bdf8;text-decoration:none;direction:ltr}
.modal{position:fixed;inset:0;background:rgba(0,0,0,.7);display:none;align-items:center;justify-content:center;z-index:9}
.modal.show{display:flex}
.mbox{background:#0f172a;border:1px solid #334155;border-radius:12px;padding:18px;width:min(720px,95vw);max-height:90vh;overflow:auto}
.frow{display:flex;gap:6px;margin-bottom:6px}.frow input{flex:1}
.hint{font-size:11px;color:#64748b;margin-top:6px;line-height:1.7}
</style>
</head>
<body>
<div class="wrapper">
  <div class="header">
    <div>
      <h2 style="margin:0">🛡️ نظام المواقع المتعددة والبروفايلات</h2>
      <div class="corp">إحدى مشروعات مؤسسة أكسجين للصيانة والمقاولات العامة</div>
    </div>
    <div class="badges" id="badges"></div>
  </div>

  <div class="tabs" id="tabs"></div>

  <div class="bar">
    <input id="q" class="search" placeholder="🔍 بحث (إيميل، رقم، اسم، ملاحظة...)" oninput="render()">
    <select id="stf" onchange="render()">
      <option value="all">كل الحالات</option>
      <option value="active">المفعلة ✔</option>
      <option value="pending">غير المفعلة ⏳</option>
    </select>
    <button class="btn g" style="font-size:14px;padding:10px 18px" onclick="quickAdd('gmail')">📧 ➕ جيميل جديد</button>
    <button class="btn g" onclick="openEditor()">➕ إضافة حساب</button>
    <button class="btn" style="background:#dc2626;font-size:14px;padding:10px 18px" onclick="openYT()">📺 مركز يوتيوب</button>
    <button class="btn d" onclick="exportData()">📥 تصدير نسخة</button>
    <button class="btn d" onclick="showTrash()">♻️ المحذوفات</button>
    <button class="btn d" onclick="showBackups()">🗄️ النسخ الاحتياطية</button>
    <button class="btn d" onclick="document.getElementById('imp').click()">📤 استيراد نسخة</button>
    <input type="file" id="imp" accept=".json" style="display:none" onchange="importFile(event)">
  </div>

  <div class="panel">
    <h3>⚡ إضافة جماعية (سطر لكل حساب)</h3>
    <div class="bar" style="margin-bottom:8px">
      <select id="bulkPlat"></select>
      <span class="hint" style="margin:0">الصيغة: <b>الدخول (إيميل/رقم/يوزر)</b> &nbsp; <b>الباسورد</b> &nbsp; [إيميل استرداد] &nbsp; [أكواد 8 أرقام]</span>
    </div>
    <textarea id="bulk" placeholder="example@gmail.com  Pass123  recovery@mail.com  1234 5678
+966500000000  Pass456
my_tiktok_user  Pass789"></textarea>
    <div style="margin-top:8px;display:flex;gap:8px">
      <button class="btn g" onclick="bulkSave()">💾 حفظ الحسابات</button>
      <button class="btn r" onclick="wipeAll()">🗑️ مسح الكل</button>
    </div>
  </div>

  <div class="cards" id="cards"></div>
</div>

<!-- نافذة إضافة / تعديل -->
<div class="modal" id="modal">
  <div class="mbox">
    <h3 style="margin-top:0;color:#38bdf8" id="mTitle">إضافة حساب</h3>
    <div class="grid2">
      <select id="f_platform"></select>
      <input id="f_label" placeholder="اسم مميز (مثلاً: عميل جدة / واتساب الشركة)">
      <input id="f_login" placeholder="الدخول: إيميل / رقم / يوزرنيم *" dir="ltr">
      <input id="f_password" placeholder="الباسورد" dir="ltr">
      <input id="f_recovery" placeholder="إيميل الاسترداد" dir="ltr">
      <input id="f_phone" placeholder="رقم الموبايل المربوط" dir="ltr">
      <input id="f_proxy" placeholder="بروكسي (اختياري) http://ip:port" dir="ltr">
      <input id="f_chrome_profile" placeholder="اسم البروفايل في كروم السيرفر">
    </div>
    <div style="margin-top:8px">
      <input id="f_codes" placeholder="أكواد الأمان (افصل بمسافة أو فاصلة)" dir="ltr" style="width:100%">
    </div>
    <div style="margin-top:8px">
      <textarea id="f_notes" placeholder="ملاحظات / أي داتا تانية..."></textarea>
    </div>
    <div class="sec">
      <div class="sl"><span>حقول إضافية (أي بيانات: ID الإعلانات، رقم البيزنس، صفحة، تاريخ الميلاد...)</span>
        <a href="javascript:void(0)" style="color:#38bdf8" onclick="addFieldRow()">+ حقل</a></div>
      <div id="f_fields"></div>
    </div>
    <div style="margin-top:12px;display:flex;gap:8px">
      <button class="btn g" onclick="saveEditor()">💾 حفظ</button>
      <button class="btn d" onclick="closeEditor()">إلغاء</button>
    </div>
    <div class="hint">الملفات المرفقة بتتضاف من كارت الحساب بعد الحفظ (زرار 📎).</div>
  </div>
</div>

<input type="file" id="upl" multiple style="display:none" onchange="uploadFiles(event)">

<!-- مركز يوتيوب -->
<div class="modal" id="ytModal">
  <div class="mbox" style="width:min(1000px,96vw)">
    <div style="display:flex;justify-content:space-between;align-items:center">
      <h3 style="margin:0;color:#f87171">📺 مركز يوتيوب — نشر تلقائي (قناة واحدة في المرة)</h3>
      <button class="btn d" onclick="document.getElementById('ytModal').classList.remove('show')">✕ قفل</button>
    </div>
    <div id="ytWarn"></div>
    <div class="sec"><div class="sl"><span>1) القنوات المتربطة</span></div><div id="ytCh"></div></div>
    <div class="sec">
      <div class="sl"><span>2) أضف فيديوهات للطابور</span></div>
      <div class="grid2">
        <input id="ytTopic" placeholder="موضوع الفيديو (مثلاً: غسيل مكيف سبليت)">
        <select id="ytCity"><option>مكة</option><option>جدة</option></select>
        <select id="ytAcc"><option value="">توزيع تلقائي على القنوات</option></select>
        <select id="ytPriv"><option value="public">عام Public</option><option value="unlisted">غير مدرج</option><option value="private">خاص</option></select>
        <label style="font-size:12px"><input type="checkbox" id="ytShorts"> Shorts</label>
      </div>
      <div style="margin-top:8px"><input type="file" id="ytFiles" accept="video/*" multiple>
        <button class="btn g" onclick="ytUpload()">⬆️ رفع للطابور</button> <span id="ytProg" style="font-size:12px;color:#94a3b8"></span></div>
      <div class="hint">العنوان والوصف والهاشتاجات والتاجات بتتكتب أوتوماتيك وقت النشر. الموضوع بيساعد في دقتها.</div>
    </div>
    <div class="sec"><div class="sl"><span>3) الطابور والمنشور</span><span id="ytStat"></span></div><div id="ytQ"></div></div>
  </div>
</div>

<script>
const PLATS = {
  gmail:    {name:"Gmail",     ic:"📧", c:"#ea4335"},
  google:   {name:"Google",    ic:"🔵", c:"#4285f4"},
  facebook: {name:"فيسبوك",    ic:"📘", c:"#1877f2"},
  tiktok:   {name:"تيك توك",   ic:"🎵", c:"#111827"},
  whatsapp: {name:"واتساب",    ic:"💬", c:"#16a34a"},
  instagram:{name:"إنستجرام",  ic:"📸", c:"#c13584"},
  youtube:  {name:"يوتيوب",    ic:"📺", c:"#dc2626"},
  other:    {name:"أخرى",      ic:"🔐", c:"#64748b"}
};
const SERVICES = {
  gmail: [["🔑 دخول","https://accounts.google.com/signin?hl=ar"],["📧 Gmail","https://mail.google.com/?hl=ar"],
          ["📊 إعلانات Google","https://ads.google.com/?hl=ar"],["📈 Search Console","https://search.google.com/search-console?hl=ar"],
          ["📍 الخرائط","https://maps.google.com/?hl=ar"],["🏢 نشاطي التجاري","https://business.google.com/?hl=ar"],
          ["🎬 YouTube Studio","https://studio.youtube.com/"]],
  google: [["🔑 دخول","https://accounts.google.com/signin?hl=ar"],["👤 حسابي","https://myaccount.google.com/?hl=ar"],
          ["📊 إعلانات Google","https://ads.google.com/?hl=ar"],["📈 Search Console","https://search.google.com/search-console?hl=ar"],
          ["📍 الخرائط","https://maps.google.com/?hl=ar"],["🏢 نشاطي التجاري","https://business.google.com/?hl=ar"]],
  facebook:[["🔑 دخول فيسبوك","https://www.facebook.com/login"],["📢 مدير الإعلانات","https://adsmanager.facebook.com/"],
          ["💼 Business Suite","https://business.facebook.com/"],["📄 الصفحات","https://www.facebook.com/pages/?category=your_pages"]],
  tiktok: [["🔑 دخول تيك توك","https://www.tiktok.com/login"],["📢 TikTok Ads","https://ads.tiktok.com/"],
          ["🎬 Studio","https://www.tiktok.com/tiktokstudio"],["🛍️ Business Center","https://business.tiktok.com/"]],
  whatsapp:[["💬 واتساب ويب","https://web.whatsapp.com/"],["💼 WhatsApp Business","https://business.facebook.com/wa/manage/home/"]],
  instagram:[["🔑 دخول إنستجرام","https://www.instagram.com/accounts/login/"],["📊 الإحصائيات","https://www.instagram.com/accounts/insights/"]],
  youtube:[["🎬 YouTube Studio","https://studio.youtube.com/"],["📺 القناة","https://www.youtube.com/"]],
  other:  []
};

let all = [], curTab = "all", editId = null, uplId = null;

const esc = s => String(s ?? "").replace(/[&<>"']/g, m => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[m]));
const api = (u, body) => fetch(u, body === undefined ? {} : {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)}).then(r => r.json());

async function load(){ all = await api("/api/accounts"); render(); }
async function persist(){ await api("/api/save", all); render(); }

function copyTxt(btn, text){
  if(!text) return;
  navigator.clipboard ? navigator.clipboard.writeText(text) : (()=>{const t=document.createElement("textarea");t.value=text;document.body.appendChild(t);t.select();document.execCommand("copy");t.remove();})();
  const prev = btn.innerText; btn.classList.add("copied"); btn.innerText = "تم ✔";
  setTimeout(()=>{btn.classList.remove("copied"); btn.innerText = prev;}, 700);
}
function copyCode(btn, id, code){
  copyTxt(btn, code);
  const a = all.find(x => x.id === id); if(!a) return;
  a.used_codes = a.used_codes || [];
  if(!a.used_codes.includes(code)){ a.used_codes.push(code); api("/api/save", all); }
  setTimeout(()=>btn.classList.add("used"), 720);
}
function resetCodes(id){ const a = all.find(x => x.id === id); if(a){ a.used_codes = []; persist(); } }

function renderTabs(){
  const counts = {all: all.length};
  all.forEach(a => counts[a.platform] = (counts[a.platform]||0) + 1);
  let h = `<div class="tab ${curTab==='all'?'on':''}" onclick="setTab('all')">🗂️ الكل (${counts.all})</div>`;
  for(const k in PLATS) h += `<div class="tab ${curTab===k?'on':''}" onclick="setTab('${k}')">${PLATS[k].ic} ${PLATS[k].name} (${counts[k]||0})</div>`;
  document.getElementById("tabs").innerHTML = h;
  const act = all.filter(a => a.is_active).length;
  document.getElementById("badges").innerHTML =
    `<div class="badge">${all.length} حساب مسجل</div><div class="badge" style="background:#059669">${act} مفعل ✔</div>`;
}
function setTab(t){ curTab = t; render(); }

function render(){
  renderTabs();
  const q = document.getElementById("q").value.toLowerCase().trim();
  const sf = document.getElementById("stf").value;
  let list = all.filter(a => curTab === "all" || a.platform === curTab);
  if(q) list = list.filter(a => [a.login,a.label,a.email,a.phone,a.recovery,a.notes,...(a.fields||[]).map(f=>f.k+" "+f.v)].join(" ").toLowerCase().includes(q));
  if(sf === "active") list = list.filter(a => a.is_active);
  if(sf === "pending") list = list.filter(a => !a.is_active);

  const box = document.getElementById("cards");
  box.innerHTML = list.length ? "" : "<div style='color:#64748b'>لا توجد حسابات هنا.</div>";
  list.forEach(a => {
    const P = PLATS[a.platform] || PLATS.other;
    const used = a.used_codes || [];
    const id = esc(a.id);
    const row = (label, val) => val ? `<div class="row"><span>${label}: <code>${esc(val)}</code></span><button class="mini" data-c="${esc(val)}" onclick="copyTxt(this,this.dataset.c)">نسخ</button></div>` : "";
    const codes = (a.codes||[]).length
      ? a.codes.map(c => `<button class="mini ${used.includes(c)?'used':''}" data-c="${esc(c)}" onclick="copyCode(this,'${id}',this.dataset.c)">${esc(c)}</button>`).join("")
      : "<span style='color:#64748b;font-size:11px'>لا توجد أكواد</span>";
    const fields = (a.fields||[]).filter(f => f.k || f.v).map(f => row(esc(f.k) || "حقل", f.v)).join("");
    const files = (a.files||[]).map(n => `<div class="file"><a href="/files/${encodeURIComponent(a.id)}/${encodeURIComponent(n)}" target="_blank">📄 ${esc(n)}</a>
        <span><button class="mini" data-n="${esc(n)}" onclick="openFolder('${id}')">📂</button>
        <button class="mini" style="color:#ef4444" data-n="${esc(n)}" onclick="delFile('${id}',this.dataset.n)">✕</button></span></div>`).join("")
      || "<span style='color:#64748b;font-size:11px'>لا توجد ملفات</span>";
    const svc = (SERVICES[a.platform]||[]).map(s => `<button class="sbtn" onclick="openSvc('${id}','${s[1]}')">${s[0]}</button>`).join("");
    const hasVpn = a.proxy && !a.proxy.includes("Direct");

    const card = document.createElement("div");
    card.className = "card" + (a.is_active ? " act" : "");
    card.style.borderTopColor = P.c;
    card.innerHTML = `
      <div class="top">
        <div class="ttl">
          <span class="plat" style="background:${P.c}">${P.ic} ${P.name}</span>
          <span class="st ${a.is_active?'on':'off'}" onclick="toggle('${id}')">${a.is_active?'✔ مفعل':'⏳ قيد التفعيل'}</span>
          <span class="login">${esc(a.login)}</span>
          ${a.label ? `<span class="lbl">• ${esc(a.label)}</span>` : ""}
        </div>
        <div style="display:flex;gap:4px">
          <button class="mini" data-c="${esc(a.login)}" onclick="copyTxt(this,this.dataset.c)">نسخ</button>
          <button class="mini" onclick="openEditor('${id}')">✏️</button>
          <button class="x" onclick="delAcc('${id}')">✕</button>
        </div>
      </div>
      ${row("الباسورد", a.password)}${row("إيميل الاسترداد", a.recovery)}${row("الموبايل", a.phone)}${fields}
      ${a.notes ? `<div class="sec" style="white-space:pre-wrap;font-size:12px">📝 ${esc(a.notes)}</div>` : ""}
      ${svc ? `<div class="sec"><div class="sl"><span>خدمات ${P.name} (تفتح في بروفايل الحساب):</span></div><div class="svc">${svc}</div></div>` : ""}
      ${(a.codes||[]).length ? `<div class="sec"><div class="sl"><span>أكواد الأمان (المشطوب اتنسخ):</span><a href="javascript:void(0)" style="color:#38bdf8" onclick="resetCodes('${id}')">إعادة تعيين</a></div><div class="codes">${codes}</div></div>` : ""}
      <div class="sec"><div class="sl"><span>📎 الملفات المرفقة (${(a.files||[]).length})</span>
        <a href="javascript:void(0)" style="color:#38bdf8" onclick="pickFiles('${id}')">+ إضافة ملفات</a></div>${files}</div>
      <div class="sec" style="display:flex;justify-content:space-between;align-items:center">
        <span class="vpn">${hasVpn ? "🛡️ " + esc(a.proxy) : "⚠️ اتصال مباشر"}</span>
        <span><button class="mini" onclick="rotateIP('${id}')">🔄 تغيير IP</button>
        <button class="mini" onclick="clearProxy('${id}')">بدون بروكسي</button></span>
      </div>
      <div class="acts">
        ${["gmail","google","youtube"].includes(a.platform) ? `<button class="btn" style="background:${a.google_connected?'#059669':'#dc2626'}" onclick="YT?connectGoogle('${id}'):api('/api/youtube').then(r=>{YT=r;connectGoogle('${id}')})">${a.google_connected ? "✅ يوتيوب متربط" + (a.yt_channel? ": "+esc(a.yt_channel):"") : "🔗 ربط يوتيوب"}</button>` : ""}
        <button class="btn p" onclick="openSvc('${id}','')">🌐 فتح بروفايل الحساب</button>
        <button class="btn d" onclick="openSvc('${id}','https://whoer.net/ar')">🕵️ فحص الـ IP</button>
      </div>`;
    box.appendChild(card);
  });
}

function toggle(id){ const a = all.find(x => x.id === id); if(a){ a.is_active = !a.is_active; persist(); } }
function delAcc(id){
  if(!confirm("نقل الحساب لسلة المحذوفات؟")) return;
  api("/api/delete-account", {id}).then(load);
}
function wipeAll(){ if(confirm("نقل كل الحسابات لسلة المحذوفات؟ (تقدر ترجعها من «المحذوفات»)")) api("/api/wipe", {}).then(load); }
async function showTrash(){
  const t = await api("/api/trash");
  if(!t.length) return alert("سلة المحذوفات فاضية");
  const pick = prompt("اكتب رقم الحساب اللي ترجّعه:\n" + t.map((a,i)=>(i+1)+") "+a.login+" ["+a.platform+"]").join("\n"));
  const a = t[(+pick||0)-1]; if(a){ await api("/api/restore-account", {id:a.id}); load(); }
}
async function showBackups(){
  const b = await api("/api/backups");
  if(!b.length) return alert("لا توجد نسخ احتياطية بعد");
  const pick = prompt("اكتب رقم النسخة اللي ترجع منها (الحسابات بتتدمج، مفيش حاجة بتتمسح):\n" + b.slice(0,20).map((n,i)=>(i+1)+") "+n).join("\n"));
  const n = b[(+pick||0)-1]; if(n && confirm("استرجاع من " + n + "؟")){ await api("/api/backup-restore", {name:n}); load(); alert("تم الاسترجاع ✔"); }
}
async function rotateIP(id){ const r = await api("/api/rotate-ip", {id}); const a = all.find(x => x.id === id); if(a){ a.proxy = r.proxy; persist(); } }
function clearProxy(id){ const a = all.find(x => x.id === id); if(a){ a.proxy = ""; persist(); } }
async function openSvc(id, url){
  const a = all.find(x => x.id === id);
  if(a && !a.is_active){ a.is_active = true; await persist(); }
  const r = await api("/api/open-service", {id, url});
  if(r.status === "remote"){
    if(r.launched){ toast("✔ اتفتح كروم الحساب ده لوحده في شاشة السيرفر"); }
    else { try{ await navigator.clipboard.writeText(r.target || ""); }catch(_){}
      toast("⚠️ ما قدرتش أفتح كروم الحساب أوتوماتيك — اللينك اتنسخ"); }
    window.open(r.open, "oxy_profiles");
  }
}
function toast(t){ const d=document.createElement("div"); d.textContent=t;
  d.style.cssText="position:fixed;bottom:20px;left:20px;background:#7c3aed;color:#fff;padding:12px 16px;border-radius:8px;z-index:99;font-size:13px;max-width:420px";
  document.body.appendChild(d); setTimeout(()=>d.remove(),6000); }
function openFolder(id){ api("/api/open-folder", {id}); }

/* ---------- إضافة سريعة: حساب جديد = كروم منفصل جديد ---------- */
async function quickAdd(plat){
  const login = (prompt("اكتب الجيميل الجديد (أو أي اسم مميز للحساب):") || "").trim();
  if(!login) return;
  const id = (plat + "_" + login).replace(/[^a-zA-Z0-9]/g, "_");
  if(!all.find(a => a.id === id)){
    all.push({id, platform: plat, login, email: login.includes("@") ? login : "", label:"", password:"", recovery:"", phone:"",
              codes:[], notes:"", fields:[], files:[], is_active:false, proxy:""});
    await persist();
  }
  const signin = plat === "gmail" ? "https://accounts.google.com/signin?hl=ar" + (login.includes("@") ? "&Email=" + encodeURIComponent(login) : "") : "";
  openSvc(id, signin);
}

/* ---------- يوتيوب ---------- */
let YT = null;
async function openYT(){ document.getElementById("ytModal").classList.add("show"); await ytRefresh(); }
function ytBase(){ return (YT && !YT.server && YT.remote_url) ? YT.remote_url.replace(/\/$/, "") : ""; }
function connectGoogle(id){
  const base = ytBase();
  if(YT && !YT.server && !base){ alert("الربط بيتم على السيرفر — افتح اللوحة الأونلاين"); return; }
  window.open(base + "/oauth/start?id=" + encodeURIComponent(id), "_blank");
}
async function ytRefresh(){
  YT = await api("/api/youtube");
  const w = document.getElementById("ytWarn");
  if(!YT.server){
    w.innerHTML = `<div class="sec">النشر الأوتوماتيك شغال على السيرفر. <a style="color:#38bdf8" target="_blank" href="${esc(YT.remote_url||"https://accounts.vps.oxygen11.com")}">افتح مركز يوتيوب الأونلاين ↗</a></div>`;
  } else if(!YT.ready){
    w.innerHTML = `<div class="sec" style="border-color:#f59e0b">⚠️ ربط جوجل لسه مش متظبط على السيرفر.</div>`;
  } else w.innerHTML = "";
  const gm = all.filter(a => ["gmail","google","youtube"].includes(a.platform));
  document.getElementById("ytCh").innerHTML = gm.length ? gm.map(a => {
    const c = (YT.connected||{})[a.id];
    return `<div class="row"><span>${c ? "✅" : "⚪"} <b>${esc(a.login)}</b> ${c ? "— 📺 " + esc(c.channel_title || "بدون قناة") + " ("+esc(c.videos||0)+" فيديو)" : ""}</span>
      <span>${c ? `<button class="mini" onclick="api('/api/google-disconnect',{id:'${esc(a.id)}'}).then(ytRefresh)">فصل</button>` : ""}
      <button class="mini" style="background:#dc2626;color:#fff" onclick="connectGoogle('${esc(a.id)}')">${c ? "🔄 إعادة ربط" : "🔗 ربط جوجل/يوتيوب"}</button></span></div>`;
  }).join("") : "<span class='hint'>ضيف جيميل الأول من «📧 ➕ جيميل جديد»</span>";
  document.getElementById("ytAcc").innerHTML = '<option value="">توزيع تلقائي على القنوات</option>' +
    Object.entries(YT.connected||{}).map(([k,v]) => `<option value="${esc(k)}">${esc(v.channel_title||k)}</option>`).join("");
  const st = YT.status||{};
  document.getElementById("ytStat").textContent = `حد يومي ${YT.config.daily} • فاصل ${YT.config.gap} دقيقة • آخر فحص ${(st.last_run||"").slice(11,16)} ${st.last_result? "— "+st.last_result:""}`;
  const lab = {queued:"⏳ في الطابور", uploading:"⬆️ بيترفع", published:"✅ اتنشر", error:"❌ خطأ"};
  const q = (YT.queue||[]).slice().reverse();
  document.getElementById("ytQ").innerHTML = q.length ? q.map(v => `<div class="row" style="flex-wrap:wrap">
    <span>${lab[v.status]||v.status} • ${esc(v.title||v.topic)} ${v.shorts?"<b>[Shorts]</b>":""}
      ${v.video_id ? `<a style="color:#38bdf8" target="_blank" href="https://youtu.be/${esc(v.video_id)}">↗ ${esc(v.privacy_result||"")}</a>` : ""}
      ${v.hashtags ? "<span style='color:#94a3b8'>"+esc(v.hashtags.join(" "))+"</span>" : ""}
      ${v.error ? "<br><span style='color:#f87171;font-size:11px'>"+esc(v.error)+"</span>" : ""}</span>
    <span>${v.status==="error"?`<button class="mini" onclick="api('/api/yt-retry',{id:'${v.id}'}).then(ytRefresh)">إعادة</button>`:""}
      ${["queued","error"].includes(v.status)?`<button class="mini" style="color:#ef4444" onclick="api('/api/yt-delete',{id:'${v.id}'}).then(ytRefresh)">✕</button>`:""}</span></div>`).join("")
    : "<span class='hint'>الطابور فاضي</span>";
}
async function ytUpload(){
  if(YT && !YT.server){ window.open(YT.remote_url || "https://accounts.vps.oxygen11.com", "_blank"); return; }
  const fs = [...document.getElementById("ytFiles").files]; if(!fs.length) return alert("اختار فيديو");
  const base = "";
  for(const [i,f] of fs.entries()){
    document.getElementById("ytProg").textContent = `بيرفع ${i+1}/${fs.length}: ${f.name}...`;
    const q = new URLSearchParams({name:f.name, topic:document.getElementById("ytTopic").value, city:document.getElementById("ytCity").value,
      account:document.getElementById("ytAcc").value, privacy:document.getElementById("ytPriv").value, shorts:document.getElementById("ytShorts").checked?"1":"0"});
    await fetch(base + "/api/yt-upload?" + q, {method:"POST", body:f});
  }
  document.getElementById("ytProg").textContent = "تم ✔"; document.getElementById("ytFiles").value = ""; ytRefresh();
}

/* ---------- الإضافة الجماعية ---------- */
function bulkSave(){
  const raw = document.getElementById("bulk").value.trim(); if(!raw) return;
  const plat = document.getElementById("bulkPlat").value;
  const map = new Map(all.map(a => [a.id, a]));
  raw.split("\n").forEach(line => {
    line = line.trim(); if(!line) return;
    const emails = line.match(/[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+/g) || [];
    const codes = line.match(/\b\d{4}\s?\d{4}\b/g) || [];
    let clean = line;
    codes.forEach(c => clean = clean.replace(c, " "));
    const parts = clean.split(/[\s|;:,]+/).filter(Boolean);
    const login = parts[0]; if(!login) return;
    const rest = parts.slice(1).filter(p => p !== login);
    const recovery = rest.find(p => emails.includes(p)) || "";
    const password = rest.find(p => p !== recovery) || "";
    const phone = /^\+?\d{8,15}$/.test(login) ? login : "";
    const id = (plat + "_" + login).replace(/[^a-zA-Z0-9]/g, "_");
    const prev = map.get(id) || (plat === "gmail" ? map.get(login.replace(/[^a-zA-Z0-9]/g, "_")) : null);
    const rec = Object.assign({fields:[], files:[], notes:"", label:""}, prev || {}, {
      id: prev ? prev.id : id, platform: plat, login,
      email: login.includes("@") ? login : (prev && prev.email) || "",
      password: password || (prev && prev.password) || "",
      recovery: recovery || (prev && prev.recovery) || "",
      phone: phone || (prev && prev.phone) || "",
      codes: codes.length ? codes : (prev && prev.codes) || [],
      is_active: prev ? prev.is_active : false
    });
    map.set(rec.id, rec);
  });
  all = Array.from(map.values());
  document.getElementById("bulk").value = "";
  persist();
}

/* ---------- نافذة الإضافة/التعديل ---------- */
function addFieldRow(k="", v=""){
  const d = document.createElement("div"); d.className = "frow";
  d.innerHTML = `<input placeholder="اسم الحقل" value="${esc(k)}"><input placeholder="القيمة" value="${esc(v)}"><button class="mini" onclick="this.parentElement.remove()">✕</button>`;
  document.getElementById("f_fields").appendChild(d);
}
function openEditor(id){
  editId = id || null;
  const a = id ? all.find(x => x.id === id) : {platform: curTab !== "all" ? curTab : "gmail"};
  document.getElementById("mTitle").innerText = id ? "تعديل حساب" : "إضافة حساب";
  ["platform","label","login","password","recovery","phone","proxy","notes","chrome_profile"].forEach(k => document.getElementById("f_"+k).value = a[k] || "");
  document.getElementById("f_codes").value = (a.codes || []).join(" , ");
  document.getElementById("f_fields").innerHTML = "";
  (a.fields || []).forEach(f => addFieldRow(f.k, f.v));
  if(!(a.fields||[]).length) addFieldRow();
  document.getElementById("modal").classList.add("show");
}
function closeEditor(){ document.getElementById("modal").classList.remove("show"); }
function saveEditor(){
  const g = k => document.getElementById("f_"+k).value.trim();
  const login = g("login"); if(!login){ alert("لازم تكتب بيانات الدخول (إيميل / رقم / يوزر)"); return; }
  const plat = g("platform");
  const fields = [...document.querySelectorAll("#f_fields .frow")].map(r => ({k: r.children[0].value.trim(), v: r.children[1].value.trim()})).filter(f => f.k || f.v);
  const codes = g("codes").split(/[,\n]+/).map(s => s.trim()).filter(Boolean);
  const base = editId ? all.find(x => x.id === editId) : {id: (plat + "_" + login).replace(/[^a-zA-Z0-9]/g,"_") + "_" + Date.now().toString(36), files:[], is_active:false};
  Object.assign(base, {platform: plat, label: g("label"), login, email: login.includes("@") ? login : "",
    password: g("password"), recovery: g("recovery"), phone: g("phone"), proxy: g("proxy"), chrome_profile: g("chrome_profile"), notes: document.getElementById("f_notes").value, codes, fields});
  if(!editId) all.push(base);
  closeEditor(); persist();
}

/* ---------- الملفات ---------- */
function pickFiles(id){ uplId = id; const i = document.getElementById("upl"); i.value = ""; i.click(); }
async function uploadFiles(ev){
  const files = [...ev.target.files]; if(!files.length || !uplId) return;
  for(const f of files){
    if(f.size > 200*1024*1024){ alert("الملف كبير جداً: " + f.name); continue; }
    await fetch(`/api/upload?id=${encodeURIComponent(uplId)}&name=${encodeURIComponent(f.name)}`, {method:"POST", body:f});
  }
  load();
}
function delFile(id, name){ if(confirm("حذف الملف " + name + "؟")) api("/api/delete-file", {id, name}).then(load); }

/* ---------- تصدير / استيراد ---------- */
function exportData(){
  const blob = new Blob([JSON.stringify(all, null, 2)], {type:"application/json"});
  const a = document.createElement("a"); a.href = URL.createObjectURL(blob);
  a.download = "accounts_backup_" + new Date().toISOString().slice(0,10) + ".json"; a.click();
}
function importFile(ev){
  const f = ev.target.files[0]; if(!f) return;
  const r = new FileReader();
  r.onload = async e => {
    try{
      const arr = JSON.parse(e.target.result); if(!Array.isArray(arr)) throw 0;
      const map = new Map(all.map(a => [a.id, a]));
      arr.forEach(a => { if(a && (a.id || a.login || a.email)) map.set(a.id || (a.login||a.email).replace(/[^a-zA-Z0-9]/g,"_"), Object.assign(map.get(a.id)||{}, a)); });
      all = Array.from(map.values()); await persist(); await load();
      alert("تم الاستيراد ✔ (" + arr.length + " حساب)");
    }catch(_){ alert("الملف غير صالح."); }
  };
  r.readAsText(f);
}

window.onload = () => {
  const opts = Object.entries(PLATS).map(([k,p]) => `<option value="${k}">${p.ic} ${p.name}</option>`).join("");
  document.getElementById("bulkPlat").innerHTML = opts;
  document.getElementById("f_platform").innerHTML = opts;
  load();
  setInterval(async () => {
    if(document.getElementById("modal").classList.contains("show")) return;
    try{ const st = await api("/api/sync-status");
      const b = document.getElementById("syncB");
      if(b) b.innerHTML = st.enabled ? (st.error ? "⚠️ مزامنة: " + esc(st.error.slice(0,60)) : "🔄 متزامن مع السيرفر " + esc((st.last||"").slice(11,16))) : "";
    }catch(_){}
    load();
  }, 60000);
};
</script>
</body>
</html>"""


def esc_html(t):
    return str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def account_dir(acc_id):
    return os.path.join(FILES_DIR, safe_id(acc_id))


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _html(self, msg, code=200):
        page = ('<!doctype html><meta charset="utf-8"><body style="background:#080c16;color:#e2e8f0;font-family:Tahoma;'
                'direction:rtl;padding:40px;font-size:18px;line-height:2">' + msg +
                '<br><br><a style="color:#38bdf8" href="/">↩ رجوع للوحة الحسابات</a></body>').encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.end_headers()
        self.wfile.write(page)

    def _json(self, obj, code=200):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        if path in ("/", "/index.html"):
            data = HTML_CONTENT.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        elif path in ("/api/accounts", "/api/get-disk"):
            with LOCK:
                self._json([a for a in load_data() if not a.get("deleted")])
        elif path == "/api/raw":
            with LOCK:
                self._json(load_data())
        elif path == "/oauth/start":
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            acc_id = q.get("id", [""])[0]
            if not G_CLIENT_ID:
                return self._html("⚠️ ربط جوجل مش متظبط على السيرفر لسه (GOOGLE_CLIENT_ID).")
            hint = next((a.get("email") or a.get("login") for a in load_data() if a["id"] == acc_id), "")
            self.send_response(302)
            self.send_header("Location", google_auth_url(acc_id, hint if "@" in (hint or "") else ""))
            self.end_headers()
        elif path == "/oauth/callback":
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            acc_id, code = q.get("state", [""])[0], q.get("code", [""])[0]
            if not code:
                return self._html("❌ الربط اتلغى: " + esc_html(q.get("error", ["?"])[0]))
            try:
                tok = google_exchange(code)
                if not tok.get("refresh_token"):
                    return self._html("⚠️ جوجل ما بعتش صلاحية دائمة. افتح myaccount.google.com/permissions، شيل التطبيق، وجرّب الربط تاني.")
                info = {}
                try:
                    info = yt_channel_info(tok["access_token"])
                except Exception as e:
                    print("channel info error:", e, flush=True)
                with YT_LOCK:
                    tokens = _jload(TOKENS_FILE, {})
                    tokens[acc_id] = dict(info, refresh_token=tok["refresh_token"], scope=tok.get("scope", ""), connected_at=now_iso())
                    _jsave(TOKENS_FILE, tokens)
                with LOCK:
                    data = load_data()
                    for a in data:
                        if a["id"] == acc_id:
                            a["google_connected"] = True
                            a["yt_channel"] = info.get("channel_title", "")
                            a["updated_at"] = now_iso()
                    save_data(data)
                ch = info.get("channel_title") or "(الحساب ده لسه ملوش قناة — اعمل قناة من youtube.com وبعدين اربط تاني)"
                return self._html("✅ تم ربط الحساب بنجاح<br>قناة يوتيوب: <b>" + esc_html(ch) + "</b>")
            except urllib.error.HTTPError as e:
                return self._html("❌ خطأ من جوجل: " + esc_html(e.read()[:300].decode("utf-8", "ignore")))
        elif path == "/api/youtube":
            tokens = _jload(TOKENS_FILE, {})
            self._json({"ready": bool(G_CLIENT_ID and G_CLIENT_SECRET), "server": SERVER_MODE,
                        "redirect_uri": PUBLIC_URL + "/oauth/callback",
                        "connected": {k: {kk: vv for kk, vv in v.items() if kk not in ("refresh_token", "scope")} for k, v in tokens.items()},
                        "queue": _jload(QUEUE_FILE, [])[-200:], "status": YT_STATUS,
                        "config": {"daily": YT_DAILY_MAX, "gap": YT_GAP_MIN},
                        "remote_url": (sync_cfg() or {}).get("url", "")})
        elif path == "/api/trash":
            with LOCK:
                self._json([{"id": a["id"], "login": a.get("login", ""), "platform": a.get("platform", "")}
                            for a in load_data() if a.get("deleted")])
        elif path == "/api/backups":
            self._json(sorted((f for f in os.listdir(BACKUP_DIR) if f.endswith(".json")), reverse=True))
        elif path == "/api/sync-status":
            self._json(SYNC_STATUS)
        elif path.startswith("/files/"):
            parts = path.split("/")
            if len(parts) != 4:
                return self._json({"error": "bad path"}, 400)
            acc_id = urllib.parse.unquote(parts[2])
            name = safe_name(urllib.parse.unquote(parts[3]))
            fp = os.path.join(account_dir(acc_id), name)
            if not os.path.isfile(fp):
                return self._json({"error": "not found"}, 404)
            import mimetypes
            ctype = mimetypes.guess_type(fp)[0] or "application/octet-stream"
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(os.path.getsize(fp)))
            self.send_header("Content-Disposition", "inline; filename*=UTF-8''" + urllib.parse.quote(name))
            self.end_headers()
            with open(fp, "rb") as f:
                shutil.copyfileobj(f, self.wfile)
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        url = urllib.parse.urlparse(self.path)
        length = int(self.headers.get("Content-Length", 0))

        # رفع ملف خام (البودي = محتوى الملف)
        if url.path == "/api/upload":
            qs = urllib.parse.parse_qs(url.query)
            acc_id = qs.get("id", [""])[0]
            name = safe_name(qs.get("name", ["file"])[0])
            d = account_dir(acc_id)
            os.makedirs(d, exist_ok=True)
            base, ext = os.path.splitext(name)
            n, final = 1, name
            while os.path.exists(os.path.join(d, final)):
                final = f"{base} ({n}){ext}"
                n += 1
            remaining = length
            with open(os.path.join(d, final), "wb") as f:
                while remaining > 0:
                    chunk = self.rfile.read(min(1024 * 1024, remaining))
                    if not chunk:
                        break
                    f.write(chunk)
                    remaining -= len(chunk)
            with LOCK:
                data = load_data()
                for a in data:
                    if a["id"] == acc_id:
                        a["files"] = sorted(set(a.get("files", [])) | {final})
                save_data(data)
            return self._json({"status": "ok", "name": final})

        if url.path == "/api/yt-upload":
            qs = urllib.parse.parse_qs(url.query)
            g = lambda k, d="": qs.get(k, [d])[0]
            name = safe_name(g("name", "video.mp4"))
            base, ext = os.path.splitext(name)
            final = time.strftime("%Y%m%d-%H%M%S_") + base[:60] + (ext or ".mp4")
            remaining = length
            with open(os.path.join(VIDEOS_DIR, final), "wb") as f:
                while remaining > 0:
                    chunk = self.rfile.read(min(1024 * 1024, remaining))
                    if not chunk:
                        break
                    f.write(chunk)
                    remaining -= len(chunk)
            item = {"id": "v" + str(int(time.time() * 1000)), "file": final, "topic": g("topic") or base,
                    "city": g("city", "مكة"), "account": g("account"), "shorts": g("shorts") == "1",
                    "privacy": g("privacy", "public"), "status": "queued", "added_at": now_iso()}
            with YT_LOCK:
                queue = _jload(QUEUE_FILE, [])
                queue.append(item)
                _jsave(QUEUE_FILE, queue)
            return self._json({"status": "ok", "item": item})

        body = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
        try:
            payload = json.loads(body)
        except Exception:
            return self._json({"error": "bad json"}, 400)

        if url.path in ("/api/save", "/api/sync"):
            if not isinstance(payload, list):
                return self._json({"error": "list expected"}, 400)
            with LOCK:
                old = {a["id"]: a for a in load_data()}
                incoming = []
                for a in payload:
                    if not isinstance(a, dict):
                        continue
                    a = normalize(a)
                    prev = old.pop(a["id"], None)
                    strip = lambda x: {k: v for k, v in (x or {}).items() if k != "updated_at"}
                    if prev is None or strip(prev) != strip(a):
                        a["updated_at"] = now_iso()
                    incoming.append(a)
                # مهم: اللي مش في القائمة ما بيتمسحش أبداً — الحذف بس من /api/delete-account
                incoming.extend(old.values())
                save_data(incoming)
            return self._json({"status": "ok"})

        if url.path == "/api/sync-push":
            if not isinstance(payload, list):
                return self._json({"error": "list expected"}, 400)
            with LOCK:
                save_data([normalize(a) for a in merge_lists(load_data(), payload)])
            return self._json({"status": "ok"})

        if url.path == "/api/delete-account":
            acc_id = payload.get("id", "")
            with LOCK:
                data = load_data()
                for a in data:
                    if a["id"] == acc_id:
                        a["deleted"] = True
                        a["updated_at"] = now_iso()
                save_data(data)
            return self._json({"status": "ok"})

        if url.path in ("/api/yt-delete", "/api/yt-retry"):
            vid = payload.get("id", "")
            with YT_LOCK:
                queue = _jload(QUEUE_FILE, [])
                for q in list(queue):
                    if q["id"] != vid or q.get("status") in ("uploading", "published"):
                        continue
                    if url.path == "/api/yt-retry":
                        q["status"], q["error"] = "queued", ""
                    else:
                        queue.remove(q)
                        try:
                            os.remove(os.path.join(VIDEOS_DIR, q["file"]))
                        except Exception:
                            pass
                _jsave(QUEUE_FILE, queue)
            return self._json({"status": "ok"})

        if url.path == "/api/google-disconnect":
            acc_id = payload.get("id", "")
            with YT_LOCK:
                tokens = _jload(TOKENS_FILE, {})
                tokens.pop(acc_id, None)
                _jsave(TOKENS_FILE, tokens)
            with LOCK:
                data = load_data()
                for a in data:
                    if a["id"] == acc_id:
                        a["google_connected"] = False
                        a["updated_at"] = now_iso()
                save_data(data)
            return self._json({"status": "ok"})

        if url.path == "/api/restore-account":
            acc_id = payload.get("id", "")
            with LOCK:
                data = load_data()
                for a in data:
                    if a["id"] == acc_id:
                        a["deleted"] = False
                        a["updated_at"] = now_iso()
                save_data(data)
            return self._json({"status": "ok"})

        if url.path == "/api/wipe":
            with LOCK:
                data = load_data()
                for a in data:
                    a["deleted"] = True
                    a["updated_at"] = now_iso()
                save_data(data)
            return self._json({"status": "ok"})

        if url.path == "/api/backup-restore":
            name = os.path.basename(payload.get("name", ""))
            src = os.path.join(BACKUP_DIR, name)
            if not os.path.isfile(src):
                return self._json({"error": "not found"}, 404)
            with LOCK:
                make_backup("before-restore")
                with open(src, "r", encoding="utf-8") as f:
                    restored = json.load(f)
                stamp = now_iso()
                for a in restored:
                    a["updated_at"] = stamp
                save_data([normalize(a) for a in merge_lists(load_data(), restored)])
            return self._json({"status": "ok"})

        if url.path == "/api/delete-file":
            acc_id, name = payload.get("id", ""), safe_name(payload.get("name", ""))
            try:
                os.remove(os.path.join(account_dir(acc_id), name))
            except Exception:
                pass
            with LOCK:
                data = load_data()
                for a in data:
                    if a["id"] == acc_id:
                        a["files"] = [f for f in a.get("files", []) if f != name]
                save_data(data)
            return self._json({"status": "ok"})

        if url.path == "/api/open-folder":
            if SERVER_MODE:
                return self._json({"status": "server"})
            d = account_dir(payload.get("id", ""))
            os.makedirs(d, exist_ok=True)
            if platform.system() == "Windows":
                os.startfile(d)
            elif platform.system() == "Darwin":
                subprocess.Popen(["open", d])
            else:
                subprocess.Popen(["xdg-open", d])
            return self._json({"status": "ok"})

        if url.path == "/api/rotate-ip":
            return self._json({"proxy": random.choice(DEFAULT_PROXY_POOL)})

        if url.path == "/api/open-service":
            acc_id = payload.get("id", "")
            target_url = payload.get("url") or ""
            proxy_server = ""
            plat = "gmail"
            with LOCK:
                data = load_data()
                for a in data:
                    if a["id"] == acc_id:
                        proxy_server = a.get("proxy", "")
                        plat = a.get("platform", "gmail")
                        a["is_active"] = True
                save_data(data)
            if not target_url:
                target_url = {
                    "facebook": "https://www.facebook.com/",
                    "tiktok": "https://www.tiktok.com/",
                    "whatsapp": "https://web.whatsapp.com/",
                    "instagram": "https://www.instagram.com/",
                    "other": "about:blank",
                }.get(plat, "https://myaccount.google.com/?hl=ar")
            if SERVER_MODE:
                prof = next((a.get("chrome_profile") or a["id"] for a in data if a["id"] == acc_id), acc_id)
                launched = False
                if LAUNCHER_URL:
                    try:
                        q = urllib.parse.urlencode({"id": prof, "url": target_url, "token": LAUNCHER_TOKEN})
                        with urllib.request.urlopen(LAUNCHER_URL + "/open?" + q, timeout=10) as r:
                            launched = json.loads(r.read()).get("status") == "ok"
                    except Exception as e:
                        print("launcher error:", e, flush=True)
                return self._json({"status": "remote", "launched": launched, "open": PROFILES_URL,
                                   "target": target_url, "profile": prof})
            # نفس اسم البروفايل القديم علشان الجلسات القديمة تفضل شغالة
            p_dir = os.path.join(PROFILES_DIR, f"prof_{safe_id(acc_id)}")
            setup_arabic_profile(p_dir)
            cmd = [get_chrome(), f"--user-data-dir={p_dir}", "--lang=ar",
                   "--accept-lang=ar,ar-SA,en", "--no-first-run", "--no-default-browser-check"]
            if proxy_server and "Direct" not in proxy_server:
                cmd.append(f"--proxy-server={proxy_server}")
            cmd.append(target_url)
            try:
                subprocess.Popen(cmd)
            except Exception as e:
                return self._json({"error": str(e)}, 500)
            return self._json({"status": "ok"})

        self._json({"error": "unknown"}, 404)


# =====================================================================
#  YouTube: ربط OAuth لكل جيميل + طابور فيديوهات + عامل نشر (قناة واحدة في المرة)
#  بيشتغل على السيرفر بس (SERVER_MODE). التوكنات في ملف منفصل على السيرفر ومش بتتزامن.
# =====================================================================
G_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
G_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")
GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "")
GROQ_KEY = os.environ.get("GROQ_API_KEY", "")
PUBLIC_URL = os.environ.get("PUBLIC_URL", "https://accounts.vps.oxygen11.com").rstrip("/")
YT_DAILY_MAX = int(os.environ.get("YT_DAILY_MAX", "5"))
YT_GAP_MIN = int(os.environ.get("YT_GAP_MINUTES", "120"))
YT_CTA = os.environ.get("YT_CTA", "📲 اطلب فني الآن عبر واتساب — مجموعة أكسجين للصيانة | مكة وجدة\nhttps://oxygen11.com")
G_SCOPES = " ".join([
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/blogger",
    "https://www.googleapis.com/auth/webmasters",
    "openid", "email",
])
TOKENS_FILE = os.path.join(PROJECT_ROOT, "google_tokens.json")
VIDEOS_DIR = os.path.join(PROJECT_ROOT, "videos")
QUEUE_FILE = os.path.join(PROJECT_ROOT, "youtube_queue.json")
YT_LOCK = threading.Lock()
os.makedirs(VIDEOS_DIR, exist_ok=True)


def _jload(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _jsave(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def _http(url, data=None, headers=None, method=None, timeout=60):
    req = urllib.request.Request(url, data=data, method=method or ("POST" if data is not None else "GET"))
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, dict(r.headers), r.read()


def google_auth_url(acc_id, hint=""):
    q = {"client_id": G_CLIENT_ID, "redirect_uri": PUBLIC_URL + "/oauth/callback", "response_type": "code",
         "scope": G_SCOPES, "access_type": "offline", "prompt": "consent select_account", "state": acc_id}
    if hint:
        q["login_hint"] = hint
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode(q)


def google_exchange(code):
    body = urllib.parse.urlencode({"code": code, "client_id": G_CLIENT_ID, "client_secret": G_CLIENT_SECRET,
                                   "redirect_uri": PUBLIC_URL + "/oauth/callback", "grant_type": "authorization_code"}).encode()
    return json.loads(_http("https://oauth2.googleapis.com/token", body,
                            {"Content-Type": "application/x-www-form-urlencoded"})[2])


def google_access_token(acc_id):
    tok = _jload(TOKENS_FILE, {}).get(acc_id) or {}
    if not tok.get("refresh_token"):
        raise RuntimeError("الحساب مش متربط بجوجل")
    body = urllib.parse.urlencode({"refresh_token": tok["refresh_token"], "client_id": G_CLIENT_ID,
                                   "client_secret": G_CLIENT_SECRET, "grant_type": "refresh_token"}).encode()
    return json.loads(_http("https://oauth2.googleapis.com/token", body,
                            {"Content-Type": "application/x-www-form-urlencoded"})[2])["access_token"]


def yt_channel_info(access):
    st, h, b = _http("https://www.googleapis.com/youtube/v3/channels?part=snippet,statistics&mine=true",
                     headers={"Authorization": "Bearer " + access})
    items = json.loads(b).get("items") or []
    if not items:
        return {}
    it = items[0]
    return {"channel_id": it["id"], "channel_title": it["snippet"].get("title", ""),
            "videos": it.get("statistics", {}).get("videoCount", "0"),
            "subs": it.get("statistics", {}).get("subscriberCount", "0")}


def _ai(prompt):
    """Gemini أولاً، Groq احتياطي — الاتنين مجانيين."""
    if GEMINI_KEY:
        try:
            body = json.dumps({"contents": [{"parts": [{"text": prompt}]}],
                               "generationConfig": {"responseMimeType": "application/json"}}).encode()
            url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key=" + GEMINI_KEY
            r = json.loads(_http(url, body, {"Content-Type": "application/json"})[2])
            return r["candidates"][0]["content"]["parts"][0]["text"]
        except Exception as e:
            print("gemini error:", e, flush=True)
    if GROQ_KEY:
        try:
            body = json.dumps({"model": "llama-3.3-70b-versatile", "response_format": {"type": "json_object"},
                               "messages": [{"role": "user", "content": prompt}]}).encode()
            r = json.loads(_http("https://api.groq.com/openai/v1/chat/completions", body,
                                 {"Content-Type": "application/json", "Authorization": "Bearer " + GROQ_KEY})[2])
            return r["choices"][0]["message"]["content"]
        except Exception as e:
            print("groq error:", e, flush=True)
    return ""


def yt_metadata(item, channel_title=""):
    """عنوان + وصف + هاشتاجات + تاجات حسب قواعد youtube-agent."""
    topic = item.get("topic") or os.path.splitext(item.get("file", ""))[0]
    city = item.get("city") or "مكة"
    prompt = (
        "أنت خبير SEO يوتيوب لشركة صيانة مكيفات وغرف تبريد في مكة وجدة (مجموعة أكسجين للصيانة والمقاولات العامة). "
        f"اكتب بيانات رفع فيديو موضوعه: «{topic}» — المدينة: {city} — القناة: {channel_title}. "
        "القواعد: عربي سعودي مفهوم، العنوان ≤ 70 حرف ويبدأ بالكلمة المفتاحية ويحتوي المدينة، بدون أسعار، "
        "لا ادعاءات كاذبة. الوصف: أول سطرين فيهم الكلمة المفتاحية والمدينة، ثم ملخص 3-4 أسطر. "
        "hashtags: 3 إلى 5 بدون مسافات. tags: 15 إلى 20 (عربي وإنجليزي). "
        'رد JSON فقط بالشكل: {"title":"","description":"","hashtags":[""],"tags":[""]}'
    )
    meta = {}
    try:
        meta = json.loads(_ai(prompt) or "{}")
    except Exception:
        meta = {}
    title = (meta.get("title") or item.get("title") or f"{topic} | {city}")[:95]
    tags = [t.strip()[:30] for t in (meta.get("tags") or [topic, "صيانة مكيفات", "تكييف " + city, "غرف تبريد"]) if t.strip()][:25]
    tags_total, keep = 0, []
    for t in tags:                      # حد يوتيوب: 500 حرف للتاجات
        if tags_total + len(t) + 2 > 480:
            break
        keep.append(t); tags_total += len(t) + 2
    hashtags = ["#" + h.strip().lstrip("#").replace(" ", "_") for h in (meta.get("hashtags") or ["صيانة_مكيفات", "تكييف_" + city]) if h.strip()][:5]
    desc = (meta.get("description") or topic) + "\n\n" + YT_CTA + "\n\n" + " ".join(hashtags)
    return {"title": title, "description": desc[:4900], "tags": keep, "hashtags": hashtags}


def yt_upload(acc_id, path, meta, privacy="public", shorts=False):
    access = google_access_token(acc_id)
    size = os.path.getsize(path)
    title = meta["title"] + (" #Shorts" if shorts and "#shorts" not in meta["title"].lower() else "")
    body = json.dumps({"snippet": {"title": title[:100], "description": meta["description"], "tags": meta["tags"],
                                   "categoryId": "26", "defaultLanguage": "ar", "defaultAudioLanguage": "ar"},
                       "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False}}).encode()
    st, h, _ = _http("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
                     body, {"Authorization": "Bearer " + access, "Content-Type": "application/json; charset=UTF-8",
                            "X-Upload-Content-Length": str(size), "X-Upload-Content-Type": "video/*"})
    loc = h.get("Location") or h.get("location")
    with open(path, "rb") as f:
        st, h, b = _http(loc, f, {"Content-Length": str(size), "Content-Type": "video/*"}, method="PUT", timeout=3600)
    r = json.loads(b)
    return {"video_id": r.get("id"), "privacy": r.get("status", {}).get("privacyStatus", privacy)}


def yt_next_account(item, tokens, queue):
    """توزيع بالدور: الحساب المحدد، وإلا أقل قناة نشرت النهاردة."""
    if item.get("account") and item["account"] in tokens:
        return item["account"]
    today = time.strftime("%Y-%m-%d")
    counts = {k: 0 for k, v in tokens.items() if v.get("refresh_token")}
    for q in queue:
        if q.get("status") == "published" and (q.get("published_at") or "").startswith(today) and q.get("posted_to") in counts:
            counts[q["posted_to"]] += 1
    return min(counts, key=lambda k: counts[k]) if counts else None


YT_STATUS = {"last_run": "", "last_error": "", "running": False}


def yt_worker_once():
    with YT_LOCK:
        queue = _jload(QUEUE_FILE, [])
        tokens = _jload(TOKENS_FILE, {})
        today = time.strftime("%Y-%m-%d")
        done_today = [q for q in queue if q.get("status") == "published" and (q.get("published_at") or "").startswith(today)]
        if len(done_today) >= YT_DAILY_MAX:
            return "وصلنا الحد اليومي"
        last = max([q.get("published_ts", 0) for q in queue] + [0])
        if time.time() - last < YT_GAP_MIN * 60:
            return "مستني الفاصل بين الفيديوهات"
        item = next((q for q in queue if q.get("status") == "queued"), None)
        if not item:
            return "مفيش فيديوهات في الطابور"
        acc = yt_next_account(item, tokens, queue)
        if not acc:
            return "مفيش قنوات متربطة"
        item["status"] = "uploading"
        _jsave(QUEUE_FILE, queue)
    # الرفع برا القفل (ممكن ياخد وقت) — فيديو واحد بس في المرة
    try:
        meta = yt_metadata(item, tokens.get(acc, {}).get("channel_title", ""))
        res = yt_upload(acc, os.path.join(VIDEOS_DIR, item["file"]), meta, item.get("privacy", "public"), item.get("shorts", False))
        upd = {"status": "published", "posted_to": acc, "video_id": res["video_id"], "privacy_result": res["privacy"],
               "title": meta["title"], "hashtags": meta["hashtags"], "published_at": now_iso(), "published_ts": time.time(), "error": ""}
    except urllib.error.HTTPError as e:
        upd = {"status": "error", "error": f"{e.code}: {e.read()[:300].decode('utf-8', 'ignore')}", "posted_to": acc}
    except Exception as e:
        upd = {"status": "error", "error": str(e)[:300], "posted_to": acc}
    with YT_LOCK:
        queue = _jload(QUEUE_FILE, [])
        for q in queue:
            if q["id"] == item["id"]:
                q.update(upd)
        _jsave(QUEUE_FILE, queue)
    return upd["status"]


def yt_loop():
    while True:
        try:
            YT_STATUS["running"] = True
            YT_STATUS["last_run"] = now_iso()
            YT_STATUS["last_result"] = yt_worker_once()
            YT_STATUS["last_error"] = ""
        except Exception as e:
            YT_STATUS["last_error"] = str(e)[:200]
        time.sleep(300)



def _remote(cfg, path, body=None, raw=None, ctype="application/json"):
    url = cfg["url"].rstrip("/") + path
    data = raw if raw is not None else (json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None)
    req = urllib.request.Request(url, data=data, method="POST" if data is not None else "GET")
    tok = base64.b64encode(f'{cfg["user"]}:{cfg["password"]}'.encode()).decode()
    req.add_header("Authorization", "Basic " + tok)
    if data is not None:
        req.add_header("Content-Type", ctype)
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def sync_once():
    cfg = sync_cfg()
    SYNC_STATUS["enabled"] = bool(cfg)
    if not cfg:
        return
    remote = json.loads(_remote(cfg, "/api/raw"))
    with LOCK:
        if time.time() - SYNC_STATUS.get("_bk", 0) > 6 * 3600:
            make_backup("sync"); SYNC_STATUS["_bk"] = time.time()
        local = load_data()
        merged = [normalize(a) for a in merge_lists(local, remote)]
        save_data(merged)
    # ابعت الدمج للسيرفر (السيرفر بيحتفظ بالـ updated_at لو مفيش تغيير)
    _remote(cfg, "/api/sync-push", merged)
    # ارفع الملفات اللي على الكمبيوتر ومش على السيرفر
    rmap = {a["id"]: set(a.get("files", [])) for a in remote if not a.get("deleted")}
    for a in merged:
        if a.get("deleted"):
            continue
        for name in a.get("files", []):
            if name in rmap.get(a["id"], set()):
                continue
            fp = os.path.join(account_dir(a["id"]), name)
            if os.path.isfile(fp):
                with open(fp, "rb") as f:
                    q = urllib.parse.urlencode({"id": a["id"], "name": name})
                    _remote(cfg, "/api/upload?" + q, raw=f.read(), ctype="application/octet-stream")
    SYNC_STATUS.update(last=now_iso(), error="")


def sync_loop():
    while True:
        try:
            sync_once()
        except Exception as e:
            SYNC_STATUS["error"] = str(e)[:200]
            print("sync error:", e, flush=True)
        time.sleep(60)


PORT = int(os.environ.get("PORT", "9999"))
HOST = "0.0.0.0" if SERVER_MODE else "127.0.0.1"


def start_browser():
    time.sleep(1)
    webbrowser.open(f"http://127.0.0.1:{PORT}")


if __name__ == "__main__":
    print(f"النظام شغال على http://127.0.0.1:{PORT}  —  الفولدر: {PROJECT_ROOT}")
    if not SERVER_MODE:
        threading.Thread(target=start_browser, daemon=True).start()
        threading.Thread(target=sync_loop, daemon=True).start()
    threading.Thread(target=backup_loop, daemon=True).start()
    if SERVER_MODE:
        threading.Thread(target=yt_loop, daemon=True).start()
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
