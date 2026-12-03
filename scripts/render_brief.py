#!/usr/bin/env python3
"""Morning Brief renderer: news.json -> brief.html (email-safe, inline styles, mobile-first)."""
import json, sys, html

E = html.escape
INK, SUB, MUTE, LINE = "#1d1d1f", "#515154", "#8e8e93", "rgba(29,29,31,0.08)"
UP, DOWN = "#c8463d", "#2f62c4"  # 한국식: 상승 적색 / 하락 청색 (톤 다운)
FONT = "-apple-system,BlinkMacSystemFont,'Apple SD Gothic Neo','Pretendard','Malgun Gothic','Noto Sans KR',sans-serif"
GLASS = ("background-color:#ffffff;background:rgba(255,255,255,0.78);"
         "border:1px solid rgba(255,255,255,0.95);border-radius:22px;"
         "box-shadow:0 10px 30px rgba(30,40,60,0.07),inset 0 1px 0 rgba(255,255,255,0.9);")


def card(inner, pad="22px 20px"):
    return (f'<tr><td style="padding:0 14px 14px 14px;">'
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="{GLASS}">'
            f'<tr><td style="padding:{pad};">{inner}</td></tr></table></td></tr>')


def label(text, right=""):
    r = f'<td align="right" style="font-size:11px;color:{MUTE};">{E(right)}</td>' if right else ""
    return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-bottom:14px;"><tr>'
            f'<td style="font-size:12px;font-weight:700;letter-spacing:1.5px;color:{MUTE};">{E(text)}</td>{r}</tr></table>')


def tile(m, left=True):
    d = m.get("dir", "flat")
    col = UP if d == "up" else DOWN if d == "down" else SUB
    arrow = "▲ " if d == "up" else "▼ " if d == "down" else ""
    pad = "0 5px 10px 0" if left else "0 0 10px 5px"
    return (f'<td width="50%" valign="top" style="padding:{pad};">'
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
            f'style="background:rgba(246,247,250,0.85);background-color:#f6f7fa;border:1px solid rgba(255,255,255,0.9);border-radius:16px;">'
            f'<tr><td style="padding:14px 14px 12px 14px;">'
            f'<div style="font-size:12px;color:{MUTE};font-weight:600;">{E(m["name"])}</div>'
            f'<div style="font-size:20px;font-weight:700;color:{INK};margin-top:4px;letter-spacing:-0.3px;">{E(m["value"])}</div>'
            f'<div style="font-size:12px;font-weight:600;color:{col};margin-top:2px;">{arrow}{E(m.get("change",""))}</div>'
            f'<div style="font-size:10px;color:{MUTE};margin-top:4px;">{E(m.get("note",""))}</div>'
            f'</td></tr></table></td>')


def markets_html(ms):
    rows = ""
    for i in range(0, len(ms), 2):
        pair = ms[i:i + 2]
        cells = "".join(tile(m, j == 0) for j, m in enumerate(pair))
        if len(pair) == 1:
            cells += '<td width="50%"></td>'
        rows += f"<tr>{cells}</tr>"
    return f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="table-layout:fixed;">{rows}</table>'


def signal_list(title, items, mark):
    out = (f'<div style="font-size:13px;font-weight:700;color:{INK};margin:18px 0 8px 0;">'
           f'<span style="display:inline-block;width:18px;color:{SUB};">{mark}</span>{E(title)}</div>')
    for it in items:
        out += (f'<div style="padding:9px 0;border-top:1px solid {LINE};">'
                f'<a href="{E(it["url"])}" style="color:{INK};text-decoration:none;font-size:14px;line-height:1.45;font-weight:500;word-break:keep-all;">{E(it["title"])}</a>'
                f'<div style="font-size:11px;color:{MUTE};margin-top:3px;">{E(it.get("source",""))}</div></div>')
    return out


def section_html(sec):
    out = (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-bottom:6px;"><tr>'
           f'<td style="font-size:19px;font-weight:800;color:{INK};letter-spacing:-0.4px;">{E(sec["name"])}</td>'
           f'<td align="right" style="font-size:11px;color:{MUTE};">주요 {len(sec["items"])}건</td></tr></table>')
    for i, it in enumerate(sec["items"], 1):
        top = "" if i == 1 else f"border-top:1px solid {LINE};"
        sub = f'<div style="font-size:13px;color:{SUB};line-height:1.5;margin-top:4px;word-break:keep-all;">{E(it["sub"])}</div>' if it.get("sub") else ""
        out += (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="{top}"><tr>'
                f'<td width="26" valign="top" style="padding:13px 0;font-size:13px;font-weight:700;color:{MUTE};">{i:02d}</td>'
                f'<td valign="top" style="padding:13px 0;">'
                f'<a href="{E(it["url"])}" style="color:{INK};text-decoration:none;font-size:15px;font-weight:700;line-height:1.4;letter-spacing:-0.2px;word-break:keep-all;">{E(it["title"])}</a>'
                f'{sub}<div style="font-size:11px;color:{MUTE};margin-top:5px;">{E(it.get("source",""))}</div>'
                f'</td></tr></table>')
    return out


def weather_html(ws):
    """날짜 아래 작은 날씨 줄: 3열 x 2행. 항목 {city, sky, low, high}"""
    if not ws:
        return ""
    cells = []
    for w in ws:
        lo, hi = w.get("low", ""), w.get("high", "")
        temp = f"{lo}° / {hi}°" if lo != "" and hi != "" else "확인 불가"
        cells.append(f'<td width="33%" valign="top" style="padding:6px 4px;">'
                     f'<div style="font-size:12px;font-weight:700;color:{INK};">{E(w["city"])}'
                     f'<span style="font-weight:500;color:{SUB};"> {E(w.get("sky", ""))}</span></div>'
                     f'<div style="font-size:11px;color:{MUTE};margin-top:1px;">{E(temp)}</div></td>')
    rows = "".join(f"<tr>{''.join(cells[i:i + 3])}</tr>" for i in range(0, len(cells), 3))
    return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
            f'style="margin-top:14px;border-top:1px solid {LINE};table-layout:fixed;">'
            f'<tr><td colspan="3" style="padding:10px 4px 2px 4px;font-size:10px;font-weight:700;letter-spacing:1.5px;color:{MUTE};">'
            f'WEATHER <span style="font-weight:500;letter-spacing:0;">오늘 최저 / 최고</span></td></tr>{rows}</table>')


def render(d):
    sec_names = " · ".join(s["name"] for s in d["sections"])
    head = (f'<div style="font-size:11px;font-weight:700;letter-spacing:2px;color:{MUTE};">MORNING BRIEF</div>'
            f'<div style="font-size:26px;font-weight:800;color:{INK};margin-top:6px;letter-spacing:-0.6px;">{E(d["date"])}</div>'
            f'<div style="font-size:12px;color:{SUB};margin-top:6px;">수집 구간 {E(d["window"])}</div>'
            f'<div style="font-size:12px;color:{MUTE};margin-top:2px;">{E(sec_names)}</div>'
            + weather_html(d.get("weather", [])))
    dash = label("MARKET", d.get("market_asof", "")) + markets_html(d["markets"])
    if d.get("summary"):
        dash += (f'<div style="margin-top:14px;padding:12px 14px;background:rgba(29,29,31,0.04);background-color:#f3f4f6;'
                 f'border-radius:14px;font-size:13px;line-height:1.55;color:{SUB};">{E(d["summary"])}</div>')
    dash += signal_list("호재", d.get("good", []), "+") + signal_list("악재", d.get("bad", []), "−")
    body = card(head, "26px 22px") + card(dash) + "".join(card(section_html(s)) for s in d["sections"])
    foot = (f'<tr><td align="center" style="padding:8px 24px 32px 24px;font-size:11px;line-height:1.6;color:{MUTE};">'
            f'주요 일간지·경제지 기사 기준 자동 스크랩 · 지수는 직전 거래일 종가<br>제목을 누르면 원문으로 이동합니다</td></tr>')
    return f'''<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light only">
<title>Morning Brief {E(d["date"])}</title></head>
<body style="margin:0;padding:0;background-color:#eceef2;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" bgcolor="#eceef2"
 style="background-color:#eceef2;background-image:linear-gradient(160deg,#f4f5f8 0%,#e6e9ef 45%,#eef0f3 100%);font-family:{FONT};">
<tr><td align="center" style="padding:18px 0;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:640px;width:100%;">
{body}{foot}
</table></td></tr></table></body></html>'''


if __name__ == "__main__":
    src, dst = sys.argv[1], sys.argv[2]
    with open(src, encoding="utf-8") as f:
        data = json.load(f)
    with open(dst, "w", encoding="utf-8") as f:
        f.write(render(data))
    print("ok", dst)
