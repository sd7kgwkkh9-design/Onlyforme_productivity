// 나를 위한 캘린더 — 아이폰 홈 화면·잠금 화면 위젯 (Scriptable 스크립트)
//
// 쓰는 방법
//   1. App Store에서 무료 앱 'Scriptable'을 설치한다.
//   2. 캘린더의 ⚙ 설정 → 공유 링크·캘린더 구독·위젯 → 홈 화면 위젯에서 '스크립트 복사'.
//   3. Scriptable에서 + 를 누르고 붙여 넣는다. 이름을 Onlyforme로 바꾼다. ▶︎로 미리 볼 수 있다.
//   4. 홈 화면 편집 → 위젯 추가 → Scriptable → 크기 고르기 → 위젯을 길게 눌러 Script에서 Onlyforme 고르기.
//
// 크기마다 보이는 것
//   작게   : 오늘 일정
//   중간   : 왼쪽 오늘 일정, 오른쪽 가까운 D-day
//   크게   : 이번 달 달력 하나로 꽉 채움 (날마다 일정 제목을 작은 글씨로, 넘치면 '+2')
//   아주 크게: 홈 화면 한 페이지 (iOS 27부터, Scriptable은 최신 버전으로). 위는 크게와 같은 달력, 아래는 왼쪽 오늘 일정·오른쪽 D-day
//   잠금 화면: 사각형 = 오늘 남은 일정 2개 + D-day / 한 줄 = 다음 일정 / 동그라미 = 올해 목표 진행도(없으면 오늘 일정 수)
//
// 이 파일 맨 위 세 줄은 캘린더가 채워 준다 (DATA_URL 안의 토큰이 열쇠라서 남에게 보내지 마세요).
// 위젯 링크를 '끊으면' 이 위젯은 더 이상 새로 그려지지 않는다.

const DATA_URL = "__DATA_URL__";
const APP_URL = "__APP_URL__";
const ACCENT = "__ACCENT__";

const CACHE = "onlyforme-widget.json";
const REFRESH_MINUTES = 15;

// ---------------------------------------------------------------- 색
const accent = new Color(ACCENT);
const ink = Color.dynamic(new Color("#141821"), new Color("#ECEFF4"));
const muted = Color.dynamic(new Color("#5E6675"), new Color("#A3ABB9"));
const faint = Color.dynamic(new Color("#8C94A3"), new Color("#7C8594"));
const paper = Color.dynamic(new Color("#FFFFFF"), new Color("#1A1E25"));
const sun = Color.dynamic(new Color("#D64545"), new Color("#FF7B72"));
const sat = Color.dynamic(new Color("#2F62C9"), new Color("#7AA2FF"));

// ---------------------------------------------------------------- 데이터 (못 받으면 마지막으로 받은 것)
async function loadData() {
  const fm = FileManager.local();
  const path = fm.joinPath(fm.cacheDirectory(), CACHE);
  try {
    const req = new Request(DATA_URL);
    req.timeoutInterval = 12;
    const data = await req.loadJSON();
    if (req.response && req.response.statusCode === 404) return { gone: true };
    if (!data || data.error) throw new Error(data && data.error);
    fm.writeString(path, JSON.stringify(data));
    return data;
  } catch (e) {
    if (fm.fileExists(path)) {
      const data = JSON.parse(fm.readString(path));
      data.offline = true;
      return data;
    }
    return { error: true };
  }
}

// ---------------------------------------------------------------- 그리기 도구
function text(stack, value, size, { weight = "regular", color = ink, lines = 1, scale = 0.75 } = {}) {
  const t = stack.addText(String(value));
  t.font = weight === "bold" ? Font.boldSystemFont(size)
    : weight === "semibold" ? Font.semiboldSystemFont(size)
    : weight === "medium" ? Font.mediumSystemFont(size)
    : Font.systemFont(size);
  t.textColor = color;
  t.lineLimit = lines;
  t.minimumScaleFactor = scale;
  return t;
}

function row(stack) {
  const r = stack.addStack();
  r.layoutHorizontally();
  r.centerAlignContent();
  return r;
}

function column(stack) {
  const c = stack.addStack();
  c.layoutVertically();
  return c;
}

function dot(stack, hex, h = 13) {
  const d = stack.addStack();
  d.size = new Size(3, h);
  d.cornerRadius = 1.5;
  d.backgroundColor = new Color(hex || "#9AA0AA");
  return d;
}

const timeOf = (o) => (o.start ? o.start : o.end ? `~${o.end}` : "하루");
const ddayLabel = (n) => (n === 0 ? "D-day" : `D-${n}`);
const dateTitle = (data) => {
  const [, m, d] = data.date.split("-").map(Number);
  return `${m}월 ${d}일 ${data.weekday}요일`;
};

function itemRow(stack, o, size = 13) {
  const r = row(stack);
  dot(r, o.color, size);
  r.addSpacer(6);
  text(r, timeOf(o), size - 1, { weight: "semibold", color: muted }).font = Font.semiboldMonospacedSystemFont
    ? Font.semiboldMonospacedSystemFont(size - 1) : Font.semiboldSystemFont(size - 1);
  r.addSpacer(6);
  text(r, o.title, size, { weight: "medium" });
  if (o.run) { r.addSpacer(4); text(r, o.run, size - 2.5, { color: faint }); }
  r.addSpacer();
  return r;
}

function footer(stack, data) {
  const f = row(stack);
  if (data.offline) text(f, `⚠︎ 연결 안 됨 · ${data.updated} 기준`, 9.5, { color: sun });
  else text(f, `${data.updated} 업데이트`, 9.5, { color: faint });
  f.addSpacer();
  return f;
}

// ---------------------------------------------------------------- 크기별 화면
function small(w, data) {
  // 오늘 일정만 (들어가는 만큼, 넘치면 '+n개 더')
  text(w, dateTitle(data), 12, { weight: "bold", color: accent });
  w.addSpacer(7);
  todayList(w, data, 5, 12);
  w.addSpacer();
}

function medium(w, data) {
  // 왼쪽 오늘 일정, 오른쪽 가까운 D-day
  const body = row(w);
  body.topAlignContent();
  const left = column(body);
  text(left, dateTitle(data), 13, { weight: "bold", color: accent });
  left.addSpacer(7);
  todayList(left, data, 5, 12.5);
  left.addSpacer();
  footer(left, data);

  body.addSpacer(12);
  ddayColumn(body, data.ddays);
}

// 가까운 D-day 5개 (오른쪽 칸)
function ddayColumn(body, ddays) {
  const right = column(body);
  right.size = new Size(122, 0);
  text(right, "D-day", 11, { weight: "bold", color: muted });
  right.addSpacer(5);
  if (!ddays.length) text(right, "다가오는 D-day가 없어요", 11, { color: faint, lines: 2 });
  for (const d of ddays.slice(0, 5)) {
    const r = row(right);
    text(r, ddayLabel(d.days_left), 11.5, { weight: "bold", color: d.days_left <= 3 ? sun : accent });
    r.addSpacer(5);
    text(r, d.title, 11.5, { weight: "medium" });
    r.addSpacer();
    right.addSpacer(5);
  }
  right.addSpacer();
}

const PAD = { top: 10, side: 8 };      // 크게·아주 크게의 바깥 여백

function large(w, data) {
  // 이번 달 달력 하나로 꽉 채운다: 날마다 일정 제목을 작은 글씨로 (들어가는 만큼, 넘치면 '+2')
  w.setPadding(PAD.top, PAD.side, PAD.top, PAD.side);
  monthGrid(w, data, largeSize());
  w.addSpacer();
}

function extraLarge(w, data) {
  // 홈 화면 한 페이지 (4×6 칸): 위는 크게와 같은 달력, 아래는 왼쪽 오늘 일정·오른쪽 D-day
  const size = largeSize();
  w.setPadding(PAD.top, PAD.side, PAD.top, PAD.side);
  monthGrid(w, data, size);
  w.addSpacer(6);
  const rule = w.addStack();
  rule.size = new Size(size.width - PAD.side * 2, 1);
  rule.backgroundColor = Color.dynamic(new Color("#141821", 0.1), new Color("#ECEFF4", 0.14));
  w.addSpacer(8);

  const body = row(w);
  body.topAlignContent();
  body.setPadding(0, 6, 0, 6);
  const left = column(body);
  text(left, "오늘 일정", 11, { weight: "bold", color: muted });
  left.addSpacer(5);
  // 달력 아래 남는 높이(아주 크게 - 크게 = 크게 높이 - 작게 한 변)에 들어가는 줄 수. 한 줄은 '+n개 더' 자리
  const fits = Math.floor((size.height - size.small - 50) / 19) - 1;
  todayList(left, data, Math.max(2, Math.min(8, fits)), 12);
  body.addSpacer(12);
  ddayColumn(body, data.ddays);
  w.addSpacer();
  footer(w, data).setPadding(0, 6, 0, 6);
}

// 이번 달 달력 (머리 + 요일 + 날짜 칸). 크기는 크게 위젯 하나만큼
function monthGrid(w, data, { width, height }) {
  const m = data.month;
  const head = row(w);
  text(head, `${m.month}월`, 14, { weight: "bold", color: accent });
  head.addSpacer(5);
  text(head, String(m.year), 10, { weight: "medium", color: faint });
  head.addSpacer();
  text(head, `${Number(data.date.slice(5, 7))}/${Number(data.date.slice(8))} ${data.weekday}요일`, 10, { weight: "medium", color: muted });
  w.addSpacer(4);

  const cellW = Math.floor((width - PAD.side * 2) / 7);
  const names = row(w);
  "일월화수목금토".split("").forEach((n, i) => {
    const c = names.addStack();
    c.size = new Size(cellW, 12);
    c.centerAlignContent();
    text(c, n, 9, { weight: "semibold", color: i === 0 ? sun : i === 6 ? sat : faint });
  });
  w.addSpacer(2);

  const cells = [...Array(m.first_weekday).fill(0), ...Array.from({ length: m.days }, (_, i) => i + 1)];
  while (cells.length % 7) cells.push(0);
  const rows = cells.length / 7;
  const cellH = Math.floor((height - PAD.top * 2 - 18 - 4 - 12 - 2) / rows);
  const lines = Math.max(1, Math.floor((cellH - 15) / 13));      // 날짜 숫자 밑에 들어가는 줄 수
  const today = Number(data.date.slice(8));
  for (let r = 0; r < rows; r += 1) {
    const line = row(w);
    line.topAlignContent();
    for (let i = 0; i < 7; i += 1) dayCell(line, cells[r * 7 + i], i, { m, today, w: cellW, h: cellH, lines });
  }
}

// 크게 위젯의 크기와 작게 위젯 한 변 (포인트). 스크립트는 위젯 크기를 직접 알 수 없어서 화면 크기로 고른다.
// 아주 크게(4×6 칸)의 높이 = 크게(4×4) + 작게 한 줄 + 칸 사이 간격 = 크게 높이 × 2 - 작게 한 변
function largeSize() {
  const { width: sw, height: sh } = Device.screenSize();
  const short = Math.round(Math.min(sw, sh));
  const known = {
    320: [292, 311, 141], 375: [329, 345, 155], 390: [338, 354, 158], 393: [338, 354, 158], 402: [344, 361, 162],
    414: [360, 379, 169], 428: [364, 382, 170], 430: [364, 382, 170], 440: [370, 388, 174],
    466: [334, 354, 158], 669: [334, 354, 158],     // iPhone Duo 바깥 화면·펼친 화면
  };
  if (short === 375 && Math.max(sw, sh) < 700) return { width: 321, height: 324, small: 148 };   // SE
  const [width, height, small] = known[short]
    || (short > 440 ? [338, 354, 158] : [Math.round(short * 0.86), Math.round(short * 0.9), Math.round(short * 0.4)]);
  return { width, height, small };
}

function dayCell(line, day, weekday, { m, today, w, h, lines }) {
  const c = line.addStack();
  c.size = new Size(w, h);
  c.layoutVertically();
  if (!day) return;
  const key = String(day);
  const holiday = (m.holiday_names || {})[key];

  const top = row(c);
  top.addSpacer();
  const num = top.addStack();
  num.size = new Size(16, 14);
  num.cornerRadius = 7;
  num.centerAlignContent();
  if (day === today) num.backgroundColor = accent;
  const color = day === today ? Color.white() : weekday === 0 || holiday ? sun : weekday === 6 ? sat : ink;
  text(num, key, 10, { weight: day === today ? "bold" : "medium", color, scale: 0.7 }).centerAlignText();
  top.addSpacer();
  c.addSpacer(1);

  const events = (m.events || {})[key] || [];
  const rows = [];
  if (holiday) rows.push({ holiday });
  rows.push(...events);
  const hidden = (m.more || {})[key] || 0;
  const total = rows.length + hidden;
  const shown = total > lines ? rows.slice(0, lines - 1) : rows;
  for (const r of shown) {
    const chip = c.addStack();
    chip.size = new Size(w - 2, 12);
    chip.setPadding(0, 2, 0, 1);
    chip.centerAlignContent();
    if (r.holiday) {
      text(chip, r.holiday, 8, { weight: "medium", color: sun, scale: 1 });
    } else {
      chip.backgroundColor = new Color(r.color, 0.24);
      chip.cornerRadius = 3;
      text(chip, r.title, 8.5, { color: ink, scale: 1 });
    }
    chip.addSpacer();
    c.addSpacer(1);
  }
  if (total > shown.length) text(c, ` +${total - shown.length}`, 8, { weight: "semibold", color: faint, scale: 1 });
  c.addSpacer();      // 칸 안의 내용을 위로 붙인다 (없으면 가운데로 가서 일정 수에 따라 날짜 높이가 달라진다)
}

// 오늘 일정 목록 (max개까지, 넘치면 '+n개 더'). 이어서 보기 일정은 '2/4일째'
function todayList(stack, data, max, size) {
  if (!data.today.length) {
    text(stack, "오늘 일정 없음", size, { color: muted });
    return;
  }
  for (const o of data.today.slice(0, max)) {
    itemRow(stack, o, size);
    stack.addSpacer(4);
  }
  if (data.today.length > max) text(stack, `+${data.today.length - max}개 더`, size - 2, { color: faint });
}

// 잠금 화면 (사각형): 오늘 남은 일정 2개 + 가장 가까운 D-day. 남은 일정이 없으면 내일 첫 일정
function rectangular(w, data) {
  const now = data.updated;
  const left = data.today
    .filter((o) => !o.start || (o.end || o.start) >= now)
    .sort((a, b) => (a.start || "99") < (b.start || "99") ? -1 : 1);
  const lines = left.slice(0, 2).map((o) => `${o.start ? `${o.start} ` : ""}${o.title}`);
  if (!lines.length && data.tomorrow.length) {
    const t = data.tomorrow[0];
    lines.push(`내일 ${t.start ? `${t.start} ` : ""}${t.title}`);
  }
  if (!lines.length) lines.push(data.today.length ? "오늘 일정 끝" : "오늘 일정 없음");
  lines.forEach((l, i) => text(w, l, i === 0 ? 14 : 13, { weight: i === 0 ? "bold" : "medium" }));
  for (const d of data.ddays.slice(0, 3 - lines.length)) text(w, `${ddayLabel(d.days_left)} ${d.title}`, 12);
}

function inline(w, data) {
  if (data.next) text(w, `📅 ${data.next.day === "tomorrow" ? "내일 " : ""}${timeOf(data.next)} ${data.next.title}`, 12);
  else text(w, `📅 오늘 일정 ${data.today.length}개`, 12);
}

function circular(w, data) {
  w.addAccessoryWidgetBackground = true;
  const c = column(w);
  c.centerAlignContent();
  // 숫자로 세는 올해 목표의 진행도 (운동 64/100 → 64%). 없으면 오늘 일정 수
  const g = data.year.goals.find((x) => x.measure !== "check" && x.target);
  if (g) {
    text(c, `${Math.min(100, Math.round((g.current * 100) / g.target))}%`, 15, { weight: "bold" }).centerAlignText();
    text(c, g.emoji || g.title.slice(0, 4), 9, { color: muted }).centerAlignText();
  } else {
    text(c, String(data.today.length), 17, { weight: "bold" }).centerAlignText();
    text(c, "오늘", 9, { color: muted }).centerAlignText();
  }
}

function problem(w, message) {
  text(w, "나를 위한 캘린더", 12, { weight: "bold", color: accent });
  w.addSpacer(6);
  text(w, message, 12, { color: muted, lines: 4 });
}

// ---------------------------------------------------------------- 시작
const family = config.widgetFamily || "medium";
const data = await loadData();
const w = new ListWidget();
w.url = APP_URL;
w.refreshAfterDate = new Date(Date.now() + REFRESH_MINUTES * 60 * 1000);
const lockScreen = family.startsWith("accessory");
if (!lockScreen) {
  w.backgroundColor = paper;
  w.setPadding(14, 14, 12, 14);
}

if (data.gone) problem(w, "위젯 링크가 끊겼어요. 캘린더에서 새 위젯을 만들어 스크립트를 다시 붙여 넣어 주세요.");
else if (data.error) problem(w, "캘린더에 연결하지 못했어요. 인터넷 연결을 확인해 주세요.");
else if (family === "small") small(w, data);
else if (/portrait/i.test(family)) extraLarge(w, data);      // 아주 크게 (iOS 27의 extraLargePortrait)
else if (family === "large" || family === "extraLarge") large(w, data);
else if (family === "accessoryRectangular") rectangular(w, data);
else if (family === "accessoryInline") inline(w, data);
else if (family === "accessoryCircular") circular(w, data);
else medium(w, data);

if (config.runsInWidget) {
  Script.setWidget(w);
} else {
  // 앱에서 ▶︎를 누르면 미리 보기
  if (family === "small") await w.presentSmall();
  else if (family === "large") await w.presentLarge();
  else await w.presentMedium();
}
Script.complete();
