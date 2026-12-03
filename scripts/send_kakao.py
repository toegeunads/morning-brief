#!/usr/bin/env python3
"""docs/latest.json 을 읽어 카카오톡 '나에게 보내기'로 요약 카드를 발송한다.
환경변수: KAKAO_REST_KEY, KAKAO_REFRESH_TOKEN, (선택) KAKAO_CLIENT_SECRET, PAGES_BASE
새 refresh_token 이 내려오면 GITHUB_OUTPUT 으로 넘겨 워크플로가 시크릿을 갱신한다."""
import json, os, sys, time, urllib.parse, urllib.request

TOKEN_URL = "https://kauth.kakao.com/oauth/token"
SEND_URL = "https://kapi.kakao.com/v2/api/talk/memo/default/send"


def post(url, data, headers=None, fatal=True):
    body = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(url, data=body, headers=headers or {})
    req.add_header("Content-Type", "application/x-www-form-urlencoded;charset=utf-8")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        msg = f"HTTP {e.code} {url}: {e.read().decode()}"
        if fatal:
            sys.exit(msg)
        return {"error": msg}


def fit_op(m, limit=14):
    """카드 표 오른쪽 값: '5,284.58 ▲1.21%' 형태, 길면 공백·소수점 순으로 줄인다."""
    arrow = {"up": "▲", "down": "▼"}.get(m.get("dir"), "")
    chg = m.get("change", "").lstrip("+-")
    v = m["value"]
    for cand in (f"{v} {arrow}{chg}", f"{v}{arrow}{chg}", f"{v.split('.')[0]} {arrow}{chg}", v):
        if len(cand) <= limit:
            return cand
    return v[:limit]


def build_card(d, url, base):
    """피드 템플릿: 헤더 이미지 + 지수 표(5행 + 합계행) + 핵심 한 줄 + 전체 보기 버튼."""
    m = {x["name"]: x for x in d.get("markets", [])}
    rows = [("KOSPI", "KOSPI"), ("KOSDAQ", "KOSDAQ"), ("S&P500", "S&P 500"), ("NASDAQ", "NASDAQ"), ("원/달러", "원/달러")]
    items = [{"item": label, "item_op": fit_op(m[k])} for label, k in rows if k in m]
    link = {"web_url": url, "mobile_web_url": url}
    top = ""
    for s in d.get("sections", []):
        if s.get("items"):
            top = s["items"][0]["title"]
            break
    date_short = d["date"].split(" ")[0][5:].replace(".", ".") + " " + (d["date"].split(" ")[1] if " " in d["date"] else "")
    card = {
        "object_type": "feed",
        "content": {
            "title": cut(top or "오늘의 브리핑", 60),
            "description": cut(d.get("summary", ""), 90),
            "image_url": f"{base}/assets/header.png",
            "image_width": 800, "image_height": 400,
            "link": link,
        },
        "item_content": {
            "profile_text": "Morning Brief",
            "title_image_text": cut(f"{date_short} 시황", 24),
            "title_image_category": "직전 거래일 종가",
            "items": items[:5],
        },
        "buttons": [{"title": "전체 브리핑 보기", "link": link}],
    }
    if "WTI" in m:
        card["item_content"]["sum"] = "WTI"
        card["item_content"]["sum_op"] = fit_op(m["WTI"])
    return card


def refresh():
    data = {"grant_type": "refresh_token",
            "client_id": os.environ["KAKAO_REST_KEY"],
            "refresh_token": os.environ["KAKAO_REFRESH_TOKEN"]}
    if os.environ.get("KAKAO_CLIENT_SECRET"):
        data["client_secret"] = os.environ["KAKAO_CLIENT_SECRET"]
    res = post(TOKEN_URL, data)
    new_rt = res.get("refresh_token")
    if new_rt and os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write(f"new_refresh_token={new_rt}\n")
        print("refresh_token 갱신됨")
    return res["access_token"]


LIMIT = 200  # 카카오 텍스트 템플릿 글자 수 제한


def cut(s, n):
    return s if len(s) <= n else s[: n - 1] + "…"


def pack(header, lines):
    """header + lines 를 200자 이하 메시지 여러 개로 나눈다. 여러 통이면 [섹션 1/2] 표기."""
    chunks, cur = [], []
    for ln in lines:
        trial = "\n".join([header + " 0/0"] + cur + [ln])
        if cur and len(trial) > LIMIT:
            chunks.append(cur)
            cur = []
        cur.append(ln)
    if cur:
        chunks.append(cur)
    n = len(chunks)
    return ["\n".join([header if n == 1 else f"{header} {i}/{n}"] + c) for i, c in enumerate(chunks, 1)]


def build_messages(d):
    msgs = []
    arrow = {"up": "▲", "down": "▼"}
    mk = [f'{m["name"]} {m["value"]} {arrow.get(m.get("dir"), "")}{m.get("change", "").lstrip("+-")}'.strip()
          for m in d.get("markets", [])]
    msgs += pack(f'[Morning Brief] {d["date"]}', mk)
    if d.get("summary"):
        msgs += pack("[시황]", [d["summary"]]) if len(d["summary"]) <= LIMIT - 10 else [cut("[시황]\n" + d["summary"], LIMIT)]
    if d.get("good"):
        msgs += pack("[호재]", [f'+ {cut(x["title"], 60)}' for x in d["good"]])
    if d.get("bad"):
        msgs += pack("[악재]", [f'- {cut(x["title"], 60)}' for x in d["bad"]])
    for s in d.get("sections", []):
        lines = [f'{i}. {cut(it["title"], 55)}' for i, it in enumerate(s.get("items", []), 1)]
        msgs += pack(f'[{s["name"]}]', lines)
    return msgs


def main():
    d = json.load(open("docs/latest.json", encoding="utf-8"))
    base = os.environ["PAGES_BASE"].rstrip("/")
    url = f'{base}/{d["file"]}'
    token = refresh()
    auth = {"Authorization": f"Bearer {token}"}
    res = post(SEND_URL, {"template_object": json.dumps(build_card(d, url, base), ensure_ascii=False)},
               auth, fatal=False)
    if res.get("result_code") == 0:
        print("카톡 카드 1통 발송 완료:", url)
        return
    print("카드 발송 실패, 텍스트로 대체:", res)
    msgs = build_messages(d)[:1]
    for i, text in enumerate(msgs, 1):
        template = {"object_type": "text", "text": text,
                    "link": {"web_url": url, "mobile_web_url": url},
                    "button_title": "전체 보기"}
        res = post(SEND_URL, {"template_object": json.dumps(template, ensure_ascii=False)},
                   {"Authorization": f"Bearer {token}"})
        if res.get("result_code") != 0:
            sys.exit(f"{i}번째 발송 실패: {res}")
        time.sleep(0.7)  # 순서 유지
    print(f"카톡 {len(msgs)}통 발송 완료:", url)


if __name__ == "__main__":
    main()
