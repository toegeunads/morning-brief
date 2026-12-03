#!/usr/bin/env python3
"""docs/latest.json 을 읽어 카카오톡 '나에게 보내기'로 요약 카드를 발송한다.
환경변수: KAKAO_REST_KEY, KAKAO_REFRESH_TOKEN, (선택) KAKAO_CLIENT_SECRET, PAGES_BASE
새 refresh_token 이 내려오면 GITHUB_OUTPUT 으로 넘겨 워크플로가 시크릿을 갱신한다."""
import json, os, sys, time, urllib.parse, urllib.request

TOKEN_URL = "https://kauth.kakao.com/oauth/token"
SEND_URL = "https://kapi.kakao.com/v2/api/talk/memo/default/send"


def post(url, data, headers=None):
    body = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(url, data=body, headers=headers or {})
    req.add_header("Content-Type", "application/x-www-form-urlencoded;charset=utf-8")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code} {url}: {e.read().decode()}")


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
    url = f'{os.environ["PAGES_BASE"].rstrip("/")}/{d["file"]}'
    token = refresh()
    msgs = build_messages(d)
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
