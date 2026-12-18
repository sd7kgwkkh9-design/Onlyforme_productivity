"""1.0.1 — 반복하는 일 순서 바꾸기"""

from datetime import date

import auth
from app import create_app


def client(tmp_path):
    auth.save_password(str(tmp_path), "secret1")
    app = create_app(str(tmp_path / "calendar.db"))
    app.config["TESTING"] = True
    c = app.test_client()
    c.post("/login", data={"password": "secret1"})
    return c


def test_reorder_repeats_changes_list_and_day_order(tmp_path):
    c = client(tmp_path)
    day = date(2026, 12, 21)   # 월요일
    assert day.weekday() == 0
    ids = [c.post("/api/repeats", json={"title": t, "freq": "weekly", "weekdays": [1], "start": "2026-12-01"}).get_json()["id"]
           for t in ("분리수거", "동아리", "영어")]
    new = [ids[2], ids[0], ids[1]]
    r = c.put("/api/repeats/order", json={"ids": new})
    assert r.status_code == 200 and r.get_json()["ids"] == new
    assert [x["id"] for x in c.get("/api/repeats?today=2026-12-18").get_json()] == new
    shown = c.get(f"/api/day/{day.isoformat()}").get_json()["repeats"]
    assert [x["title"] for x in shown] == ["영어", "분리수거", "동아리"]


def test_reorder_repeats_needs_every_id_once(tmp_path):
    c = client(tmp_path)
    a = c.post("/api/repeats", json={"title": "월세", "freq": "monthly", "month_day": 25}).get_json()["id"]
    b = c.post("/api/repeats", json={"title": "카드값", "freq": "monthly", "month_day": 0}).get_json()["id"]
    assert c.put("/api/repeats/order", json={"ids": [a]}).status_code == 409   # 다른 기기에서 바뀐 목록
    assert c.put("/api/repeats/order", json={"ids": [a, a]}).status_code == 409
    assert c.put("/api/repeats/order", json={"ids": [b, a]}).status_code == 200
