#!/usr/bin/env python3
"""RSS(주요 언론사)·Yahoo Finance·Open-Meteo에서 데이터를 모아 news.json을 만든다. LLM 없이 동작.
사용: python3 scripts/collect.py out.json"""
import json, re, sys, html, urllib.request
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import xml.etree.ElementTree as ET

KST = timezone(timedelta(hours=9))
NOW = datetime.now(KST)
UA = {"User-Agent": "Mozilla/5.0 (MorningBrief)"}
WD = "월화수목금토일"

SECTIONS = {
    "경제": [("연합뉴스", "https://www.yna.co.kr/rss/economy.xml"), ("매일경제", "https://www.mk.co.kr/rss/30100041/")],
    "금융": [("연합뉴스", "https://www.yna.co.kr/rss/market.xml"), ("매일경제", "https://www.mk.co.kr/rss/50200011/")],
    "기업": [("연합뉴스", "https://www.yna.co.kr/rss/industry.xml"), ("매일경제", "https://www.mk.co.kr/rss/50100032/")],
    "사회": [("연합뉴스", "https://www.yna.co.kr/rss/society.xml"), ("매일경제", "https://www.mk.co.kr/rss/50400012/")],
    "국제": [("연합뉴스", "https://www.yna.co.kr/rss/international.xml"), ("매일경제", "https://www.mk.co.kr/rss/30300018/")],
}
MARKETS = [("KOSPI", "^KS11"), ("KOSDAQ", "^KQ11"), ("S&P 500", "^GSPC"), ("NASDAQ", "^IXIC"),
           ("DOW", "^DJI"), ("원/달러", "KRW=X"), ("WTI", "CL=F"), ("美 10년물", "^TNX")]
CITIES = [("서울", 37.57, 126.98), ("부산", 35.18, 129.08), ("광주", 35.16, 126.85),
          ("대전", 36.35, 127.38), ("원주", 37.34, 127.92), ("제주", 33.50, 126.53)]
GOOD = ["상승", "급등", "반등", "최대", "최고", "호조", "흑자", "수주", "돌파", "증가", "개선", "타결", "합의", "회복", "인하", "훈풍"]
BAD = ["하락", "급락", "우려", "적자", "감소", "위기", "둔화", "경고", "피해", "사고", "부진", "손실", "파업", "폭락", "충격", "리스크", "꺾", "그쳐", "하회", "역대 최대 적자"]


def get(url, timeout=20):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def clean(s):
    s = html.unescape(re.sub(r"<[^>]+>", " ", s or ""))
    return re.sub(r"\s+", " ", s).strip()


def feed(src, url):
    out = []
    try:
        root = ET.fromstring(get(url))
    except Exception as e:
        print(f"feed fail {url}: {e}", file=sys.stderr)
        return out
    for it in root.iter():
        tag = it.tag.split("}")[-1]
        if tag not in ("item", "entry"):
            continue
        f = {c.tag.split("}")[-1]: c for c in it}
        title = clean(f["title"].text if "title" in f else "")
        link = (f["link"].text or f["link"].get("href", "")) if "link" in f else ""
        desc = clean((f.get("description") or f.get("summary") or f.get("content") or ET.Element("x")).text)
        dt = None
        for k in ("pubDate", "date", "published", "updated"):
            if k in f and f[k].text:
                try:
                    t = f[k].text.strip()
                    dt = parsedate_to_datetime(t) if k == "pubDate" else datetime.fromisoformat(t.replace("Z", "+00:00"))
                    break
                except Exception:
                    pass
        if title and link:
            out.append({"title": title, "url": link.strip(), "source": src, "desc": desc, "dt": dt})
    return out


def sub_of(desc, title):
    d = desc.replace(title, "").strip()
    return ("…" + d[:70] + "…") if d else ""


def collect_news():
    start = (NOW - timedelta(days=1)).replace(hour=18, minute=0, second=0, microsecond=0)
    sections, pool, seen = [], [], set()
    for name, feeds in SECTIONS.items():
        items = []
        for src, url in feeds:
            items += feed(src, url)
        items.sort(key=lambda x: x["dt"] or datetime.min.replace(tzinfo=KST), reverse=True)
        inwin = [x for x in items if x["dt"] and start <= x["dt"] <= NOW]
        if len(inwin) < 5:  # 창 안 기사가 적으면 24시간 전까지 확장
            inwin = [x for x in items if x["dt"] and NOW - timedelta(hours=24) <= x["dt"] <= NOW] or items
        picked = []
        # 언론사 번갈아 고르기
        by = {}
        for x in inwin:
            by.setdefault(x["source"], []).append(x)
        while len(picked) < 8 and any(by.values()):
            for s in list(by):
                if by[s] and len(picked) < 8:
                    x = by[s].pop(0)
                    key = re.sub(r"\W", "", x["title"])[:20]
                    if key in seen:
                        continue
                    seen.add(key)
                    picked.append(x)
        pool += picked
        sections.append({"name": name, "items": [{"title": x["title"], "sub": sub_of(x["desc"], x["title"]),
                                                   "url": x["url"], "source": x["source"]} for x in picked]})
    return sections, pool


def signals(pool):
    def score(t, kws):
        return sum(k in t for k in kws)
    good = sorted([x for x in pool if score(x["title"], GOOD) > score(x["title"], BAD)], key=lambda x: -score(x["title"], GOOD))
    bad = sorted([x for x in pool if score(x["title"], BAD) > score(x["title"], GOOD)], key=lambda x: -score(x["title"], BAD))
    f = lambda xs: [{"title": x["title"], "url": x["url"], "source": x["source"]} for x in xs[:4]]
    return f(good), f(bad)


def markets():
    out, asof = [], {}
    for name, sym in MARKETS:
        try:
            j = json.loads(get(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.request.quote(sym)}?range=10d&interval=1d"))
            r = j["chart"]["result"][0]
            q = r["indicators"]["quote"][0]
            ts = r["timestamp"]
            rows = [(t, o, c) for t, o, c in zip(ts, q["open"], q["close"]) if c is not None]
            # 오늘(KST) 장중 미완성 봉 제외: 국내 지수는 오늘 날짜 봉을 버린다
            tz = timezone(timedelta(seconds=r["meta"].get("gmtoffset", 0)))
            if sym in ("^KS11", "^KQ11"):
                rows = [x for x in rows if datetime.fromtimestamp(x[0], tz).date() < NOW.date()]
            t, o, c = rows[-1]
            pc = rows[-2][2]
            d = datetime.fromtimestamp(t, tz)
            asof[name] = f"{d.month}/{d.day}"
            if sym == "^TNX":
                val, chg = f"{c:.3f}%", f"{(c - pc) * 100:+.1f}bp"
            elif sym == "KRW=X":
                val, chg = f"{c:,.1f}", f"{c - pc:+.1f}원"
            else:
                val, chg = f"{c:,.2f}", f"{(c / pc - 1) * 100:+.2f}%"
            diff = c - pc
            out.append({"name": name, "value": val, "change": chg,
                        "dir": "up" if diff > 0 else "down" if diff < 0 else "flat",
                        "note": (f"시가 {o:,.2f}" if o and sym not in ("KRW=X", "^TNX") else "Yahoo 기준" if sym == "KRW=X" else "")})
        except Exception as e:
            print(f"market fail {sym}: {e}", file=sys.stderr)
            out.append({"name": name, "value": "확인 불가", "change": "-", "dir": "flat", "note": ""})
    return out, asof


SKY = {0: "맑음", 1: "대체로 맑음", 2: "구름 조금", 3: "흐림", 45: "안개", 48: "안개", 51: "이슬비", 53: "이슬비", 55: "이슬비",
       61: "비", 63: "비", 65: "강한 비", 66: "어는 비", 67: "어는 비", 71: "눈", 73: "눈", 75: "많은 눈", 77: "눈",
       80: "소나기", 81: "소나기", 82: "강한 소나기", 85: "눈", 86: "많은 눈", 95: "뇌우", 96: "뇌우", 99: "뇌우"}


def weather():
    lat = ",".join(str(c[1]) for c in CITIES)
    lon = ",".join(str(c[2]) for c in CITIES)
    try:
        j = json.loads(get(f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
                           "&daily=weather_code,temperature_2m_min,temperature_2m_max&timezone=Asia%2FSeoul&forecast_days=1"))
        j = j if isinstance(j, list) else [j]
        return [{"city": c[0], "sky": SKY.get(x["daily"]["weather_code"][0], ""),
                 "low": str(round(x["daily"]["temperature_2m_min"][0])), "high": str(round(x["daily"]["temperature_2m_max"][0]))}
                for c, x in zip(CITIES, j)]
    except Exception as e:
        print(f"weather fail: {e}", file=sys.stderr)
        return [{"city": c[0], "sky": "", "low": "", "high": ""} for c in CITIES]


def main(out):
    ms, asof = markets()
    sections, pool = collect_news()
    good, bad = signals(pool)
    m = {x["name"]: x for x in ms}
    fmt = lambda k: f"{k} {m[k]['value']}({m[k]['change']})" if m[k]["value"] != "확인 불가" else f"{k} 확인 불가"
    top = next((s["items"][0]["title"] for s in sections if s["items"]), "")
    summary = (f"{fmt('KOSPI')}, {fmt('KOSDAQ')}. 뉴욕 {fmt('S&P 500')}, {fmt('NASDAQ')}. "
               f"원/달러 {m['원/달러']['value']}, WTI {m['WTI']['value']}달러. 주요 뉴스: {top}")
    y = NOW - timedelta(days=1)
    d = {"date": f"{NOW:%Y.%m.%d} ({WD[NOW.weekday()]})",
         "window": f"{y:%m.%d}({WD[y.weekday()]}) 18:00 ~ {NOW:%m.%d}({WD[NOW.weekday()]}) 08:00",
         "market_asof": f"국내 {asof.get('KOSPI', '-')} · 미국 {asof.get('S&P 500', '-')}(현지) 종가 · Yahoo Finance",
         "weather": weather(), "markets": ms, "summary": summary, "good": good, "bad": bad, "sections": sections}
    json.dump(d, open(out, "w"), ensure_ascii=False, indent=1)
    print("ok", out, sum(len(s["items"]) for s in sections), "items")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "news.json")
