// 공유하기·인쇄 — ⚙ 설정 메뉴 맨 위의 '보내기 · 인쇄'와 '링크 · 위젯' 묶음
//   - '11월 12일 (목) 일정' : 고른 날짜의 일정을 글로 만들어 보낸다
//   - '이 주 일정'          : 그 날짜가 들어 있는 한 주(일~토)의 일정
//   - '인쇄 / PDF로 저장'   : 지금 보이는 달력(월간·주간)을 종이·PDF로
//   - 보기 전용 링크 · 캘린더 구독 · 홈 화면 위젯 : 만드는 창(links.js)을 그 칸으로 연다
//
// 보내기는 휴대폰·맥의 '공유' 창(카톡, 메시지, 메모 …)을 연다(Web Share API).
// 공유 창이 없는 브라우저(예: 윈도우의 일부 브라우저)에서는 글을 복사해 두고 알려 준다.
// 루틴 기록은 개인 기록이라 넣지 않고, 일정만 보낸다.

import { api } from './api.js';
import { WEEKDAYS, addDays, el, formatShort, formatTimeRange, parseDateStr, toast } from './utils.js';

function dayLabel(date) {
  const d = parseDateStr(date);
  return `${d.getMonth() + 1}월 ${d.getDate()}일 (${WEEKDAYS[d.getDay()]})`;
}

function line(o) {
  const time = formatTimeRange(o.start_time, o.end_time);
  const cat = o.category && !o.category.is_default ? ` #${o.category.name}` : '';
  return `· ${time ? `${time} ` : ''}${o.title}${cat}`;
}

/** 하루 일정을 글로 */
async function dayText(date, appName) {
  const { items } = await api.calendar(date, addDays(date, 1));
  const lines = items.filter((o) => o.date === date).map(line);
  return [
    `📅 ${dayLabel(date)} 일정`,
    ...(lines.length ? lines : ['· 일정 없음']),
    '',
    `— ${appName}`,
  ].join('\n');
}

/** 한 주(start = 일요일) 일정을 글로. 일정이 없는 날은 건너뛴다. */
async function weekText(start, appName) {
  const end = addDays(start, 7);
  const { items } = await api.calendar(start, end);
  const s = parseDateStr(start);
  const e = parseDateStr(addDays(start, 6));
  const head = s.getMonth() === e.getMonth()
    ? `📅 ${s.getMonth() + 1}월 ${s.getDate()}일 ~ ${e.getDate()}일 일정`
    : `📅 ${s.getMonth() + 1}월 ${s.getDate()}일 ~ ${e.getMonth() + 1}월 ${e.getDate()}일 일정`;
  const parts = [head];
  for (let i = 0; i < 7; i++) {
    const date = addDays(start, i);
    const today = items.filter((o) => o.date === date);
    if (!today.length) continue;
    parts.push('', `[${dayLabel(date)}]`, ...today.map(line));
  }
  if (parts.length === 1) parts.push('· 일정 없음');
  parts.push('', `— ${appName}`);
  return parts.join('\n');
}

/** 공유 창 열기 → 없으면 복사 */
async function sendText(title, text) {
  if (navigator.share) {
    try {
      await navigator.share({ title, text });
      return;
    } catch (e) {
      if (e?.name === 'AbortError') return; // 사용자가 공유 창을 닫음
    }
  }
  try {
    await navigator.clipboard.writeText(text);
    toast('일정을 복사했어요. 카톡·메시지에 붙여 넣으세요.');
  } catch {
    toast('이 브라우저에서는 공유·복사를 할 수 없어요.', 'error');
  }
}

/** 인쇄 / PDF로 저장: 지금 보이는 달력만 깔끔하게 (style.css의 @media print) */
function printCalendar(beforePrint) {
  beforePrint?.();
  // 메뉴(popover)가 닫히고 화면이 다시 그려진 뒤에 인쇄 창을 연다
  setTimeout(() => window.print(), 120);
}

/**
 * 설정 메뉴에 넣을 공유 묶음. 메뉴를 열 때마다 새로 만든다 (고른 날짜가 바뀌므로).
 * @param {object} o
 * @param {() => {date: string, weekStart: string}} o.current  지금 고른 날짜, 그 날짜가 든 주의 일요일
 * @param {string} o.appName
 * @param {() => void} o.beforePrint  인쇄 전에 달력 크기 맞추기
 * @param {(tab: string) => void} [o.onOpenLinks]  링크 창 열기 ('share' | 'ics' | 'widget')
 * @param {() => void} o.close  메뉴 닫기
 */
export function shareItems({ current, appName, beforePrint, onOpenLinks = null, close }) {
  const { date, weekStart } = current();
  const end = addDays(weekStart, 6);
  const item = (label, sub, run) => el('button', {
    type: 'button', role: 'menuitem', class: `menu-choice${sub ? ' share-choice' : ''}`,
    onclick: () => { close(); run(); },
  }, sub ? el('span', { class: 'share-main' }, label) : label, sub ? el('span', { class: 'share-sub' }, sub) : null);
  return [
    el('p', { class: 'menu-label' }, '보내기 · 인쇄'),
    item(`${dayLabel(date)} 일정`, '카톡·메시지로 보내기', async () => sendText(`${dayLabel(date)} 일정`, await dayText(date, appName))),
    item('이 주 일정', `${formatShort(weekStart)} ~ ${formatShort(end)}`, async () => sendText('이번 주 일정', await weekText(weekStart, appName))),
    item('인쇄 / PDF로 저장', '', () => printCalendar(beforePrint)),
    ...(onOpenLinks ? [
      el('p', { class: 'menu-label' }, '링크 · 위젯'),
      item('보기 전용 링크…', '', () => onOpenLinks('share')),
      item('캘린더 구독…', '', () => onOpenLinks('ics')),
      item('홈 화면 위젯…', '', () => onOpenLinks('widget')),
    ] : []),
  ];
}
