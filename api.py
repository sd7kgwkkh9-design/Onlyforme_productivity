"""
REST API (JSON) — 화면(JavaScript)이 fetch()로 호출하는 주소들.

카테고리
  GET    /api/categories                  카테고리 목록 (+ 소속 일정 수)
  POST   /api/categories                  카테고리 추가
  PUT    /api/categories/<id>             이름/색상 수정 (미분류는 불가)
  DELETE /api/categories/<id>             삭제 → 소속 일정은 미분류로 이동
  PUT    /api/categories/order            순서 바꾸기 {ids: [...]} — 미분류는 늘 맨 위라 빼고 보낸다

일정
  GET    /api/occurrences?start=&end=     기간 안의 "날짜별 일정"
  GET    /api/calendar?start=&end=        월간·주간 화면용: 일정 + 루틴 기록을 한 번에 (api_tools.py)
  GET    /api/day/<date>                  하루 화면용: 일정 + 루틴 기록 + 루틴 버튼을 한 번에 (api_tools.py)
  GET    /api/items/undated               '나중에' 목록 (날짜가 없는 일정) — 안 한 것 먼저, 완료한 것은 뒤에
  PUT    /api/items/<id>/done             할 일 체크 / 체크 풀기 {done: true|false}
  PUT    /api/items/<id>/urgent           급한 할 일(⚡) 표시 / 풀기 {urgent: true|false}
  DELETE /api/items/done                  완료한 할 일 모두 지우기
  GET    /api/items/<id>                  일정 하나 (모든 날짜 포함)
  POST   /api/items                       일정 추가
  PUT    /api/items/<id>                  일정 수정 (scope = all | single)
  DELETE /api/items/<id>?scope=&date=     일정 삭제 (scope = all | single)
  PUT    /api/days/<date>/order           그 날짜 안의 일정 순서 바꾸기
  POST   /api/items/<id>/move             한 날짜를 다른 날짜로 옮기기 (달력에서 끌어서 놓기)
  POST   /api/items/<id>/copy             같은 내용으로 새 일정 만들기 (Option/Alt 누르고 끌기)

루틴·루틴 기록·메모장·D-day·빠른 입력 → api_tools.py / 일기 → diary.py / 검색 → search.py / 백업 → backup.py

동기화
  GET    /api/version                     변경 번호 (저장·삭제할 때마다 1씩 커짐)

공휴일
  GET    /api/holidays?start=&end=        기간 안의 한국 공휴일 (python-holidays 사용)

scope 설명
  여러 날짜에 들어간 일정을 어느 한 날짜에서 수정/삭제할 때,
  all    → 모든 날짜에 반영
  single → 그 날짜(date)만 원래 일정에서 떼어 내서 처리
"""

import re
from datetime import date as Date
from datetime import timedelta
from functools import lru_cache

from flask import Blueprint, current_app, jsonify, request

from db import current_version, default_category_id, get_db

# 공휴일 라이브러리는 없어도 앱이 동작하도록 선택적으로 불러온다.
try:
    import holidays as holidays_lib
except ImportError:  # pip install -r requirements.txt 를 다시 하면 해결
    holidays_lib = None

bp = Blueprint("api", __name__, url_prefix="/api")

TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")   # 00:00 ~ 23:59
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")

MAX_TITLE = 100
MAX_MEMO = 2000
MAX_CATEGORY_NAME = 20
MAX_DATES_PER_ITEM = 366
MAX_RANGE_DAYS = 400


# ---------------------------------------------------------------------------
# 오류 처리: ApiError를 던지면 {"error": "메시지"} JSON으로 응답한다.
# ---------------------------------------------------------------------------
class ApiError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.message = message
        self.status = status


@bp.errorhandler(ApiError)
def handle_api_error(err):
    return jsonify(error=err.message), err.status


def json_body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError("요청 형식이 올바르지 않아요. (JSON 객체가 필요해요)")
    return data


# ---------------------------------------------------------------------------
# 입력값 검사 함수들
# ---------------------------------------------------------------------------
def parse_date(value, field="날짜"):
    """'YYYY-MM-DD' 문자열인지, 실제로 있는 날짜인지(2월 30일 X) 확인한다."""
    if not isinstance(value, str) or not DATE_RE.match(value):
        raise ApiError(f"{field} 형식이 올바르지 않아요. (YYYY-MM-DD)")
    try:
        Date.fromisoformat(value)
    except ValueError:
        raise ApiError(f"존재하지 않는 {field}예요: {value}") from None
    return value


def parse_range():
    """?start=&end= 쿼리를 읽는다. [start, end) — end는 포함하지 않는다."""
    # FullCalendar는 '2026-11-01T00:00:00+09:00' 형태로 보내므로 앞 10글자만 쓴다.
    start = parse_date((request.args.get("start") or "")[:10], "시작 날짜")
    end = parse_date((request.args.get("end") or "")[:10], "끝 날짜")
    span = (Date.fromisoformat(end) - Date.fromisoformat(start)).days
    if span <= 0:
        raise ApiError("끝 날짜는 시작 날짜보다 뒤여야 해요.")
    if span > MAX_RANGE_DAYS:
        raise ApiError(f"한 번에 {MAX_RANGE_DAYS}일까지만 조회할 수 있어요.")
    return start, end


def parse_item_payload(data, db):
    """일정 추가/수정 요청 본문을 검사해서 깔끔한 dict로 돌려준다."""
    title = str(data.get("title") or "").strip()
    if not title:
        raise ApiError("제목을 입력해 주세요.")
    if len(title) > MAX_TITLE:
        raise ApiError(f"제목은 {MAX_TITLE}자 이하로 적어 주세요.")

    memo = str(data.get("memo") or "").strip()
    if len(memo) > MAX_MEMO:
        raise ApiError(f"메모는 {MAX_MEMO}자 이하로 적어 주세요.")

    # 시간은 선택 사항: 시작·끝 중 하나만 있어도 되고, 둘 다 없으면 '시간 없는 할 일'
    start_time = parse_time(data.get("start_time"), "시작 시간")
    end_time = parse_time(data.get("end_time"), "끝 시간")
    if start_time and end_time and end_time <= start_time:
        raise ApiError("끝 시간은 시작 시간보다 늦어야 해요.")

    # 카테고리를 안 보내면 미분류로
    category_id = data.get("category_id")
    if category_id in (None, ""):
        category_id = default_category_id(db)
    else:
        try:
            category_id = int(category_id)
        except (TypeError, ValueError):
            raise ApiError("카테고리 값이 올바르지 않아요.") from None
        if not db.execute("SELECT 1 FROM categories WHERE id = ?", (category_id,)).fetchone():
            raise ApiError("카테고리를 찾을 수 없어요.", 404)

    # 날짜는 여러 개 가능, 비어 있으면 '기한 미정'
    dates = data.get("dates", [])
    if not isinstance(dates, list):
        raise ApiError("dates는 날짜 문자열의 목록이어야 해요.")
    dates = sorted({parse_date(d) for d in dates})  # 중복 제거 + 정렬
    if len(dates) > MAX_DATES_PER_ITEM:
        raise ApiError(f"날짜는 한 번에 {MAX_DATES_PER_ITEM}개까지 넣을 수 있어요.")

    # D-day 표시 — 요청에 없으면 None = '안 바꿈'(수정할 때는 원래 값 유지)
    dday = data.get("dday")
    if dday is not None and not isinstance(dday, bool):
        raise ApiError("dday는 true/false여야 해요.")
    # 급한 할 일(⚡), 프로젝트 — 마찬가지로 요청에 없으면 '안 바꿈'
    urgent = data.get("urgent")
    if urgent is not None and not isinstance(urgent, bool):
        raise ApiError("urgent는 true/false여야 해요.")
    project_id = None                       # None = 안 바꿈, 0 = 프로젝트에서 빼기
    if "project_id" in data:
        project_id = parse_project_id(data.get("project_id"), db)
    span = data.get("span")                 # 이어서 보기
    if span is not None and not isinstance(span, bool):
        raise ApiError("span은 true/false여야 해요.")

    return {
        "title": title,
        "memo": memo,
        "start_time": start_time,
        "end_time": end_time,
        "category_id": category_id,
        "dates": dates,
        "dday": dday,
        "urgent": urgent,
        "project_id": project_id,
        "span": span,
    }


def parse_project_id(value, db):
    if value in (None, "", 0):
        return 0
    try:
        value = int(value)
    except (TypeError, ValueError):
        raise ApiError("프로젝트 값이 올바르지 않아요.") from None
    if not db.execute("SELECT 1 FROM projects WHERE id = ?", (value,)).fetchone():
        raise ApiError("프로젝트를 찾을 수 없어요.", 404)
    return value


def fill_unchanged(fields, row):
    """수정 요청에 dday·urgent·project_id·span이 없으면 원래 일정의 값을 그대로 쓴다 (옛 화면에서 저장해도 표시가 사라지지 않게)."""
    if fields["dday"] is None:
        fields["dday"] = bool(row["dday"]) if row is not None else False
    if fields.get("urgent") is None:
        fields["urgent"] = bool(row["urgent"]) if row is not None else False
    if fields.get("project_id") is None:
        fields["project_id"] = (row["project_id"] or 0) if row is not None else 0
    if fields.get("span") is None:
        fields["span"] = bool(row["span"]) if row is not None else False
    return fields


def parse_time(value, field):
    """'HH:MM'(24시간) 또는 빈 값 → 문자열 또는 None. 'HH:MM' 문자열은 그대로 크기 비교가 된다."""
    if value in (None, ""):
        return None
    if not isinstance(value, str) or not TIME_RE.match(value):
        raise ApiError(f"{field} 형식이 올바르지 않아요. (00:00 ~ 23:59)")
    return value


def parse_category_payload(data, db, exclude_id=None):
    name = str(data.get("name") or "").strip()
    if not name:
        raise ApiError("카테고리 이름을 입력해 주세요.")
    if len(name) > MAX_CATEGORY_NAME:
        raise ApiError(f"카테고리 이름은 {MAX_CATEGORY_NAME}자 이하로 적어 주세요.")

    color = str(data.get("color") or "").strip()
    if not COLOR_RE.match(color):
        raise ApiError("색상 형식이 올바르지 않아요. (#RRGGBB)")

    dup = db.execute(
        "SELECT id FROM categories WHERE name = ? AND id IS NOT ?", (name, exclude_id)
    ).fetchone()
    if dup:
        raise ApiError(f"'{name}' 카테고리가 이미 있어요.")

    return {"name": name, "color": color.upper()}


# ---------------------------------------------------------------------------
# DB 행 → JSON 변환 도우미
# ---------------------------------------------------------------------------
def category_dict(row):
    return {
        "id": row["id"],
        "name": row["name"],
        "color": row["color"],
        "is_default": bool(row["is_default"]),
    }


def get_item_or_404(db, item_id):
    row = db.execute(
        """
        SELECT i.*, c.name AS c_name, c.color AS c_color, c.is_default AS c_default
        FROM items i JOIN categories c ON c.id = i.category_id
        WHERE i.id = ?
        """,
        (item_id,),
    ).fetchone()
    if row is None:
        raise ApiError("일정을 찾을 수 없어요.", 404)
    return row


def item_dict(db, row):
    dates = [
        r["date"]
        for r in db.execute(
            "SELECT date FROM item_dates WHERE item_id = ? ORDER BY date", (row["id"],)
        )
    ]
    return {
        "id": row["id"],
        "title": row["title"],
        "memo": row["memo"],
        "start_time": row["start_time"],
        "end_time": row["end_time"],
        "category": {
            "id": row["category_id"],
            "name": row["c_name"],
            "color": row["c_color"],
            "is_default": bool(row["c_default"]),
        },
        "dates": dates,
        "dday": bool(row["dday"]),
        "done": row["done_at"] is not None,   # 할 일 체크 (날짜가 없는 일정에서만 쓴다)
        "done_at": row["done_at"],
        "urgent": bool(row["urgent"]),        # 급한 할 일
        "span": bool(row["span"]),            # 이어서 보기
        "project": project_brief(db, row["project_id"]),
    }


def project_brief(db, project_id):
    """일정·할 일에 붙는 프로젝트 이름표 {id, title, color} (없으면 None)"""
    if not project_id:
        return None
    p = db.execute("SELECT id, title, color FROM projects WHERE id = ?", (project_id,)).fetchone()
    return {"id": p["id"], "title": p["title"], "color": p["color"]} if p else None


def insert_item(db, fields, keep_positions=None):
    fill_unchanged(fields, None)
    cur = db.execute(
        "INSERT INTO items (title, memo, category_id, start_time, end_time, dday, urgent, project_id, span)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (fields["title"], fields["memo"], fields["category_id"], fields["start_time"], fields["end_time"],
         int(fields["dday"]), int(fields["urgent"]), fields["project_id"] or None, int(fields["span"])),
    )
    item_id = cur.lastrowid
    add_item_dates(db, item_id, fields["dates"], keep_positions)
    return item_id


def add_item_dates(db, item_id, dates, keep_positions=None):
    """
    일정을 날짜들에 넣는다. 새로 들어가는 날짜에서는 그날 목록의 맨 아래(= 올린 순서)에 붙는다.
    keep_positions={'2026-11-05': 3} 처럼 주면 그 날짜에서는 원래 자리를 그대로 쓴다.
    """
    keep_positions = keep_positions or {}
    for d in dates:
        if d in keep_positions:
            position = keep_positions[d]
        else:
            position = db.execute(
                "SELECT COALESCE(MAX(position), 0) + 1 AS p FROM item_dates WHERE date = ?", (d,)
            ).fetchone()["p"]
        db.execute(
            "INSERT INTO item_dates (item_id, date, position) VALUES (?, ?, ?)", (item_id, d, position)
        )


def item_date_count(db, item_id):
    return db.execute(
        "SELECT COUNT(*) AS n FROM item_dates WHERE item_id = ?", (item_id,)
    ).fetchone()["n"]


def require_item_date(db, item_id, raw_date):
    """scope=single일 때: 그 날짜가 정말 이 일정에 들어 있는지 확인."""
    d = parse_date(raw_date, "기준 날짜")
    exists = db.execute(
        "SELECT 1 FROM item_dates WHERE item_id = ? AND date = ?", (item_id, d)
    ).fetchone()
    if not exists:
        raise ApiError("이 일정은 그 날짜에 들어 있지 않아요.")
    return d


def parse_scope(value):
    scope = value or "all"
    if scope not in ("all", "single"):
        raise ApiError("scope는 all 또는 single이어야 해요.")
    return scope


# ---------------------------------------------------------------------------
# 카테고리 API
# ---------------------------------------------------------------------------
@bp.get("/categories")
def list_categories():
    db = get_db()
    rows = db.execute(
        """
        SELECT c.*, (SELECT COUNT(*) FROM items i WHERE i.category_id = c.id) AS item_count
        FROM categories c
        ORDER BY c.is_default DESC, c.position, c.id
        """
    ).fetchall()
    return jsonify([{**category_dict(r), "item_count": r["item_count"]} for r in rows])


@bp.post("/categories")
def create_category():
    db = get_db()
    fields = parse_category_payload(json_body(), db)
    cur = db.execute(
        "INSERT INTO categories (name, color, position) VALUES (?, ?, (SELECT COALESCE(MAX(position), 0) + 1 FROM categories))",
        (fields["name"], fields["color"]),
    )
    db.commit()
    row = db.execute("SELECT * FROM categories WHERE id = ?", (cur.lastrowid,)).fetchone()
    return jsonify(category_dict(row)), 201


def get_editable_category(db, category_id):
    row = db.execute("SELECT * FROM categories WHERE id = ?", (category_id,)).fetchone()
    if row is None:
        raise ApiError("카테고리를 찾을 수 없어요.", 404)
    if row["is_default"]:
        raise ApiError("기본 카테고리(미분류)는 바꾸거나 지울 수 없어요.", 403)
    return row


@bp.put("/categories/order")
def reorder_categories():
    ids = json_body().get("ids")
    if not isinstance(ids, list) or not all(isinstance(i, int) and not isinstance(i, bool) for i in ids):
        raise ApiError("ids는 번호(정수)의 목록이어야 해요.")
    db = get_db()
    movable = {r["id"] for r in db.execute("SELECT id FROM categories WHERE is_default = 0")}
    if len(ids) != len(set(ids)) or set(ids) != movable:
        raise ApiError("카테고리 목록이 바뀌었어요. 다시 열어 주세요.", 409)
    db.executemany("UPDATE categories SET position = ? WHERE id = ?", [(n + 1, i) for n, i in enumerate(ids)])
    db.commit()
    return jsonify(ids=ids)


@bp.put("/categories/<int:category_id>")
def update_category(category_id):
    db = get_db()
    get_editable_category(db, category_id)
    fields = parse_category_payload(json_body(), db, exclude_id=category_id)
    db.execute(
        "UPDATE categories SET name = ?, color = ? WHERE id = ?",
        (fields["name"], fields["color"], category_id),
    )
    db.commit()
    row = db.execute("SELECT * FROM categories WHERE id = ?", (category_id,)).fetchone()
    return jsonify(category_dict(row))


@bp.delete("/categories/<int:category_id>")
def delete_category(category_id):
    db = get_db()
    get_editable_category(db, category_id)
    # 지우기 전에 소속 일정을 '미분류'로 옮긴다.
    moved = db.execute(
        "UPDATE items SET category_id = ? WHERE category_id = ?",
        (default_category_id(db), category_id),
    ).rowcount
    db.execute("DELETE FROM categories WHERE id = ?", (category_id,))
    db.commit()
    return jsonify(deleted=category_id, moved=moved)


# ---------------------------------------------------------------------------
# 일정 API
# ---------------------------------------------------------------------------
def occurrence_list(db, start, end):
    """
    [start, end) 기간에 들어 있는 일정을 "날짜별로 한 줄씩" (end는 포함하지 않음).
    일정 하나가 3개 날짜에 들어 있으면 3줄이 나온다. /api/calendar, /api/day 에서도 같이 쓴다.
    연달아 있는 날짜에는 그 덩어리의 처음·끝(run_start·run_end)을 붙인다 — 보는 기간 밖까지 이어져도 전체 기준.
    """
    rows = db.execute(
        """
        SELECT d.date, i.id, i.title, i.memo, i.start_time, i.end_time, i.dday, i.span,
               c.id AS c_id, c.name AS c_name, c.color AS c_color,
               (SELECT COUNT(*) FROM item_dates d2 WHERE d2.item_id = i.id) AS date_count
        FROM item_dates d
        JOIN items i      ON i.id = d.item_id
        JOIN categories c ON c.id = i.category_id
        WHERE d.date >= ? AND d.date < ?
        -- 같은 날 안에서는 position 순서 (기본은 올린 순서, 하루 창에서 끌어서 바꿀 수 있음)
        ORDER BY d.date, d.position, i.id
        """,
        (start, end),
    ).fetchall()
    runs = runs_of(db, {r["id"] for r in rows if r["date_count"] > 1})
    out = []
    for r in rows:
        o = {
            "id": r["id"],
            "date": r["date"],
            "title": r["title"],
            "memo": r["memo"],
            "start_time": r["start_time"],
            "end_time": r["end_time"],
            "category": {"id": r["c_id"], "name": r["c_name"], "color": r["c_color"]},
            "date_count": r["date_count"],
            "dday": bool(r["dday"]),
            "span": bool(r["span"]),
        }
        run = runs.get((r["id"], r["date"]))
        if run:
            o["run_start"], o["run_end"] = run
        out.append(o)
    return out


def date_runs(dates):
    """정렬된 날짜 목록 → 연달아 있는 덩어리 [(처음, 끝)] (하루짜리 덩어리는 뺀다)"""
    runs, begin, prev = [], None, None
    for d in dates:
        day = Date.fromisoformat(d)
        if prev is not None and (day - prev).days == 1:
            prev = day
            continue
        if begin is not None and prev != begin:
            runs.append((begin.isoformat(), prev.isoformat()))
        begin = prev = day
    if begin is not None and prev != begin:
        runs.append((begin.isoformat(), prev.isoformat()))
    return runs


def runs_of(db, item_ids):
    """{(일정 번호, 날짜): (덩어리 처음, 끝)} — 날짜가 여러 개인 일정만 한 번에"""
    if not item_ids:
        return {}
    ids = sorted(item_ids)
    marks = ",".join("?" * len(ids))
    by_item = {}
    for row in db.execute(f"SELECT item_id, date FROM item_dates WHERE item_id IN ({marks}) ORDER BY item_id, date", ids):
        by_item.setdefault(row["item_id"], []).append(row["date"])
    found = {}
    for item_id, dates in by_item.items():
        for begin, finish in date_runs(dates):
            day = Date.fromisoformat(begin)
            while day.isoformat() <= finish:
                found[(item_id, day.isoformat())] = (begin, finish)
                day += timedelta(days=1)
    return found


@bp.get("/occurrences")
def list_occurrences():
    """기간 안의 "날짜별 일정" (FullCalendar가 ?start=&end= 로 요청한다)"""
    start, end = parse_range()
    return jsonify(occurrence_list(get_db(), start, end))


UNDATED = "NOT EXISTS (SELECT 1 FROM item_dates d WHERE d.item_id = i.id)"


@bp.get("/items/undated")
def list_undated():
    """
    날짜가 하나도 없는 일정 = 할 일 (메모장의 '할 일' 탭).
    안 한 것은 새로 넣은 것이 위로, 완료한 것은 그 뒤에 최근에 끝낸 순서로.
    """
    return jsonify(undated_items(get_db()))


def undated_items(db):
    """할 일 목록 (/api/items/undated, 메모장을 한 번에 받는 /api/inbox에서 같이 쓴다)"""
    rows = db.execute(
        f"""
        SELECT i.*, c.name AS c_name, c.color AS c_color, c.is_default AS c_default
        FROM items i JOIN categories c ON c.id = i.category_id
        WHERE {UNDATED}
        ORDER BY i.done_at IS NOT NULL, i.urgent DESC, i.done_at DESC, i.later_pos, i.id DESC
        """
    ).fetchall()
    return [item_dict(db, r) for r in rows]


@bp.put("/items/undated/order")
def reorder_undated():
    """
    메모장 '나중에'에서 끌어서 바꾼 순서. 본문: {"ids": [5, 2, 9]} ← 한 묶음(⚡ 급한 일 또는 나머지)을 위에서부터.
    새로 넣는 일은 later_pos가 0이라 늘 맨 위에 온다.
    """
    db = get_db()
    ids = json_body().get("ids")
    if not isinstance(ids, list) or not ids or not all(isinstance(i, int) for i in ids) or len(ids) != len(set(ids)):
        raise ApiError("ids는 일정 번호(정수)의 목록이어야 해요.")
    marks = ",".join("?" * len(ids))
    found = db.execute(f"SELECT COUNT(*) AS n FROM items i WHERE i.id IN ({marks}) AND {UNDATED}", ids).fetchone()["n"]
    if found != len(ids):
        raise ApiError("목록이 바뀌었어요. 메모장을 다시 열어 주세요.", 409)
    db.executemany("UPDATE items SET later_pos = ? WHERE id = ?", [(i + 1, item_id) for i, item_id in enumerate(ids)])
    db.commit()
    return jsonify(ids=ids)


@bp.put("/items/<int:item_id>/urgent")
def set_item_urgent(item_id):
    """급한 할 일 표시 {urgent: true} / 풀기 {urgent: false}. 첫 화면 '오늘 챙길 것' 줄에 보인다."""
    db = get_db()
    get_item_or_404(db, item_id)
    urgent = json_body().get("urgent")
    if not isinstance(urgent, bool):
        raise ApiError("urgent는 true/false여야 해요.")
    db.execute("UPDATE items SET urgent = ? WHERE id = ?", (int(urgent), item_id))
    db.commit()
    return jsonify(item_dict(db, get_item_or_404(db, item_id)))


@bp.put("/items/<int:item_id>/done")
def set_item_done(item_id):
    """할 일 체크 {done: true} / 체크 풀기 {done: false}. 날짜가 정해진 일정은 체크하지 않는다."""
    db = get_db()
    get_item_or_404(db, item_id)
    done = json_body().get("done")
    if not isinstance(done, bool):
        raise ApiError("done은 true/false여야 해요.")
    if item_date_count(db, item_id):
        raise ApiError("날짜가 정해진 일정은 체크할 수 없어요. 할 일(날짜 없는 일정)만 체크해요.")
    db.execute(
        "UPDATE items SET done_at = CASE WHEN ? THEN COALESCE(done_at, datetime('now', 'localtime')) END WHERE id = ?",
        (int(done), item_id),
    )
    db.commit()
    return jsonify(item_dict(db, get_item_or_404(db, item_id)))


@bp.delete("/items/done")
def clear_done_items():
    """완료한 할 일을 한꺼번에 지운다 (메모장 '할 일' 탭의 '완료한 것 비우기')."""
    db = get_db()
    # 프로젝트의 세부 할 일은 그 프로젝트 안에서 보이므로 여기서는 지우지 않는다
    removed = db.execute(
        "DELETE FROM items WHERE done_at IS NOT NULL AND project_id IS NULL"
        " AND NOT EXISTS (SELECT 1 FROM item_dates d WHERE d.item_id = items.id)"
    ).rowcount
    db.commit()
    return jsonify(deleted=removed)


@bp.get("/items/<int:item_id>")
def get_item(item_id):
    db = get_db()
    return jsonify(item_dict(db, get_item_or_404(db, item_id)))


@bp.post("/items")
def create_item():
    db = get_db()
    fields = parse_item_payload(json_body(), db)
    item_id = insert_item(db, fields)
    db.commit()
    return jsonify(item_dict(db, get_item_or_404(db, item_id))), 201


@bp.put("/items/<int:item_id>")
def update_item(item_id):
    db = get_db()
    row = get_item_or_404(db, item_id)
    data = json_body()
    scope = parse_scope(data.get("scope"))
    fields = fill_unchanged(parse_item_payload(data, db), row)

    if scope == "single":
        ctx_date = require_item_date(db, item_id, data.get("date"))
        if item_date_count(db, item_id) > 1:
            # 이 날짜만 원래 일정에서 떼어 내고, 수정된 내용으로 새 일정을 만든다.
            # 새 일정은 그날 목록에서 원래 일정이 있던 자리를 그대로 이어받는다.
            old_position = db.execute(
                "SELECT position FROM item_dates WHERE item_id = ? AND date = ?", (item_id, ctx_date)
            ).fetchone()["position"]
            db.execute(
                "DELETE FROM item_dates WHERE item_id = ? AND date = ?", (item_id, ctx_date)
            )
            new_id = insert_item(db, fields, keep_positions={ctx_date: old_position})
            db.commit()
            return jsonify(item_dict(db, get_item_or_404(db, new_id)))
        # 날짜가 하나뿐이면 '이 날만'과 '전체'가 같으므로 아래로 진행

    db.execute(
        "UPDATE items SET title = ?, memo = ?, category_id = ?, start_time = ?, end_time = ?, dday = ?,"
        " urgent = ?, project_id = ?, span = ? WHERE id = ?",
        (fields["title"], fields["memo"], fields["category_id"], fields["start_time"], fields["end_time"],
         int(fields["dday"]), int(fields["urgent"]), fields["project_id"] or None, int(fields["span"]), item_id),
    )
    if fields["dates"]:
        # 할 일에 날짜를 정해 주면 달력의 일정이 된다 → 체크 표시는 의미가 없어지므로 지운다
        db.execute("UPDATE items SET done_at = NULL WHERE id = ?", (item_id,))
    # 날짜는 바뀐 부분만 반영한다: 그대로 남는 날짜는 그날의 순서(position)를 유지해야 하므로
    # 전부 지우고 다시 넣지 않는다.
    current = {r["date"] for r in db.execute("SELECT date FROM item_dates WHERE item_id = ?", (item_id,))}
    wanted = set(fields["dates"])
    db.executemany(
        "DELETE FROM item_dates WHERE item_id = ? AND date = ?",
        [(item_id, d) for d in current - wanted],
    )
    add_item_dates(db, item_id, sorted(wanted - current))
    db.commit()
    return jsonify(item_dict(db, get_item_or_404(db, item_id)))


@bp.delete("/items/<int:item_id>")
def delete_item(item_id):
    db = get_db()
    get_item_or_404(db, item_id)
    scope = parse_scope(request.args.get("scope"))

    if scope == "single":
        ctx_date = require_item_date(db, item_id, request.args.get("date"))
        if item_date_count(db, item_id) > 1:
            db.execute(
                "DELETE FROM item_dates WHERE item_id = ? AND date = ?", (item_id, ctx_date)
            )
            db.commit()
            return jsonify(deleted=item_id, scope="single", date=ctx_date)

    # item_dates는 ON DELETE CASCADE로 같이 지워진다.
    db.execute("DELETE FROM items WHERE id = ?", (item_id,))
    db.commit()
    return jsonify(deleted=item_id, scope="all")


@bp.put("/days/<day>/order")
def reorder_day(day):
    """
    하루 창에서 끌어서 바꾼 순서를 저장한다.
    본문: {"item_ids": [3, 1, 7]}  ← 그날 일정 전부를 위에서부터 순서대로
    """
    db = get_db()
    day = parse_date(day)
    ids = json_body().get("item_ids")
    if not isinstance(ids, list) or not all(isinstance(i, int) for i in ids):
        raise ApiError("item_ids는 일정 번호(정수)의 목록이어야 해요.")

    on_day = {r["item_id"] for r in db.execute("SELECT item_id FROM item_dates WHERE date = ?", (day,))}
    if len(ids) != len(set(ids)) or set(ids) != on_day:
        # 그 사이 다른 기기에서 일정이 추가/삭제된 경우 등
        raise ApiError("그날 일정 목록이 바뀌었어요. 창을 닫았다가 다시 열어 주세요.", 409)

    db.executemany(
        "UPDATE item_dates SET position = ? WHERE item_id = ? AND date = ?",
        [(index + 1, item_id, day) for index, item_id in enumerate(ids)],
    )
    db.commit()
    return jsonify(date=day, item_ids=ids)


@bp.post("/items/<int:item_id>/move")
def move_item_date(item_id):
    """
    달력에서 일정을 다른 날짜로 끌어다 놓았을 때: 그 날짜 하나만 옮긴다.
    본문: {"from": "2026-11-05", "to": "2026-11-07"}
    여러 날짜에 들어간 일정이면 나머지 날짜는 그대로 두고, 옮긴 날짜에서는 그날 목록 맨 아래에 붙는다.
    """
    db = get_db()
    get_item_or_404(db, item_id)
    data = json_body()
    src = require_item_date(db, item_id, data.get("from"))
    dst = parse_date(data.get("to"), "옮길 날짜")
    if src != dst:
        if db.execute("SELECT 1 FROM item_dates WHERE item_id = ? AND date = ?", (item_id, dst)).fetchone():
            raise ApiError("이 일정은 이미 그 날짜에 들어 있어요.", 409)
        db.execute("DELETE FROM item_dates WHERE item_id = ? AND date = ?", (item_id, src))
        add_item_dates(db, item_id, [dst])
        db.commit()
    return jsonify(item_dict(db, get_item_or_404(db, item_id)))


@bp.post("/items/<int:item_id>/copy")
def copy_item(item_id):
    """
    같은 내용(제목·메모·카테고리·시간·D-day)으로 새 일정을 만든다.
    본문: {"dates": ["2026-11-07"]}  ← 비워 두면 기한 미정으로
    """
    db = get_db()
    row = get_item_or_404(db, item_id)
    dates = json_body().get("dates", [])
    if not isinstance(dates, list):
        raise ApiError("dates는 날짜 문자열의 목록이어야 해요.")
    fields = {
        "title": row["title"], "memo": row["memo"], "category_id": row["category_id"],
        "start_time": row["start_time"], "end_time": row["end_time"],
        "dates": sorted({parse_date(d) for d in dates}),
        "dday": bool(row["dday"]),
        "urgent": bool(row["urgent"]),
        "project_id": row["project_id"] or 0,
        "span": bool(row["span"]),
    }
    new_id = insert_item(db, fields)
    db.commit()
    return jsonify(item_dict(db, get_item_or_404(db, new_id))), 201


@bp.put("/items/<int:item_id>/span")
def set_item_span(item_id):
    """이어서 보기 켜기·끄기. 본문: {"span": true}"""
    db = get_db()
    get_item_or_404(db, item_id)
    span = json_body().get("span")
    if not isinstance(span, bool):
        raise ApiError("span은 true/false여야 해요.")
    db.execute("UPDATE items SET span = ? WHERE id = ?", (int(span), item_id))
    db.commit()
    return jsonify(item_dict(db, get_item_or_404(db, item_id)))


MAX_RUN_DAYS = 366


@bp.put("/items/<int:item_id>/run")
def set_item_run(item_id):
    """
    연달아 있는 날짜 덩어리 하나를 통째로 옮기거나 늘이고 줄인다 (달력에서 막대를 끌거나 끝을 잡아 늘였을 때).
    본문: {"from": "2026-12-20", "start": "2026-12-21", "end": "2026-12-24"}
      from: 바꿀 덩어리 안의 아무 날짜 / start~end: 새 기간 (끝 포함)
    같은 일정의 다른 날짜는 그대로 두고, 두 기간에 다 들어 있는 날짜는 그날의 순서를 유지한다.
    """
    db = get_db()
    get_item_or_404(db, item_id)
    data = json_body()
    src = require_item_date(db, item_id, data.get("from"))
    begin = parse_date(data.get("start"), "시작 날짜")
    finish = parse_date(data.get("end"), "끝 날짜")
    if finish < begin:
        raise ApiError("끝 날짜가 시작 날짜보다 빨라요.")
    length = (Date.fromisoformat(finish) - Date.fromisoformat(begin)).days + 1
    if length > MAX_RUN_DAYS:
        raise ApiError(f"한 번에 {MAX_RUN_DAYS}일까지 이을 수 있어요.")

    positions = {r["date"]: r["position"] for r in db.execute(
        "SELECT date, position FROM item_dates WHERE item_id = ? ORDER BY date", (item_id,))}
    run = next(((a, b) for a, b in date_runs(sorted(positions)) if a <= src <= b), (src, src))
    old = {d for d in positions if run[0] <= d <= run[1]}
    new = {(Date.fromisoformat(begin) + timedelta(days=k)).isoformat() for k in range(length)}
    if len((set(positions) - old) | new) > MAX_DATES_PER_ITEM:
        raise ApiError(f"날짜는 {MAX_DATES_PER_ITEM}개까지 넣을 수 있어요.")
    db.executemany("DELETE FROM item_dates WHERE item_id = ? AND date = ?", [(item_id, d) for d in old - new])
    add_item_dates(db, item_id, sorted(new - set(positions)))
    db.commit()
    return jsonify(item_dict(db, get_item_or_404(db, item_id)))


# ---------------------------------------------------------------------------
# 동기화: 변경 번호
# ---------------------------------------------------------------------------
@bp.get("/version")
def get_version():
    """화면은 몇 초마다 이 번호만 확인하고, 바뀌었을 때만 일정을 다시 불러온다."""
    return jsonify(version=current_version(get_db()))


# ---------------------------------------------------------------------------
# 공휴일 API
# ---------------------------------------------------------------------------
@lru_cache(maxsize=16)
def korean_holidays(year):
    """한 해의 공휴일 {'YYYY-MM-DD': '이름'}. 설날·추석(음력)과 대체 공휴일 포함."""
    # 언어를 정해 주지 않으면 서버의 언어 설정을 따라가서, 영어 서버에서는 'Christmas Day'처럼 나온다
    kr = holidays_lib.country_holidays("KR", years=year, language="ko")
    return {d.isoformat(): friendly_holiday_name(name) for d, name in sorted(kr.items())}


# 법에 적힌 이름 → 평소에 부르는 이름
HOLIDAY_NAMES = {"기독탄신일": "크리스마스", "신정연휴": "신정"}


def friendly_holiday_name(name):
    """'기독탄신일 대체 휴일' → '크리스마스 대체 휴일', 겹친 날 '개천절; 추석' → '개천절 · 추석'"""
    parts = []
    for part in name.split(";"):
        part = part.strip()
        for old, new in HOLIDAY_NAMES.items():
            part = part.replace(old, new)
        parts.append(part)
    return " · ".join(parts)


def holiday_list(start, end):
    """[start, end) 기간의 공휴일 [{date, name}] (holidays 패키지가 없으면 빈 목록)"""
    if holidays_lib is None:
        current_app.logger.warning("holidays 패키지가 없어 공휴일을 표시하지 않아요. pip install -r requirements.txt")
        return []
    return [
        {"date": d, "name": name}
        for year in range(int(start[:4]), int(end[:4]) + 1)
        for d, name in korean_holidays(year).items()
        if start <= d < end
    ]


@bp.get("/holidays")
def list_holidays():
    return jsonify(holiday_list(*parse_range()))
