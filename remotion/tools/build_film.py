#!/usr/bin/env python3
"""يحوّل ملف فيلم (films/<id>.json) لصوت + props للـ Remotion.

- كل جملة بتتسجّل بصوت شخصيتها (edge-tts — أصوات مايكروسوفت المجانية، من غير مفتاح).
- بيقيس مدة كل جملة، ويبني توقيت المشاهد على قد الكلام بالظبط.
- بيطلع remotion/props.json + public/tts/<id>/*.mp3
"""
import asyncio, json, os, subprocess, sys

import edge_tts

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAP = 0.35      # سكتة بين الجمل
PAD_IN, PAD_OUT = 0.5, 0.7
INTRO = 1.6     # لوجو البداية
END_MIN = 6.5   # الخاتمة


def dur(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                         capture_output=True, text=True).stdout.strip()
    return float(out or 0)


async def say(text, c, path):
    await edge_tts.Communicate(text, c["voice"], rate=c.get("rate", "+0%"), pitch=c.get("pitch", "+0Hz")).save(path)


async def main(fid):
    film = json.load(open(os.path.join(ROOT, "films", fid + ".json"), encoding="utf-8"))
    cast = film["cast"]
    outdir = os.path.join(ROOT, "public", "tts", fid)
    os.makedirs(outdir, exist_ok=True)
    t = INTRO
    scenes, lines, n = [], [], 0
    for s in film["scenes"]:
        start = t
        t += PAD_IN
        for ln in s["lines"]:
            n += 1
            rel = f"tts/{fid}/{n:02d}.mp3"
            await say(ln["text"], cast[ln["who"]], os.path.join(ROOT, "public", rel))
            d = dur(os.path.join(ROOT, "public", rel))
            c = cast[ln["who"]]
            lines.append({"audio": rel, "startMs": int(t * 1000), "endMs": int((t + d) * 1000), "text": ln["text"],
                          "speaker": c["name"], "face": c.get("face", ""), "narrator": ln["who"] == "narrator"})
            t += d + GAP
        t += PAD_OUT
        scenes.append({"image": s["image"], "motion": s.get("motion", "in"), "chip": s.get("chip", ""),
                       "startMs": int(start * 1000), "endMs": int(t * 1000)})
    end_start = t
    e = film.get("end")
    if e:
        n += 1
        rel = f"tts/{fid}/{n:02d}.mp3"
        await say(e["text"], cast[e["who"]], os.path.join(ROOT, "public", rel))
        d = dur(os.path.join(ROOT, "public", rel))
        lines.append({"audio": rel, "startMs": int((t + 0.8) * 1000), "endMs": int((t + 0.8 + d) * 1000), "text": e["text"],
                      "speaker": cast[e["who"]]["name"], "face": "", "narrator": True, "onEnd": True})
        t += max(END_MIN, d + 2.2)
    props = {"title": film["title"], "service": film.get("service", ""), "city": film.get("city", "مكة المكرمة وجدة"),
             "phones": ["0549423050", "0536554731"], "site": "oxygen11.com",
             "services": ["صيانة", "غسيل", "تركيب", "غرف تبريد"],
             "scenes": scenes, "lines": lines, "endStartMs": int(end_start * 1000), "totalMs": int(t * 1000),
             "music": film.get("music", "")}
    json.dump(props, open(os.path.join(ROOT, "props.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"ok {fid}: {len(scenes)} scenes, {len(lines)} lines, {t:.1f}s")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
