# 나를 위한 캘린더 — Claude 작업 안내

개인용 웹 캘린더. 서버는 Python(Flask) + SQLite, 화면은 프레임워크 없는 자바스크립트 모듈.
오픈소스소프트웨어 텀프로젝트(2026년 2학기)로 시작했고, 1.0.0이 과제 제출판이다. 자세한 기능·구조·API는 README.md에 있다.

## 실행과 점검

```bash
pip install -r requirements.txt
python app.py --demo          # 예시 데이터로 띄우기 (실제 데이터와 분리) → http://127.0.0.1:8000
python app.py                 # 실제 데이터 (instance/calendar.db)
python -m pytest              # 자동 테스트 전부
ruff check .                  # 파이썬 검사기 — 경고 0개를 유지한다
```

- 기본 포트는 8000 (맥에서 5000은 AirPlay가 쓴다).
- 화면을 확인할 땐 `--demo`로 띄운다. `instance/`의 실제 데이터는 건드리지 않는다.
- 인터넷 서버(PythonAnywhere)에서는 `wsgi.py`가 `create_app(production=True)`를 쓴다.

## 구조 요약

- `app.py`: 앱 팩토리 `create_app()`, `APP_VERSION`. 기능 모듈은 import만 하면 같은 `/api` 블루프린트에 주소를 등록한다.
- `api.py`, `api_tools.py`, `api_plans.py`와 기능별 파일(`repeats.py`, `diary.py`, `timetable.py` …): REST API.
- `db.py`: 테이블(SCHEMA), 옛 DB 이어 쓰기(`migrate`), 한국 시간(`KST`, `now_kst`, `today_kst`), 변경 번호(동기화).
- `quickadd.py`, `periods.py`: 한 줄 입력의 한국어 날짜·기간 해석.
- `links.py`: 공유 링크(/v/), 캘린더 구독(/ical/), 위젯(/w/). `assets.py`: 파일 지문 주소·gzip·import map.
- `static/js/`: 기능별 ES 모듈, 공통 함수는 `utils.js`. `static/css/style.css` 하나. `templates/index.html`이 첫 화면.

## 꼭 지킬 것

- **DB 칸을 더하면** `db.py`의 SCHEMA와 함께 `migrate()`에 `ALTER TABLE`을 넣고 독스트링 목록에도 적는다. 옛 데이터 파일이 그대로 열려야 한다.
- **한국 시간은 `db.py`에서만** 정의한다 (`ZoneInfo("Asia/Seoul")`는 db.py에만, 다른 곳은 `now_kst()`·`today_kst()`).
- **JS 공통 함수(`pad`, `idle`, `showError` 등)는 `utils.js`에서 import**한다. 다른 파일에 복사하지 않는다.
- **DOM에 `null` 글자가 들어가지 않게** 한다 (값이 없을 수 있으면 `?? ''` 등으로 막는다).
- **사적인 기록(일기, 메모장의 '나')은 공유 링크·구독·위젯에 절대 나가지 않는다.**
- 주석에 버전 꼬리표(`v0.15` 같은 것)를 남기지 않는다. 저장소에 시험용 파일을 남기지 않는다.
- 위 규칙들은 `tests/`의 테스트가 실제로 검사한다. 테스트가 깨지면 규칙부터 확인한다.

## 테스트 쓰는 법

- 버전마다 `tests/test_vXYZ.py`를 하나 만든다 (예: 1.0.1 → `test_v101.py`, 맨 위 독스트링에 버전과 바뀐 점).
- 임시 DB를 쓴다: `conftest.py`의 `client` 픽스처, 또는 `auth.save_password(tmp_path, …)` 후 `/login`으로 로그인한 클라이언트.
- 날짜가 걸린 테스트는 오늘 날짜에 기대지 말고 고정 날짜를 쓴다.

## 새 버전을 낼 때 (유의적 버전)

새 기능이면 가운데 숫자, 고치거나 다듬기만 했으면 끝 숫자를 올린다. 한 번에 같이 고칠 곳:

1. `app.py`의 `APP_VERSION`
2. README 맨 위 버전, `## 9. 업데이트 기록`에 새 항목(최근 것이 위, 날짜·제목·바뀐 점·테스트 개수 변화)
3. README `## 7. 테스트`의 테스트 개수
4. 새 테스트 파일 `tests/test_vXYZ.py`
5. 커밋 메시지: `1.0.2: 무엇을 바꿨는지` (한국어, 짧게). GitHub에는 `v1.0.2` 태그와 Releases 노트.

## 글쓰기 말투

- 화면 글자, 주석, README, 커밋 메시지는 모두 **쉬운 한국어**로 쓴다. 한자어·영어 용어보다 풀어 쓴 말을 고른다 (예: "삭제" → "지우기", "반복 일정" → "반복하는 일").
- 사용자에게 하는 답변도 한국어로 한다.
