"""1.0.0 — 공유·인쇄는 설정 안으로, 월간 칸 위쪽 줄 넘침, null 글자, 코드 정리"""

import glob
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def js(name):
    return read("static", "js", name)


def text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def test_share_items_live_in_the_settings_menu():
    html = read("templates", "index.html")
    assert 'id="btn-share"' not in html and 'id="share-menu"' not in html
    share = js("share.js")
    assert "export function shareItems(" in share and "initShare" not in share
    for tab in ("'share'", "'ics'", "'widget'"):
        assert f"onOpenLinks({tab})" in share
    settings = js("settings.js")
    assert "menu-share" in settings and "hooks.shareItems({ close:" in settings
    assert "공유 링크 · 캘린더 구독 · 위젯…" not in settings      # 겹치던 항목은 하나로
    assert "shareItems: ({ close }) => shareItems(" in js("main.js")


def test_month_cell_top_row_never_spills_into_the_next_cell():
    css = read("static", "css", "style.css")
    assert ".fc .fc-daygrid-day-top .wx { flex-shrink: 1; min-width: 0; overflow: hidden; }" in css
    # 스티커·일기 점이 있는 날은 날씨를 더 일찍 줄인다
    assert re.search(r"@container \(max-width: \d+px\) \{ \.fc-daygrid-day-top:is\(:has\(\.day-sticker\), :has\(\.diary-dot\)\) \.wx-rain", css)
    assert re.search(r"\.fc-daygrid-day-top:has\(\.day-sticker\):has\(\.diary-dot\) \.wx \{ display: none; \}", css)


def call_args(src, start):
    """src[start]이 '(' 바로 뒤일 때, 그 호출의 맨 바깥 인자들"""
    depth, cur, args, i = 1, "", [], start
    while i < len(src) and depth:
        c = src[i]
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        if depth == 1 and c == ",":
            args.append(cur)
            cur = ""
        elif depth:
            cur += c
        i += 1
    return [*args, cur]


def test_no_null_text_from_dom_calls():
    """replaceChildren·append·prepend는 null을 'null' 글자로 넣는다 → 조건부 자식은 배열로 펼쳐야 한다"""
    bad = []
    for path in glob.glob(os.path.join(ROOT, "static", "js", "*.js")):
        s = text(path)
        for m in re.finditer(r"\.(?:replaceChildren|append|prepend)\(", s):
            for arg in call_args(s, m.end()):
                if re.search(r"\?[^?]*:\s*null\s*$", arg.strip(), re.DOTALL):
                    bad.append(f"{os.path.basename(path)}: {arg.strip()[:60]}")
    assert not bad, bad


def test_korean_time_is_defined_once():
    owners = [os.path.basename(p) for p in glob.glob(os.path.join(ROOT, "*.py"))
              if 'ZoneInfo("Asia/Seoul")' in text(p)]
    assert owners == ["db.py"]
    from db import KST, now_kst, today_kst
    assert now_kst().tzinfo is KST and today_kst() == now_kst().date()


def test_shared_helpers_are_not_copied_around():
    utils = js("utils.js")
    for name in ("export const pad", "export const idle", "export function showError"):
        assert name in utils
    for path in glob.glob(os.path.join(ROOT, "static", "js", "*.js")):
        if path.endswith("utils.js"):
            continue
        s = text(path)
        assert "const pad = (n) =>" not in s and "const idle = (fn) =>" not in s and "function showError(" not in s, path
