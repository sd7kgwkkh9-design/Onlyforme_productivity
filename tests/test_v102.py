"""1.0.2 — 고침: 월간 칸에서 공휴일 이름과 날씨가 겹치던 것"""

import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def css():
    with open(os.path.join(ROOT, "static", "css", "style.css"), encoding="utf-8") as f:
        return f.read()


def test_holiday_with_weather_keeps_only_the_icon():
    s = css()
    # 공휴일 칸의 날씨는 기온·비 올 확률을 숨기고 아이콘만 남긴다
    assert ".fc td.fc-daygrid-day:has(.holiday-bg) .fc-daygrid-day-top .wx :is(.wx-temp, .wx-rain) { display: none; }" in s


def test_holiday_name_moves_left_of_the_weather_icon():
    s = css()
    rule = re.search(r"\.fc td\.fc-daygrid-day:has\(\.holiday-bg\):has\(\.fc-daygrid-day-top \.wx\) \.holiday-name \{([^}]*)\}", s)
    assert rule, "날씨가 있는 공휴일의 이름 자리"
    body = rule.group(1)
    # 아이콘 자리만큼 오른쪽을 비우고, 날짜 숫자와도 닿지 않게 폭을 줄인다 (둘 다 글자 크기 배율을 따른다)
    assert re.search(r"right: calc\(\d+px \+ \d+px \* var\(--fs\)\)", body)
    assert re.search(r"max-width: calc\(100% - \d+px - \d+px \* var\(--fs\)\)", body)
