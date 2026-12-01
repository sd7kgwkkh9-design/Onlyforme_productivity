"""0.15.8 — 하루 화면의 시간대별 날씨·공휴일 표시, 프로젝트 칩의 기간 / 고침: 위젯 달력의 날짜 높이, 영어로 나오던 공휴일 이름"""

import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_day_cell_content_sticks_to_top():
    with open(os.path.join(ROOT, "static", "widget", "scriptable-widget.js"), encoding="utf-8") as f:
        s = f.read()
    cell = s.split("function dayCell(")[1].split("\n}\n")[0]
    # 크기를 정한 칸은 내용을 가운데에 두므로, 마지막에 Spacer를 넣어 위로 붙인다
    assert cell.rstrip().splitlines()[-1].strip().startswith("c.addSpacer();")


def test_holiday_names_are_korean_on_an_english_server(monkeypatch):
    pytest.importorskip("holidays")
    for key in ("LANG", "LC_ALL", "LC_MESSAGES", "LANGUAGE"):
        monkeypatch.setenv(key, "en_US.UTF-8")
    from api import korean_holidays
    names = korean_holidays(2026)
    assert names["2026-12-25"] == "크리스마스"
    assert names["2026-09-25"] == "추석"


def js(name):
    with open(os.path.join(ROOT, "static", "js", name), encoding="utf-8") as f:
        return f.read()


def test_day_title_colors_and_holiday_name():
    s = js("sheet.js")
    head = s.split("  setHead(")[1].split("\n  }\n")[0]
    assert "is-sun" in head and "is-sat" in head and "sheet-holiday" in head
    day = s.split("  async renderDay(")[1].split("\n  }\n")[0]
    assert "holidayOn(date)" in day and "{ day: date" in day
    assert "export async function holidayOn(" in js("holidays.js")


def test_day_view_shows_key_hours_weather():
    w = js("weather.js")
    assert "export function weatherHours(" in w
    hours = w.split("const KEY_HOURS = ")[1].split("\n")[0]
    assert [int(h) for h in __import__("re").findall(r"\[(\d+), '", hours)] == [9, 12, 15, 18, 21]
    s = js("sheet.js")
    assert "weatherHours(date)" in s.split("  dayTop(")[1].split("\n  }\n")[0]
    assert "weatherHours(this.day)" in s.split("  updateWeather(")[1].split("\n  }\n")[0]


def test_project_chip_shows_period_not_dday():
    s = js("strip.js")
    chip = s.split("const projectChips")[1].split("const group")[0]
    assert "periodText(p)" in chip and "ddayLabel" not in chip


def test_holiday_names_are_everyday_names():
    pytest.importorskip("holidays")
    from api import friendly_holiday_name, korean_holidays
    assert friendly_holiday_name("기독탄신일 대체 휴일") == "크리스마스 대체 휴일"
    assert friendly_holiday_name("개천절; 추석") == "개천절 · 추석"
    names = korean_holidays(2026)
    assert names["2026-01-01"] == "신정"
    assert not any(";" in n or "기독탄신일" in n for n in names.values())
