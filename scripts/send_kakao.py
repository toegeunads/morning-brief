#!/usr/bin/env python3
"""docs/latest.json 을 읽어 카카오톡 '나에게 보내기'로 요약 카드를 발송한다.
환경변수: KAKAO_REST_KEY, KAKAO_REFRESH_TOKEN, (선택) KAKAO_CLIENT_SECRET, PAGES_BASE
새 refresh_token 이 내려오면 GITHUB_OUTPUT 으로 넘겨 워크플로가 시크릿을 갱신한다."""
import json, os, sys, urllib.parse, urllib.request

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


def build_text(d):
    m = {x["name"]: x for x in d.get("markets", [])}
    def q(name):
        x = m.get(name)
        return f'{name} {x["value"]}({x["change"]})' if x else ""
    lines = [f'[Morning Brief] {d["date"]}', " · ".join(filter(None, [q("KOSPI"), q("S&P 500")])), ""]
    heads = [s["items"][0]["title"] for s in d["sections"] if s.get("items")][:3]
    lines += [f"- {h}" for h in heads]
    text = "\n".join(lines)
    return text if len(text) <= 200 else text[:197] + "..."  # 텍스트 템플릿 200자 제한


def main():
    d = json.load(open("docs/latest.json", encoding="utf-8"))
    url = f'{os.environ["PAGES_BASE"].rstrip("/")}/{d["file"]}'
    template = {"object_type": "text", "text": build_text(d),
                "link": {"web_url": url, "mobile_web_url": url},
                "button_title": "전체 보기"}
    token = refresh()
    res = post(SEND_URL, {"template_object": json.dumps(template, ensure_ascii=False)},
               {"Authorization": f"Bearer {token}"})
    if res.get("result_code") != 0:
        sys.exit(f"발송 실패: {res}")
    print("카톡 발송 완료:", url)


if __name__ == "__main__":
    main()
