#!/usr/bin/env python3
"""Refresh the MOHA game library from public Steam catalog endpoints."""
import json, re, time, urllib.request, urllib.parse
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "games-live.json"
UA = "MOHA-PC-AI-ANALYZER/1.0 (GitHub Actions game catalog updater)"

class TextExtractor(HTMLParser):
    def __init__(self): super().__init__(); self.parts=[]
    def handle_starttag(self, tag, attrs):
        if tag in ("br", "p", "div", "li", "h1", "h2", "h3", "h4", "tr"): self.parts.append("\n")
    def handle_data(self, data):
        value=" ".join(data.split())
        if value: self.parts.append(value)
    def handle_endtag(self, tag):
        if tag in ("p", "div", "li", "tr"): self.parts.append("\n")

def get_json(url):
    req=urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode("utf-8", "replace"))

def clean_html(value):
    p=TextExtractor(); p.feed(value or "")
    return " ".join(p.parts)

def category_for(genres):
    text=" ".join(g.get("description","") for g in (genres or [])).lower()
    if "racing" in text: return "Racing"
    if "sports" in text: return "Sports"
    if "strategy" in text: return "Strategy"
    if "simulation" in text: return "Simulation"
    if "action" in text: return "Action"
    if "adventure" in text: return "Adventure"
    return "Indie"

def pick_line(text, labels):
    lines=[re.sub(r'\s+',' ',x).strip(' :-') for x in re.split(r'[\n\r]+|(?<=[.!?])\s{2,}', text) if x.strip()]
    for line in lines:
        low=line.lower()
        if any(label in low for label in labels):
            return line[:220]
    return "غير منشور من الناشر"

def extract_specs(minimum):
    text=clean_html(minimum)
    if not text: return {"cpu":"غير منشور من الناشر","ram":"غير منشور من الناشر","gpu":"غير منشور من الناشر","storage":"راجع صفحة اللعبة","os":"راجع صفحة اللعبة"}
    # Retain the full minimum text in note, and extract labelled values where possible.
    cpu=pick_line(text,["processor","cpu"])
    ram=pick_line(text,["memory","ram"])
    gpu=pick_line(text,["graphics","video card","gpu"])
    os_line=pick_line(text,["os:","operating system"])
    storage=pick_line(text,["storage","available space","hard drive"])
    return {"cpu":cpu,"ram":ram,"gpu":gpu,"storage":storage,"os":os_line,"raw":text[:1800]}

def main():
    candidates={}
    # Steam's public featured catalog provides current new releases.
    try:
        featured=get_json("https://store.steampowered.com/api/featuredcategories/?cc=us&l=en")
        for key in ("new_releases", "top_sellers"):
            for item in featured.get(key,{}).get("items",[]):
                appid=item.get("id")
                if appid: candidates[int(appid)]=item.get("name","")
    except Exception as e:
        print("Featured catalog unavailable:",e)
    # Add games currently attracting players over the last two weeks.
    try:
        trending=get_json("https://steamspy.com/api.php?request=top100in2weeks")
        for appid,item in trending.items():
            try: candidates[int(appid)]=item.get("name","")
            except (TypeError,ValueError): pass
    except Exception as e:
        print("SteamSpy trending feed unavailable:",e)

    old={}
    if OUT.exists():
        try:
            old_data=json.loads(OUT.read_text(encoding="utf-8"))
            old={str(g.get("appid")):g for g in old_data.get("games",[]) if g.get("appid")}
        except Exception: pass

    games=[]
    # Preserve the existing discovered list, then refresh currently visible titles.
    for appid, previous in old.items(): games.append(previous)
    refreshed=0
    for appid,name in list(candidates.items())[:120]:
        key=str(appid)
        try:
            data=get_json(f"https://store.steampowered.com/api/appdetails?appids={appid}&cc=us&l=en")
            entry=data.get(key,{})
            if not entry.get("success") or not entry.get("data",{}).get("type")=="game": continue
            d=entry["data"]
            specs=extract_specs(d.get("pc_requirements",{}).get("minimum",""))
            game={"appid":appid,"name":d.get("name") or name or f"Steam game {appid}","category":category_for(d.get("genres",[])),
                  "cpu":specs["cpu"],"ram":specs["ram"],"gpu":specs["gpu"],"storage":specs["storage"],"os":specs["os"],
                  "note":("متطلبات الحد الأدنى حسب صفحة Steam. "+(specs.get("raw","")[:700] or "لم ينشر المطور متطلبات PC الدنيا؛ راجع صفحة المتجر.")),
                  "store_url":f"https://store.steampowered.com/app/{appid}/"}
            old[key]=game; refreshed+=1
        except Exception as e:
            print(f"Skip {appid}: {e}")
        time.sleep(0.35)
    games=list(old.values())
    games.sort(key=lambda g: (g.get("name") or "").casefold())
    payload={"updated_at":datetime.now(timezone.utc).isoformat(),"source":"Steam Store + SteamSpy public catalogs","games":games}
    OUT.write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding="utf-8")
    print(f"Wrote {len(games)} games; refreshed {refreshed} entries.")

if __name__=="__main__": main()
