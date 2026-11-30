"""0.15.6 — 반복하는 일의 시간도 24시간 고르기로"""

import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def test_repeat_form_uses_24h_time_select():
    js = read("static", "js", "repeats.js")
    assert "timeSelect(" in js and "type: 'time'" not in js
    assert "time: time.value," in js            # 시를 '--'로 두면 null


def test_no_native_time_inputs_left():
    # 브라우저 기본 시간 입력은 기기 설정에 따라 오전/오후로 나와서 쓰지 않는다
    for name in os.listdir(os.path.join(ROOT, "static", "js")):
        if name.endswith(".js"):
            assert not re.search(r"type: 'time'", read("static", "js", name)), name
    for name in os.listdir(os.path.join(ROOT, "templates")):
        assert 'type="time"' not in read("templates", name), name
