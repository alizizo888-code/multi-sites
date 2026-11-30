#!/usr/bin/env python3
"""مولّد سكربتات أفلام أكسجين — بيشتغل على السيرفر يوميًا (أو يدوي).

  python3 gen_script.py [--service washing] [--parts 8] [--out /data/studio]

- بيختار تركيبة جديدة كل مرة (خدمة + مكان + شخصيات + راوي + إضاءة) ويتجنب آخر 10 تركيبات.
- بيطلب من Gemini (احتياطي Groq) سكربت بحوار سعودي، مقسوم أجزاء 8 ثواني متصلة.
- بيبني لكل جزء برومبت Flow كامل فيه البيانات الثابتة (شكل كل شخصية + المكان + الإضاءة + القواعد الفنية)،
  عشان الشخص والصوت والمكان ما يتغيروش من جزء للتاني.
- بيراجع القواعد الفنية (وحدة داخلية برّه / عدادات على الداخلية …) ويرفض السكربت لو فيه غلط.
مفاتيح الذكاء من متغيرات البيئة فقط: GEMINI_API_KEY / GROQ_API_KEY.
"""
import json, os, random, re, sys, time, urllib.request, argparse, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
BIBLE = json.load(open(os.path.join(HERE, "bible.json"), encoding="utf-8"))

# أي خدمة تروح مع أي مكان، ومين ممكن يبقى العميل
COMBOS = {
    "maintenance": {"sets": ["S_VILLA_JED", "S_APT_MAK", "S_PALACE"], "customers": ["C01", "C02", "C04", "C11"], "techs": ["T01", "T02", "T04"]},
    "washing": {"sets": ["S_APT_MAK", "S_VILLA_JED"], "customers": ["C03", "C11", "C01", "C04"], "techs": ["T05"]},
    "installation": {"sets": ["S_PALACE", "S_VILLA_JED", "S_APT_MAK"], "customers": ["C02", "C04", "C01"], "techs": ["T01", "T02", "T04"]},
    "central": {"sets": ["S_WEDDING", "S_HOTEL"], "customers": ["C10", "C06"], "techs": ["T02", "T04"]},
    "cold_room": {"sets": ["S_REST_KITCHEN"], "customers": ["C05"], "techs": ["T01", "T04", "T02"]},
    "ice_maker": {"sets": ["S_CAFE"], "customers": ["C09"], "techs": ["T03", "T01"]},
    "warehouse": {"sets": ["S_FACTORY"], "customers": ["C08"], "techs": ["T02", "T04"]},
    "contract": {"sets": ["S_HOTEL"], "customers": ["C06", "C07"], "techs": ["T01", "T04"]},
}
SET_STYLE = {
    "S_VILLA_JED": ["pixar_warm", "pixar_morning"], "S_APT_MAK": ["pixar_morning", "pixar_warm"],
    "S_PALACE": ["pixar_luxury"], "S_WEDDING": ["pixar_night"], "S_HOTEL": ["pixar_luxury", "pixar_morning"],
    "S_REST_KITCHEN": ["pixar_neon_kitchen"], "S_CAFE": ["pixar_morning"], "S_FACTORY": ["pixar_industrial"],
}
NARRATORS = ["N01", "N02", "N03", "N04"]

# كلمات تكشف الغلط الفني في وصف المشهد
BAD = [
    (r"indoor unit[^.]{0,60}(outside|outdoor|street|balcony|roof)", "وحدة داخلية برّه"),
    (r"(gauge|manifold|refrigerant|vacuum pump)[^.]{0,60}indoor unit", "عدادات/فريون على الوحدة الداخلية"),
    (r"indoor unit[^.]{0,60}(gauge|manifold|vacuum pump)", "عدادات/فريون على الوحدة الداخلية"),
    (r"\bfan\b[^.]{0,20}(floor|standing|tower)", "مروحة أرضية بدل المكيف"),
]


UA = {"User-Agent": "Mozilla/5.0 (oxygen-studio)", "Content-Type": "application/json"}


def gemini_models(gk):
    """أسماء الموديلات بتتغير — نسأل جوجل عن المتاح ونختار أحدث flash/pro نصّي."""
    try:
        r = json.load(urllib.request.urlopen(urllib.request.Request(
            f"https://generativelanguage.googleapis.com/v1beta/models?pageSize=200&key={gk}", headers=UA), timeout=30))
        names = [m["name"].split("/")[-1] for m in r.get("models", [])
                 if "generateContent" in m.get("supportedGenerationMethods", [])]
        good = [n for n in names if re.search(r"flash|pro", n) and not re.search(r"tts|image|audio|live|embed|lite|vision|thinking-exp", n)]
        good.sort(key=lambda n: ([int(x) for x in re.findall(r"\d+", n)][:2], "pro" in n), reverse=True)
        return (["gemini-flash-latest"] + good)[:5]
    except Exception as e:
        print("models list error:", e, flush=True)
        return ["gemini-flash-latest", "gemini-pro-latest"]


def ai(prompt):
    gk, qk = os.environ.get("GEMINI_API_KEY", ""), os.environ.get("GROQ_API_KEY", "")
    for model in (gemini_models(gk) if gk else []):
        try:
            body = json.dumps({"contents": [{"parts": [{"text": prompt}]}],
                               "generationConfig": {"responseMimeType": "application/json", "temperature": 1.0}}).encode()
            req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gk}",
                                         data=body, headers=UA)
            r = json.load(urllib.request.urlopen(req, timeout=120))
            return r["candidates"][0]["content"]["parts"][0]["text"]
        except Exception as e:
            print("gemini", model, "error:", e, flush=True)
    if qk:
      for gmodel in ("llama-3.3-70b-versatile", "openai/gpt-oss-120b", "qwen/qwen3-32b"):
       try:
        body = json.dumps({"model": gmodel, "response_format": {"type": "json_object"}, "temperature": 0.9,
                           "messages": [{"role": "user", "content": prompt}]}).encode()
        req = urllib.request.Request("https://api.groq.com/openai/v1/chat/completions", data=body,
                                     headers={**UA, "Authorization": "Bearer " + qk})
        r = json.load(urllib.request.urlopen(req, timeout=120))
        return r["choices"][0]["message"]["content"]
       except Exception as e:
        print("groq", gmodel, "error:", e, flush=True)
    raise SystemExit("no AI key (GEMINI_API_KEY / GROQ_API_KEY)")


def pick(service, state):
    used = [tuple(x) for x in state.get("history", [])[-10:]]
    svc = service or random.choice([s for s in COMBOS if s not in [u[0] for u in used[-3:]]] or list(COMBOS))
    c = COMBOS[svc]
    for _ in range(50):
        combo = (svc, random.choice(c["sets"]), random.choice(c["customers"]), random.choice(c["techs"]), random.choice(NARRATORS))
        if combo not in used:
            break
    st = random.choice(SET_STYLE.get(combo[1], ["pixar_warm"]))
    return combo, st


def cast_text(ids):
    ch = BIBLE["characters"]
    return "; ".join(f'{ch[i]["name"]} = {ch[i]["look"]}' for i in ids if ch[i]["look"] != "-")


def build_prompt(svc, set_id, cust, tech, narr, parts, extra_cast):
    ch, s = BIBLE["characters"], BIBLE["sets"][set_id]
    people = [cust, tech] + extra_cast
    return f"""أنت كاتب إعلانات سعودي محترف لشركة صيانة تكييف وتبريد اسمها «أكسجين» في مكة وجدة.
اكتب فيلم إعلاني قصير متصل (قصة واحدة) من {parts} أجزاء، كل جزء 8 ثواني، بيكمّل من آخر لقطة في اللي قبله.
الخدمة: {BIBLE['services'][svc]['name']}. المكان: {s['name']} — {s['desc']}.
الشخصيات (استخدم الأسماء دي بالظبط): {', '.join(ch[p]['name'] + ' (' + ch[p]['role'] + ')' for p in people)}، والراوي: {ch[narr]['name']}.
قواعد فنية إلزامية: {' | '.join(BIBLE['services'][svc]['rules'])}.
قواعد القصة:
- العميل في مكانه (بيته/شغله) والفني هو اللي بيجي من برّه ويدخل — منطق دخول وخروج سليم.
- البداية مشكلة حقيقية يحسها المشاهد في أول 3 ثواني (حر، كود عطل، ريحة، بضاعة هتبوظ…).
- حوار قصير طبيعي باللهجة السعودية الحجازية، جملة أو جملتين بالكتير في كل جزء، كلمات واضحة وسهلة النطق، من غير فصحى متكلفة.
- مفيش أسعار، مفيش ادعاءات زي «24 ساعة» أو «ضمان مدى الحياة». مسموح: {', '.join(BIBLE['brand']['claims_allowed'])}.
- آخر جزء: النتيجة (هوا بارد / درجة حرارة رجعت / ثلج) + الراوي يقول جملة ختام فيها «أكسجين».
- اسم المنطقة: اختار من {', '.join(BIBLE['brand']['areas_makkah'] + BIBLE['brand']['areas_jeddah'])} بما يناسب المدينة.
رد JSON فقط:
{{"title":"عنوان الفيلم","logline":"سطر واحد","parts":[{{"n":1,"location_detail":"وصف المكان في الجزء ده بالإنجليزي","action":"وصف الحركة والكاميرا بالإنجليزي، دقيق وواقعي فنيًا","dialogue":[{{"speaker":"الاسم","line":"الجملة بالسعودي"}}]}}],"youtube":{{"title":"≤70 حرف","description":"وصف قصير","tags":["…"]}}}}"""


def check(script):
    errs = []
    for p in script.get("parts", []):
        txt = (p.get("location_detail", "") + " " + p.get("action", "")).lower()
        for rx, msg in BAD:
            if re.search(rx, txt):
                errs.append(f'جزء {p.get("n")}: {msg}')
    return errs


def flow_prompts(script, set_id, style, people):
    tpl = BIBLE["continuity_template"]
    head = tpl.format(cast=cast_text(people), set=BIBLE["sets"][set_id]["desc"], style=BIBLE["style_presets"][style])
    out = []
    for p in script["parts"]:
        talk = " ".join(f'{d["speaker"]} says: "{d["line"]}"' for d in p.get("dialogue", []))
        out.append(f'{head}\nPART {p["n"]}: {p.get("location_detail", "")}. {p.get("action", "")}. {talk}')
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--service"); ap.add_argument("--parts", type=int, default=8)
    ap.add_argument("--out", default=os.environ.get("STUDIO_DIR", "/data/studio"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    stf = os.path.join(a.out, "state.json")
    state = json.load(open(stf)) if os.path.exists(stf) else {"history": []}
    (svc, set_id, cust, tech, narr), style = pick(a.service, state)
    extra = ["C12"] if set_id in ("S_VILLA_JED",) and random.random() < .5 else (["C13"] if svc == "washing" else [])
    people = [cust, tech] + extra
    for attempt in range(3):
        script = json.loads(ai(build_prompt(svc, set_id, cust, tech, narr, a.parts, extra)))
        errs = check(script)
        if not errs:
            break
        print("rejected:", errs, flush=True)
    else:
        raise SystemExit("script failed technical checks 3 times")
    fid = datetime.datetime.now().strftime("%Y%m%d-%H%M") + "-" + svc
    film = {"id": fid, "service": svc, "set": set_id, "style": style, "cast": people, "narrator": narr,
            "voices": {BIBLE["characters"][p]["name"]: BIBLE["characters"][p]["voice"] for p in people + [narr]},
            "script": script, "flow_prompts": flow_prompts(script, set_id, style, people), "status": "scripted"}
    json.dump(film, open(os.path.join(a.out, fid + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    state["history"].append([svc, set_id, cust, tech, narr]); state["history"] = state["history"][-50:]
    json.dump(state, open(stf, "w"), ensure_ascii=False)
    print("ok", fid, script.get("title"), flush=True)


if __name__ == "__main__":
    main()
