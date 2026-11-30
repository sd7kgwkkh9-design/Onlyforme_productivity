"""0.15.5 — 이어서 보기, 메모장 순서 바꾸기"""

import os
from datetime import timedelta

from icalendar import Calendar

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def post(client, path, body, status=201):
    res = client.post(path, json=body)
    assert res.status_code == status, res.get_json()
    return res.get_json()


def put(client, path, body, status=200):
    res = client.put(path, json=body)
    assert res.status_code == status, res.get_json()
    return res.get_json()


def trip(client, dates, **extra):
    return post(client, "/api/items", {"title": "제주 여행", "dates": dates, "span": True, **extra})


def calendar_items(client, start, end):
    return client.get(f"/api/calendar?start={start}&end={end}").get_json()["items"]


# ================================================================ 이어서 보기
def test_span_is_off_by_default_and_saved_when_on(client):
    alba = post(client, "/api/items", {"title": "알바", "dates": ["2026-12-01", "2026-12-02", "2026-12-03"]})
    assert alba["span"] is False
    t = trip(client, ["2026-12-20", "2026-12-21", "2026-12-22", "2026-12-23"])
    assert t["span"] is True
    # 수정할 때 span을 안 보내면 그대로 (옛 화면에서 저장해도)
    again = put(client, f"/api/items/{t['id']}", {"title": "제주 여행!", "dates": t["dates"]})
    assert again["span"] is True
    off = put(client, f"/api/items/{t['id']}/span", {"span": False})
    assert off["span"] is False
    put(client, f"/api/items/{t['id']}/span", {"span": "yes"}, status=400)


def test_occurrences_carry_the_whole_run_even_outside_the_range(client):
    t = trip(client, ["2026-11-29", "2026-11-30", "2026-12-01", "2026-12-02", "2026-12-10"])
    items = [o for o in calendar_items(client, "2026-12-01", "2026-12-15") if o["id"] == t["id"]]
    by_date = {o["date"]: o for o in items}
    assert by_date["2026-12-01"]["run_start"] == "2026-11-29" and by_date["2026-12-01"]["run_end"] == "2026-12-02"
    assert "run_start" not in by_date["2026-12-10"]          # 하루짜리 덩어리는 막대가 아니다
    assert all(o["span"] for o in items)
    # 이어서 보기를 안 켠 일정도 덩어리는 알려 준다 (오른쪽 클릭 메뉴에서 켤 수 있게)
    alba = post(client, "/api/items", {"title": "알바", "dates": ["2026-12-03", "2026-12-04"]})
    o = next(o for o in calendar_items(client, "2026-12-03", "2026-12-04") if o["id"] == alba["id"])
    assert o["span"] is False and o["run_start"] == "2026-12-03" and o["run_end"] == "2026-12-04"


def test_moving_and_resizing_a_run_keeps_other_dates(client):
    t = trip(client, ["2026-12-20", "2026-12-21", "2026-12-22", "2026-12-28"])
    moved = put(client, f"/api/items/{t['id']}/run", {"from": "2026-12-21", "start": "2026-12-24", "end": "2026-12-26"})
    assert moved["dates"] == ["2026-12-24", "2026-12-25", "2026-12-26", "2026-12-28"]
    longer = put(client, f"/api/items/{t['id']}/run", {"from": "2026-12-24", "start": "2026-12-23", "end": "2026-12-27"})
    assert longer["dates"] == ["2026-12-23", "2026-12-24", "2026-12-25", "2026-12-26", "2026-12-27", "2026-12-28"]
    put(client, f"/api/items/{t['id']}/run", {"from": "2026-12-01", "start": "2026-12-02", "end": "2026-12-03"}, status=400)
    put(client, f"/api/items/{t['id']}/run", {"from": "2026-12-24", "start": "2026-12-05", "end": "2026-12-03"}, status=400)
    put(client, f"/api/items/{t['id']}/run", {"from": "2026-12-24", "start": "2026-01-01", "end": "2027-12-31"}, status=400)


def test_run_keeps_its_place_in_the_day_list(client):
    first = post(client, "/api/items", {"title": "먼저", "dates": ["2026-12-21"]})
    t = trip(client, ["2026-12-20", "2026-12-21"])
    put(client, "/api/days/2026-12-21/order", {"item_ids": [t["id"], first["id"]]})
    put(client, f"/api/items/{t['id']}/run", {"from": "2026-12-20", "start": "2026-12-21", "end": "2026-12-23"})
    day = [o["id"] for o in calendar_items(client, "2026-12-21", "2026-12-22")]
    assert day == [t["id"], first["id"]]          # 두 기간에 다 있는 날짜는 순서 그대로


def test_copy_keeps_span(client):
    t = trip(client, ["2026-12-20", "2026-12-21"])
    copy = post(client, f"/api/items/{t['id']}/copy", {"dates": ["2027-01-10", "2027-01-11"]})
    assert copy["span"] is True


def test_shared_view_and_ics_show_one_bar(tmp_path):
    import auth
    from app import create_app
    from links import today_kst
    auth.save_password(str(tmp_path), "secret1")
    app = create_app(str(tmp_path / "calendar.db"))
    app.config["TESTING"] = True
    c = app.test_client()
    c.post("/login", data={"password": "secret1"})
    day = today_kst()
    dates = [(day + timedelta(days=k)).isoformat() for k in range(3)]
    post(c, "/api/items", {"title": "여행", "dates": dates, "span": True})
    post(c, "/api/items", {"title": "알바", "dates": dates})

    share = post(c, "/api/links", {"kind": "share", "label": "가족"})
    token = share["url"].rsplit("/", 1)[-1]
    got = c.get(f"/v/{token}/events?start={dates[0]}&end={(day + timedelta(days=3)).isoformat()}").get_json()["items"]
    trips = [o for o in got if o["title"] == "여행"]
    assert all(o["run_start"] == dates[0] and o["run_end"] == dates[-1] for o in trips)
    assert all("run_start" not in o for o in got if o["title"] == "알바")
    assert all("id" not in o for o in got)

    ics = post(c, "/api/links", {"kind": "ics", "label": "폰"})
    cal = Calendar.from_ical(c.get(ics["url"].replace("http://localhost", "")).data)
    events = [e for e in cal.walk("VEVENT") if str(e["SUMMARY"]) == "여행"]
    assert len(events) == 1
    assert events[0]["DTSTART"].dt == day and events[0]["DTEND"].dt == day + timedelta(days=3)
    assert len([e for e in cal.walk("VEVENT") if str(e["SUMMARY"]) == "알바"]) == 3


def test_month_view_draws_bars_and_week_view_labels_days():
    main = read("static", "js", "main.js")
    assert "function itemEvents(items)" in main and "durationEditable: true" in main
    assert "eventResize: (info) => resizeBar(info)" in main
    assert "eventOrder: '-duration,order'" in main
    assert "api.setRun(" in main and "toggleSpan(occ)" in main
    week = read("static", "js", "week.js")
    assert "일째" in week and "run-mid-start" in week
    sheet = read("static", "js", "sheet.js")
    assert "'이어서 보기'" in sheet and "span: spanInput.checked" in sheet and "function hasRun(dates)" in sheet


# ================================================================ 메모장 순서 바꾸기
def test_later_items_can_be_reordered_and_new_ones_come_first(client):
    a = post(client, "/api/items", {"title": "가"})
    b = post(client, "/api/items", {"title": "나"})
    c = post(client, "/api/items", {"title": "다"})
    def titles():
        return [t["title"] for t in client.get("/api/items/undated").get_json()]
    assert titles() == ["다", "나", "가"]
    put(client, "/api/items/undated/order", {"ids": [a["id"], c["id"], b["id"]]})
    assert titles() == ["가", "다", "나"]
    post(client, "/api/items", {"title": "새것"})
    assert titles()[0] == "새것"
    dated = post(client, "/api/items", {"title": "날짜", "dates": ["2026-12-01"]})
    put(client, "/api/items/undated/order", {"ids": [a["id"], dated["id"]]}, status=409)
    put(client, "/api/items/undated/order", {"ids": [a["id"], a["id"]]}, status=400)


def test_urgent_items_stay_on_top_after_reordering(client):
    a = post(client, "/api/items", {"title": "보통"})
    u = post(client, "/api/items", {"title": "급함", "urgent": True})
    put(client, "/api/items/undated/order", {"ids": [a["id"]]})
    assert next(t["title"] for t in client.get("/api/items/undated").get_json()) == "급함"
    assert u["urgent"]


def test_wishlist_reorder_within_star_groups(client):
    ids = [post(client, "/api/wishlist", {"title": t})["id"] for t in ["이어폰", "러닝화", "책"]]
    star = post(client, "/api/wishlist", {"title": "노트북", "starred": True})["id"]
    put(client, "/api/wishlist/order", {"ids": [ids[2], ids[0], ids[1]]})
    got = [w["title"] for w in client.get("/api/wishlist").get_json()["items"]]
    assert got == ["노트북", "책", "이어폰", "러닝화"]
    assert star
    put(client, "/api/wishlist/order", {"ids": [999]}, status=409)


def test_notes_lists_get_drag_handles():
    notes = read("static", "js", "notes.js")
    assert "api.reorderLater(" in notes and "makeSortable(ul" in notes
    assert "api.reorderProjects(" in read("static", "js", "projects.js")
    wish = read("static", "js", "wishlist.js")
    assert "api.reorderWishes(" in wish and "makeSortable" in wish


# ================================================================ 위젯 크기별
def test_widget_data_has_month_and_run_label(tmp_path):
    import auth
    from app import create_app
    from links import today_kst
    auth.save_password(str(tmp_path), "secret1")
    app = create_app(str(tmp_path / "calendar.db"))
    app.config["TESTING"] = True
    c = app.test_client()
    c.post("/login", data={"password": "secret1"})
    day = today_kst()
    post(c, "/api/items", {"title": "여행", "dates": [(day + timedelta(days=k)).isoformat() for k in (-1, 0, 1)], "span": True})
    link = post(c, "/api/links", {"kind": "widget", "label": "폰"})
    data = c.get("/w/" + link["url"].split("/w/")[1]).get_json()
    m = data["month"]
    assert m["year"] == day.year and m["month"] == day.month and 28 <= m["days"] <= 31 and 0 <= m["first_weekday"] <= 6
    assert m["dots"][str(day.day)]
    assert {"title": "여행", "color": m["events"][str(day.day)][0]["color"]} in m["events"][str(day.day)]
    assert "holiday_names" in m and "more" in m
    trip_today = next(o for o in data["today"] if o["title"] == "여행")
    assert trip_today["run"] == "2/3일째"


def test_widget_script_layouts_per_size():
    s = read("static", "widget", "scriptable-widget.js")
    assert "function todayList(" in s and "function dayCell(" in s and "data.month" in s
    small = s.split("function small(")[1].split("\nfunction ")[0]
    assert "todayList(" in small and "ddays" not in small            # 작게 = 오늘 일정만
    medium = s.split("function medium(")[1].split("\nfunction ")[0]
    assert "todayList(" in medium and "data.ddays" in medium and "goals" not in medium
    rect = s.split("function rectangular(")[1].split("\nfunction ")[0]
    assert "slice(0, 2)" in rect and "ddays" in rect


# ================================================================ 앱 파일 저장소 (서비스 워커)
def test_service_worker_is_public_and_versioned(tmp_path):
    import auth
    from app import APP_VERSION, create_app
    auth.save_password(str(tmp_path), "secret1")
    app = create_app(str(tmp_path / "calendar.db"))
    app.config["TESTING"] = True
    c = app.test_client()
    res = c.get("/sw.js")                                  # 로그인 전에도
    assert res.status_code == 200 and res.mimetype == "text/javascript"
    body = res.get_data(as_text=True)
    assert f"onlyforme-assets-{APP_VERSION}" in body and "__VERSION__" not in body
    assert res.headers["Cache-Control"] == "no-cache"


def test_service_worker_only_caches_fingerprinted_files():
    sw = read("static", "sw.js")
    rule = sw.split("function cacheable(request) {")[1].split("\n}")[0]
    assert "startsWith('/static/')" in rule and "searchParams.has('v')" in rule and "'.woff2'" in rule
    assert "/api/" not in rule
    assert "res.ok" in sw and "caches.delete" in sw
    assert "navigator.serviceWorker.register('/sw.js')" in read("static", "js", "main.js")
