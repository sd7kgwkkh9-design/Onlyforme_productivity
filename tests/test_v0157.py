"""0.15.7 — 크게 위젯: 이번 달 달력만, 날마다 일정 제목 / 아주 크게 위젯: 크게 달력 + 아래에 오늘 일정·D-day"""

import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def test_month_sends_titles_and_counts_the_rest(tmp_path):
    import auth
    from app import create_app
    from links import MONTH_EVENTS_PER_DAY, today_kst
    auth.save_password(str(tmp_path), "secret1")
    app = create_app(str(tmp_path / "calendar.db"))
    app.config["TESTING"] = True
    c = app.test_client()
    c.post("/login", data={"password": "secret1"})
    day = today_kst()
    for k in range(MONTH_EVENTS_PER_DAY + 2):
        assert c.post("/api/items", json={"title": f"일정{k}", "dates": [day.isoformat()]}).status_code == 201
    link = c.post("/api/links", json={"kind": "widget", "label": "폰"}).get_json()
    m = c.get("/w/" + link["url"].split("/w/")[1]).get_json()["month"]
    key = str(day.day)
    assert [e["title"] for e in m["events"][key]] == [f"일정{k}" for k in range(MONTH_EVENTS_PER_DAY)]
    assert m["more"][key] == 2
    assert len(m["dots"][key]) >= 1                       # 예전 스크립트용
    assert all(isinstance(v, str) for v in m["holiday_names"].values())


def test_large_widget_is_month_only():
    s = read("static", "widget", "scriptable-widget.js")
    large = s.split("function large(")[1].split("\nfunction ")[0]
    assert "todayList(" not in large and "monthGrid(" in large and "largeSize()" in large
    assert "dayCell(" in s.split("function monthGrid(")[1].split("\nfunction ")[0]
    cell = s.split("function dayCell(")[1].split("\nfunction ")[0]
    assert "m.events" in cell and "holiday_names" in cell and "+${" in cell


def script():
    with open(os.path.join(ROOT, "static", "widget", "scriptable-widget.js"), encoding="utf-8") as f:
        return f.read()


def body_of(s, name):
    return s.split(f"function {name}(")[1].split("\nfunction ")[0]


def test_portrait_family_gets_its_own_layout():
    s = script()
    start = s.split("// ---------------------------------------------------------------- 시작")[1]
    portrait = start.index("/portrait/i.test(family)) extraLarge(w, data)")
    assert portrait < start.index('family === "large"')        # extraLargePortrait가 크게·중간으로 빠지지 않게
    xl = body_of(s, "extraLarge")
    assert "monthGrid(" in xl and "todayList(" in xl and "ddayColumn(" in xl and "footer(" in xl
    assert "ddayColumn(body, data.ddays)" in body_of(s, "medium")


def test_extra_large_height_from_large_and_small():
    s = script()
    size = body_of(s, "largeSize")
    known = {int(k): (int(a), int(b), int(c)) for k, a, b, c in re.findall(r"(\d+): \[(\d+), (\d+), (\d+)\]", size)}
    assert known[393] == (338, 354, 158)
    _, h, small = known[393]
    assert h * 2 - small == 550                                  # 4×6 칸 = 크게 높이 × 2 - 작게 한 변
    assert all(h > small for _, h, small in known.values())
