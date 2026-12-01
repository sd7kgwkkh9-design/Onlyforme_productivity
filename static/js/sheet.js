// 편집 화면 — 같은 화면을 두 곳에 띄울 수 있다.
//
//   팝업(modal)    : 휴대폰처럼 좁은 화면에서 날짜를 누르면 뜨는 창, 그리고 카테고리 관리
//   오른쪽 칸(pane): 넓은 화면에서 달력 오른쪽에 늘 붙어 있는 칸
//
// 한 곳 안에서 화면이 바뀌며 나온다.
//   day        : 선택한 날짜의 일정 목록  ─┐ 일정을 누르거나 추가 → form
//   form       : 일정 추가/수정            ─┘ 저장/취소하면 원래 화면으로 돌아감
//                (메모장의 '할 일'을 눌렀을 때도 이 form으로 수정한다)
//   categories : 카테고리 관리 (팝업만)
//   그 밖      : 다른 파일이 이 창에 그리는 화면 (routines.js의 루틴 편집, habits.js·annivs.js, diary.js의 일기 모아 보기) → showView()
//
// 하루 화면: 위에는 일정, 그 아래에 '오늘의 루틴'(그날의 루틴 기록)이 따로 보인다.
// 맨 위에 그날의 기념일(🎂 엄마 생신), 시간표의 수업은 보기 설정에 따라 일정 위(같이) 또는 아래(아래)에.
//         일정 입력 창에 '프로젝트'와 '⚡ 급한 할 일'이 생겼다.
// 맨 아래(고정)에는 루틴 버튼 줄이 있고, 누르면 시간·메모만 적는 작은 기록 창이 열린다 (routines.js).
// 일정·루틴 기록을 두 손가락 클릭(오른쪽 클릭)하면 메뉴가 뜬다 (메뉴 내용은 main.js가 정한다).

import { api } from './api.js';
import { MultiDatePicker } from './datepicker.js';
import { makeSortable } from './reorder.js';
import { timeSelect } from './timepicker.js';
import { routineBar, routineLogView, routineManager, routineSection } from './routines.js';
import {
  addDays, ask, categoryChips, daysBetween, ddayLabel, dragToCalendar, el, formatLong, formatShort, icon, parseDateStr, todayStr,
  toast,
} from './utils.js';
import { openDecor, setMarks } from './decor.js';
import { diaryEditor, diarySection } from './diary.js';
import { decorateTimed, weatherHours, weatherLine } from './weather.js';
import { classSection, displayMode } from './timetable.js';
import { holidayOn } from './holidays.js';

// 카테고리 색 12가지. 색상환을 고르게 돌되 이웃한 색끼리는 밝기도 다르게 했다.
// OKLab 거리로 가장 가까운 두 색도 0.108 이상 (tests/test_v0153.py가 0.1 넘는지 확인한다).
const PALETTE = ['#E23439', '#F7791A', '#E8B616', '#94CD2B', '#258D48', '#12A7A7', '#4EB8E9', '#3969D9', '#9F5CED', '#BF2DA9', '#F68DC1', '#A87346'];
const COLOR_NAMES = ['빨강', '주황', '노랑', '연두', '초록', '청록', '하늘', '파랑', '보라', '자홍', '분홍', '갈색'];
// '골고루 나누기'와 새 카테고리의 기본 색 순서: 앞에서부터 몇 개를 써도 서로 가장 멀다 (파랑 → 빨강 → 연두 → 초록 → …)
const SPREAD = ['#3969D9', '#E23439', '#94CD2B', '#258D48', '#BF2DA9', '#F68DC1', '#A87346', '#F7791A', '#9F5CED', '#E8B616', '#12A7A7', '#4EB8E9'];

// 두 곳이 함께 쓰는 값
const shared = {
  categories: [],
  lastCategoryId: null, // 새 일정을 만들 때 직전에 고른 카테고리를 기본값으로
  onDataChanged: async () => {},
  onItemMenu: null,     // (event, occurrence, sheet) — 일정을 오른쪽 클릭했을 때 (main.js)
  onLogMenu: null,      // (event, log, sheet)        — 루틴 기록을 오른쪽 클릭했을 때
  onEditClass: () => {}, // (blockId) — 하루 화면의 수업 → 시간표에서 고치기
  onOpenAnnivs: () => {}, // 기념일 창
  onOpenRepeats: () => {}, // 반복하는 일 창
};

export function configureSheets({ onDataChanged, onItemMenu = null, onLogMenu = null, onEditClass = () => {}, onOpenAnnivs = () => {}, onOpenRepeats = () => {} }) {
  shared.onDataChanged = onDataChanged;
  shared.onItemMenu = onItemMenu;
  shared.onLogMenu = onLogMenu;
  shared.onEditClass = onEditClass;
  shared.onOpenAnnivs = onOpenAnnivs;
  shared.onOpenRepeats = onOpenRepeats;
}

async function loadCategories() {
  shared.categories = await api.categories();
  return shared.categories;
}

async function dataChanged() {
  try { await shared.onDataChanged(); } catch (e) { toast(e.message, 'error'); }
}

export class Sheet {
  /**
   * @param {HTMLElement} root  .sheet-title / .sheet-sub / .sheet-body / .sheet-foot / .sheet-back 를 가진 요소
   *                            (팝업이면 <dialog> 자체)
   * @param {object} opts
   * @param {'modal'|'pane'} opts.kind
   * @param {(view: string) => void} [opts.onShow]       화면이 바뀔 때
   */
  constructor(root, { kind, onShow = () => {} }) {
    this.root = root;
    this.kind = kind;
    this.onShow = onShow;
    this.titleEl = root.querySelector('.sheet-title');
    this.subEl = root.querySelector('.sheet-sub');
    this.bodyEl = root.querySelector('.sheet-body');
    this.footEl = root.querySelector('.sheet-foot');
    this.backBtn = root.querySelector('.sheet-back');

    this.view = null;   // 'day' | 'form' | 'categories' | showView()로 연 화면 이름
    this.day = todayStr();
    this.form = null;   // { mode, item, scope, ctxDate, returnTo, prefill, copy }
    this.custom = null; // showView()로 연 화면 { render, returnTo }

    this.backBtn.addEventListener('click', () => this.goBack());
    if (kind === 'modal') {
      root.querySelector('.sheet-close').addEventListener('click', () => root.close());
      root.addEventListener('click', (e) => { if (e.target === root) root.close(); }); // 배경 클릭
      root.addEventListener('close', () => { this.leave(); this.custom = null; this.view = null; });
    }
  }

  // ---------------------------------------------------------------- 공통
  get isOpen() {
    return this.kind === 'pane' ? true : this.root.open;
  }

  open(view) {
    this.view = view;
    if (this.kind === 'modal' && !this.root.open) {
      this.root.showModal();
      this.titleEl.focus(); // 닫기 버튼 대신 제목에 포커스 (화면 읽기 프로그램이 제목부터 읽도록)
    }
    this.onShow(view);
    this.bodyEl.scrollTop = 0;
  }

  close() {
    if (this.kind === 'modal') this.root.close();
    else this.showDay(this.day); // 오른쪽 칸은 닫히지 않고 그 날짜 목록으로 돌아간다
  }

  // day: 하루 화면이면 그 날짜 → 일요일·공휴일은 빨강, 토요일은 파랑, 공휴일 이름은 제목 옆에
  setHead(title, sub = '', { back = false, day = null, holiday = '' } = {}) {
    const dow = day ? parseDateStr(day).getDay() : -1;
    this.titleEl.replaceChildren(title, ...(holiday ? [el('span', { class: 'sheet-holiday' }, holiday)] : []));
    this.titleEl.classList.toggle('is-sun', dow === 0 || Boolean(holiday));
    this.titleEl.classList.toggle('is-sat', dow === 6 && !holiday);
    this.subEl.textContent = sub;
    this.subEl.hidden = !sub;
    this.backBtn.hidden = !back;
  }

  setBody(...nodes) { this.bodyEl.replaceChildren(...nodes.filter(Boolean)); }

  // 날씨가 늦게 들어왔을 때: 하루 목록 맨 위의 날씨 줄과 일정 옆 '그 시간의 날씨'만 바꾼다 (목록은 다시 불러오지 않는다)
  updateWeather() {
    const top = this.view === 'day' ? this.bodyEl.querySelector(':scope > .day-top') : null;
    if (!top) return;
    top.querySelector('.wx-line')?.remove();
    top.querySelector('.wx-hours')?.remove();
    const line = weatherLine(this.day);
    if (line) top.prepend(line);
    const hours = weatherHours(this.day);
    if (hours) top.append(hours);
    decorateTimed(this.bodyEl);
  }

  // 하루 화면 맨 위: [그날 서울 날씨 ……… ⭐ 스티커] + 아래 줄에 주요 시간대별 날씨
  dayTop(date, mark) {
    const label = mark?.sticker ? `이 날 스티커 (지금: ${mark.sticker})` : '이 날 스티커 붙이기';
    return el('div', { class: 'day-top' },
      weatherLine(date),
      el('button', {
        type: 'button', class: 'decor-btn', 'aria-label': label, title: label,
        onclick: () => openDecor(date, () => shared.onDataChanged()),
      }, mark?.sticker ? el('span', { class: 'decor-btn-sticker', 'aria-hidden': 'true' }, mark.sticker) : null, '스티커'),
      weatherHours(date),
    );
  }

  setFoot(...nodes) {
    const real = nodes.filter(Boolean); // null(예: 새 일정에는 없는 삭제 버튼)은 빼고
    this.footEl.replaceChildren(...real);
    this.footEl.hidden = real.length === 0;
  }

  loading() { this.setBody(el('p', { class: 'muted pad' }, '불러오는 중…')); this.setFoot(); }

  failed(err) { this.setBody(el('p', { class: 'form-error', role: 'alert' }, err.message)); }

  // 다른 기기에서 바뀐 내용이 들어왔을 때 / 다른 곳에서 저장했을 때: 목록 화면이면 다시 그린다.
  // (일정을 입력하는 중이거나 순서를 끌고 있을 때는 방해하지 않도록 건드리지 않는다)
  refreshList() {
    if (!this.isOpen || this.bodyEl.querySelector('.is-sorting')) return;
    if (this.view === 'day') this.renderDay();
    else if (this.custom?.refresh) this.custom.refresh(this);
  }

  // 다른 파일이 이 창 안에 그리는 화면 (루틴 편집, 습관, 기념일, 일기 모아 보기)
  //   render(sheet)   : 화면을 그린다 (sheet.setHead / setBody / setFoot 사용)
  //   refresh(sheet)  : 다른 기기에서 바뀐 내용이 들어왔을 때 (없으면 그대로 둔다)
  //   returnTo        : 뒤로(←)를 누르면 돌아갈 곳 ('day' 등). 없으면 창을 닫는다.
  //   onBack(sheet)   : 뒤로(←)를 누르면 returnTo 대신 이걸 부른다 (일기 모아 보기 → 목록으로)
  //   onLeave()       : 다른 화면으로 가기 전에 마무리 (일기의 마지막 글자 저장)
  async showView(name, view) {
    await this.leave();
    this.form = null;
    this.custom = { refresh: null, returnTo: null, ...view };
    this.open(name);
    await view.render(this);
  }

  async leave() {
    const c = this.custom;
    if (c?.onLeave) { try { await c.onLeave(); } catch (e) { console.error(e); } }
  }

  // ---------------------------------------------------------------- day
  async showDay(date) {
    await this.leave();
    this.custom = null;
    const sameDay = this.view === 'day' && this.day === date;
    this.day = date;
    this.form = null;
    this.open('day');
    await this.renderDay({ keepContent: sameDay });
  }

  async renderDay({ keepContent = true } = {}) {
    const date = this.day;
    const sub = date === todayStr() ? '오늘' : '';
    this.setHead(formatLong(date), sub, { day: date });
    // 공휴일은 달력이 이미 받아 둔 것을 쓴다 (처음 보는 해만 서버에 한 번 묻는다)
    holidayOn(date).then((holiday) => {
      if (holiday && this.view === 'day' && this.day === date) this.setHead(formatLong(date), sub, { day: date, holiday });
    });
    // 다른 날짜로 바꿀 때도 '불러오는 중'으로 비우지 않고, 보던 목록을 흐리게 둔 채 새 내용으로 바꾼다
    // (미리 받아 둔 날짜는 바로 바뀌어서 흐려지는 것도 보이지 않는다 — api.js의 기억해 두기, main.js의 미리 받기)
    const hasList = this.bodyEl.querySelector('.item-list, .empty, .routine-day, .tt-day');
    if (!hasList) this.loading();
    else if (!keepContent) this.bodyEl.classList.add('is-busy');

    let list;
    let routines;
    let logs;
    let mark;
    let classes;
    let annivs;
    let repeats;
    let diary;
    try {
      // 일정 + 루틴 기록 + 루틴 버튼 + 꾸밈 + 수업 + 기념일 + 일기를 한 번에
      ({ items: list, logs, routines, mark, classes = [], annivs = [], diary = null, repeats = [] } = await api.day(date));
      setMarks(mark ? [mark] : [], date, addDays(date, 1), diary ? [diary] : []);
    } catch (e) {
      this.bodyEl.classList.remove('is-busy');
      return this.failed(e);
    }
    if (this.view !== 'day' || this.day !== date) return; // 그 사이 다른 화면으로 바뀌었으면 무시
    this.bodyEl.classList.remove('is-busy');

    // 0) 기념일 · 시간표의 수업 (보기 설정: 같이 = 일정 위, 아래 = 일정 아래, 따로 = 안 보임)
    const mode = displayMode();
    const shownClasses = mode === 'only' ? [] : classes;
    const annivLine = annivs.length
      ? el('div', { class: 'anniv-line' }, annivs.map((a) => el('button', {
          type: 'button', class: 'anniv-chip', title: '기념일 — 눌러서 기념일 창 열기', onclick: () => shared.onOpenAnnivs(),
        }, `${a.emoji} ${a.title}${a.label ? ` ${a.label}` : ''}`)))
      : null;
    // 반복하는 일 — 기념일 줄 아래에 '🗑️ 분리수거 · 9:00' 이름표, 누르면 반복 창에서 고친다
    const repeatLine = repeats.length
      ? el('div', { class: 'repeat-line' }, repeats.map((r) => el('button', {
          type: 'button', class: 'repeat-chip', title: `${r.label}${r.memo ? ` · ${r.memo}` : ''} — 눌러서 고치기`, onclick: () => shared.onOpenRepeats(r.id),
        }, `${r.emoji} ${r.title}`, r.time ? el('span', { class: 'repeat-time' }, r.time) : null)))
      : null;
    const classDay = classSection({ date, classes: shownClasses, onChanged: dataChanged, onOpenTimetable: (id) => shared.onEditClass(id) });

    // 1) 일정
    let schedule;
    if (!list.length) {
      const busy = logs.length || shownClasses.length;
      schedule = [el('p', { class: busy ? 'empty small' : 'empty' }, busy ? '일정 없음' : '이 날은 아직 비어 있어요.')];
    } else {
      const sortable = list.length > 1;
      const ul = el('ul', { class: 'item-list' },
        list.map((o) => itemRow({
          ...o,
          sortable,
          toCalendar: this.kind === 'pane',
          badge: runBadge(o) || (o.date_count > 1 ? `${o.date_count}일` : null),
          dday: o.dday && o.date >= todayStr() ? ddayLabel(daysBetween(todayStr(), o.date)) : null,
          onclick: () => this.editFromDay(o),
          oncontextmenu: shared.onItemMenu ? (e) => shared.onItemMenu(e, o, this) : null,
        })));
      if (sortable) makeSortable(ul, { scroller: this.bodyEl, onChange: (ids) => this.saveOrder(date, ids) });
      schedule = [ul, sortable ? el('p', { class: 'list-hint' }, '오른쪽 ≡를 끌어서 순서를 바꿀 수 있어요.') : null];
    }
    // 2) 그날의 루틴 기록 (일정 아래, 같이 스크롤)
    const routineDay = logs.length
      ? routineSection({
          date, logs,
          onOpen: (log) => this.showRoutineLog({ mode: 'edit', log }),
          onMenu: shared.onLogMenu ? (e, log) => shared.onLogMenu(e, log, this) : null,
          toCalendar: this.kind === 'pane',
        })
      : null;
    // 맨 위: 그날 서울 날씨(오늘부터 일주일만) + 스티커 / 맨 아래: 일기
    this.setBody(this.dayTop(date, mark), annivLine, repeatLine,
      mode === 'with' ? classDay : null, ...schedule, mode === 'below' ? classDay : null, routineDay,
      diarySection({ date, diary, onOpen: () => this.showDiary(date) }));
    decorateTimed(this.bodyEl); // 일정 옆에 그 시간의 날씨

    this.setFoot(
      el('div', { class: 'day-foot' },
        routines ? routineBar({
          date,
          routines,
          onPick: (r) => this.showRoutineLog({ mode: 'create', routine: r, date }),
          onEdit: () => this.showRoutines(),
        }) : null,
        el('button', { type: 'button', class: 'btn primary wide', onclick: () =>
          this.openForm({ mode: 'create', ctxDate: date, returnTo: 'day' }) }, '일정 추가'),
      ),
    );
  }

  // 일기 쓰는 화면. 뒤로·완료를 누르면 그날 화면으로
  async showDiary(date) {
    this.day = date;
    await this.showView('diary', diaryEditor({ date, onChanged: dataChanged, returnTo: 'day' }));
  }

  async showRoutines() {
    await this.showView('routines', routineManager({ onChanged: dataChanged, returnTo: 'day' }));
  }

  // 루틴 기록 창 (시간·메모만). returnTo: 저장/취소 뒤 돌아갈 곳 (빠른 입력의 '자세히'로 열면 null = 닫기)
  async showRoutineLog({ returnTo = 'day', ...opts }) {
    if (opts.date) this.day = opts.date;
    else if (opts.log) this.day = opts.log.date;
    await this.showView('routineLog', routineLogView({ ...opts, onChanged: dataChanged, returnTo }));
  }

  async saveOrder(date, ids) {
    try {
      await api.reorderDay(date, ids);
      await dataChanged(); // 월간·주간 화면에도 같은 순서로 반영
    } catch (e) {
      toast(e.message, 'error');
      if (this.view === 'day' && this.day === date) this.renderDay(); // 서버 기준 순서로 되돌리기
    }
  }

  async editFromDay(occ) {
    let scope = 'all';
    if (occ.date_count > 1) {
      scope = await ask(
        `이 일정은 ${occ.date_count}개 날짜에 들어 있어요. 어디에 적용할까요?`,
        [
          { label: `${formatShort(occ.date)}만`, value: 'single', kind: 'primary' },
          { label: `모든 날짜 (${occ.date_count}일)`, value: 'all' },
          { label: '취소', value: null, kind: 'ghost' },
        ],
      );
      if (!scope) return;
    }
    try {
      const item = await api.getItem(occ.id);
      await this.openForm({ mode: 'edit', item, scope, ctxDate: occ.date, returnTo: 'day' });
    } catch (e) { toast(e.message, 'error'); }
  }

  // ---------------------------------------------------------------- form
  async openForm(form) {
    await this.leave();
    this.custom = null;
    this.form = form;
    this.open('form');
    try {
      await loadCategories();
      shared.projects = (await api.inbox()).projects || []; // 프로젝트 고르기
    } catch (e) { return this.failed(e); }
    this.renderForm();
  }

  async goBack() {
    if (!this.form && this.custom?.onBack) return this.custom.onBack(this);
    const to = this.form ? this.form.returnTo : this.custom?.returnTo;
    await this.leave();
    this.form = null;
    this.custom = null;
    if (to === 'day') this.showDay(this.day);
    else this.close();
  }

  renderForm() {
    const { mode, item, scope, ctxDate, prefill = null, copy = false } = this.form;
    const isEdit = mode === 'edit';
    const multi = isEdit && item.dates.length > 1;
    const pre = prefill || {}; // 새 일정의 처음 값 (복사, 빠른 입력의 '자세히')

    let sub = '';
    if (isEdit && scope === 'single') sub = `${formatShort(ctxDate)} 하루만 바뀌어요`;
    else if (multi) sub = `${item.dates.length}개 날짜 모두에 적용돼요`;
    else if (copy) sub = '복사본이에요. 날짜를 바꾸고 저장하세요.';
    this.setHead(isEdit ? '일정 수정' : copy ? '일정 복사' : '새 일정', sub, { back: Boolean(this.form.returnTo) || this.kind === 'pane' });

    // 처음 값 정하기
    const cats = shared.categories;
    const defaultCat = cats.find((c) => c.is_default);
    const preCat = cats.some((c) => c.id === pre.category_id) ? pre.category_id : null;
    const initialCat = item?.category.id ?? preCat
      ?? (cats.some((c) => c.id === shared.lastCategoryId) ? shared.lastCategoryId : defaultCat.id);
    const initialDates = !isEdit
      ? (pre.dates ?? (ctxDate ? [ctxDate] : []))
      : scope === 'single' ? [ctxDate] : item.dates;
    const src = isEdit ? item : pre; // 제목·시간·메모·D-day의 처음 값

    // 같은 화면에 팝업과 오른쪽 칸이 동시에 있을 수 있으므로 id가 겹치지 않게 앞에 붙인다
    const uid = this.kind;
    const ids = {
      title: `${uid}-f-title`, hasTime: `${uid}-f-has-time`, start: `${uid}-f-start`,
      end: `${uid}-f-end`, memo: `${uid}-f-memo`, form: `${uid}-item-form`,
    };

    // --- 제목
    const titleInput = el('input', {
      type: 'text', id: ids.title, class: 'input f-title', maxlength: '100', required: true,
      placeholder: '무엇을 해야 하나요?', autocomplete: 'off', value: src?.title ?? '',
    });

    // --- 카테고리 (색 칩 라디오)
    const catChips = categoryChips(cats, initialCat, `${uid}-category`);
    const catGroup = catChips.node;

    // --- 시간 (선택): 시작·끝 중 하나만 골라도 된다. 24시간 표기.
    const hadTime = Boolean(src?.start_time || src?.end_time);
    const hasTime = el('input', { type: 'checkbox', id: ids.hasTime, class: 'f-has-time', checked: hadTime });
    const startField = timeSelect('시작', ids.start, src?.start_time, 'f-start');
    const endField = timeSelect('끝', ids.end, src?.end_time, 'f-end');
    const timeFields = el('div', { class: 'time-fields' }, startField.node, el('span', { class: 'time-tilde' }, '~'), endField.node);
    timeFields.hidden = !hasTime.checked;
    hasTime.addEventListener('change', () => {
      timeFields.hidden = !hasTime.checked;
      if (hasTime.checked) {
        if (!startField.value && !endField.value) startField.set('09:00'); // 처음 켜면 9시로 시작
        startField.focus();
      }
    });

    // --- 날짜 (여러 개). 연달아 있는 날짜가 생기면 '이어서 보기' 스위치가 보인다
    const picker = new MultiDatePicker({ selected: initialDates, anchor: ctxDate, onChange: (dates) => { spanField.hidden = !hasRun(dates); } });

    // --- 메모
    const memoInput = el('textarea', {
      id: ids.memo, class: 'input f-memo', rows: '2', maxlength: '2000', placeholder: '메모 (선택)', value: src?.memo ?? '',
    });

    // --- D-day 표시: 켜 두면 달력 위 띠에 'D-3 기말고사'처럼 남은 날이 보인다
    const ddayInput = el('input', { type: 'checkbox', id: `${uid}-f-dday`, class: 'f-dday', checked: Boolean(src?.dday) });
    // --- 이어서 보기: 여행처럼 며칠 이어지는 일정을 달력에 막대 하나로. 연달아 있는 날짜가 있을 때만 보인다
    const spanInput = el('input', { type: 'checkbox', id: `${uid}-f-span`, class: 'f-span', checked: Boolean(src?.span) });
    const spanField = el('div', { class: 'field f-span-field', hidden: !hasRun(initialDates) },
      el('label', { class: 'switch', for: `${uid}-f-span` }, spanInput, el('span', { class: 'switch-ui' }), '이어서 보기'),
      el('p', { class: 'field-hint' }, '연달아 있는 날짜를 달력에 막대 하나로 이어 보여 줘요. 여행처럼 며칠 이어지는 일정에 켜 두세요.'),
    );

    // --- 프로젝트: 끝난 프로젝트는 지금 묶여 있는 것만 보인다
    const currentProject = isEdit ? item.project?.id ?? null : pre.project_id ?? null;
    const projects = (shared.projects || []).filter((p) => p.status !== 'done' || p.id === currentProject);
    const projectSelect = projects.length
      ? el('select', { id: `${uid}-f-project`, class: 'input f-project', 'aria-label': '프로젝트' },
          el('option', { value: '' }, '없음'),
          projects.map((p) => el('option', { value: String(p.id), selected: p.id === currentProject }, p.title)))
      : null;
    // --- 급한 할 일: 날짜를 비워 둔 할 일일 때 첫 화면 '오늘 챙길 것'에 보인다
    const urgentInput = el('input', { type: 'checkbox', id: `${uid}-f-urgent`, class: 'f-urgent', checked: Boolean(src?.urgent) });

    const errorEl = el('p', { class: 'form-error', role: 'alert', hidden: true });

    const form = el('form', { id: ids.form, class: 'form item-form', novalidate: true },
      field('제목', titleInput, ids.title),
      field('메모', memoInput, ids.memo),   // 맨 아래 있어서 놓치기 쉬웠다 → 제목 바로 밑으로
      fieldset('카테고리', catGroup),
      el('div', { class: 'field' },
        el('div', { class: 'time-row' },
          el('label', { class: 'switch', for: ids.hasTime }, hasTime, el('span', { class: 'switch-ui' }), '시간 지정'),
          timeFields,
        ),
      ),
      fieldset('날짜', picker.root),
      spanField,
      el('div', { class: 'field' },
        el('label', { class: 'switch', for: `${uid}-f-dday` }, ddayInput, el('span', { class: 'switch-ui' }), 'D-day로 표시'),
        el('p', { class: 'field-hint' }, '달력 위쪽에 남은 날짜가 보여요. 시험·마감처럼 꼭 챙길 일정에 켜 두세요.'),
      ),
      el('div', { class: 'field' },
        el('label', { class: 'switch', for: `${uid}-f-urgent` }, urgentInput, el('span', { class: 'switch-ui' }), '⚡ 급한 할 일'),
        el('p', { class: 'field-hint' }, '날짜를 비워 둔 할 일이면 맨 위로 올라오고 첫 화면 \'오늘 챙길 것\'에 보여요.'),
      ),
      projectSelect ? field('프로젝트', projectSelect, `${uid}-f-project`) : null,
      errorEl,
    );

    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const payload = {
        title: titleInput.value.trim(),
        memo: memoInput.value.trim(),
        category_id: catChips.value ?? defaultCat.id,
        start_time: hasTime.checked ? startField.value : null,
        end_time: hasTime.checked ? endField.value : null,
        dates: picker.dates,
        dday: ddayInput.checked,
        urgent: urgentInput.checked,
        span: spanInput.checked,
        ...(projectSelect ? { project_id: projectSelect.value ? Number(projectSelect.value) : null } : {}),
      };
      if (!payload.title) return showError(errorEl, '제목을 입력해 주세요.', titleInput);
      if (hasTime.checked && !payload.start_time && !payload.end_time) {
        return showError(errorEl, '시작이나 끝 시간 중 하나는 골라 주세요. 시간이 필요 없으면 시간 지정을 꺼 주세요.', startField.hourEl);
      }
      if (payload.start_time && payload.end_time && payload.end_time <= payload.start_time) {
        return showError(errorEl, '끝 시간은 시작 시간보다 늦어야 해요.', endField.hourEl);
      }

      saveBtn.disabled = true;
      try {
        if (isEdit) await api.updateItem(item.id, { ...payload, scope, date: ctxDate });
        else await api.createItem(payload);
        shared.lastCategoryId = payload.category_id;
        toast(payload.dates.length ? '저장했어요' : '메모장의 할 일에 저장했어요');
        await dataChanged();
        this.goBack();
      } catch (err) {
        showError(errorEl, err.message);
        saveBtn.disabled = false;
      }
    });

    const saveBtn = el('button', { type: 'submit', form: ids.form, class: 'btn primary' }, '저장');
    const deleteBtn = isEdit
      ? el('button', { type: 'button', class: 'btn danger', onclick: () => this.deleteItem(errorEl) }, '삭제')
      : null;
    // 복사: 같은 내용이 채워진 새 일정 화면 (날짜만 바꿔서 저장하면 된다)
    const copyBtn = isEdit
      ? el('button', {
          type: 'button', class: 'btn ghost', title: '같은 내용으로 새 일정 만들기',
          onclick: () => this.openForm({
            mode: 'create', ctxDate, returnTo: this.form.returnTo, copy: true,
            prefill: {
              title: titleInput.value.trim() || item.title, memo: memoInput.value, category_id: catChips.value,
              start_time: hasTime.checked ? startField.value : null, end_time: hasTime.checked ? endField.value : null,
              dday: ddayInput.checked, dates: picker.dates, urgent: urgentInput.checked, span: spanInput.checked,
              project_id: projectSelect?.value ? Number(projectSelect.value) : null,
            },
          }),
        }, '복사')
      : null;

    this.setBody(form);
    this.setFoot(
      deleteBtn,
      copyBtn,
      el('span', { class: 'spacer' }),
      el('button', { type: 'button', class: 'btn ghost', onclick: () => this.goBack() }, '취소'),
      saveBtn,
    );
    if (!isEdit) titleInput.focus();
  }

  async deleteItem(errorEl) {
    const { item, scope, ctxDate } = this.form;
    const single = scope === 'single';
    const question = single
      ? `${formatShort(ctxDate)}에서만 이 일정을 삭제할까요?`
      : item.dates.length > 1
        ? `${item.dates.length}개 날짜에서 모두 삭제할까요?`
        : `'${item.title}'을(를) 삭제할까요?`;
    const ok = await ask(question, [
      { label: '삭제', value: true, kind: 'danger-fill' },
      { label: '취소', value: null, kind: 'ghost' },
    ]);
    if (!ok) return;
    try {
      await api.deleteItem(item.id, scope, ctxDate || '');
      toast('삭제했어요');
      await dataChanged();
      this.goBack();
    } catch (e) { showError(errorEl, e.message); }
  }

  // ---------------------------------------------------------------- categories (팝업)
  async showCategories() {
    this.open('categories');
    await this.renderCategories();
  }

  async renderCategories(editingId = null) {
    this.setHead('카테고리', '카테고리를 지우면 그 안의 일정은 미분류로 옮겨져요.');
    if (!shared.categories.length) this.loading();
    try { await loadCategories(); } catch (e) { return this.failed(e); }
    if (this.view !== 'categories') return;

    const rows = shared.categories.map((c) =>
      c.id === editingId ? this.categoryEditRow(c) : this.categoryRow(c, editingId));

    // 새 카테고리 추가 폼
    const nameInput = el('input', { type: 'text', class: 'input', maxlength: '20', placeholder: '예: 수업, 알바, 운동', 'aria-label': '새 카테고리 이름' });
    const unused = SPREAD.find((p) => !shared.categories.some((c) => c.color.toUpperCase() === p)) || SPREAD[0];
    const colors = colorPicker(unused, 'new');
    const errorEl = el('p', { class: 'form-error', role: 'alert', hidden: true });
    const addForm = el('form', { class: 'cat-add', novalidate: true },
      el('h3', { class: 'label' }, '새 카테고리'),
      el('div', { class: 'cat-add-row' }, nameInput, el('button', { type: 'submit', class: 'btn primary' }, '추가')),
      colors.node,
      errorEl,
    );
    addForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      try {
        await api.createCategory({ name: nameInput.value, color: colors.value });
        toast('카테고리를 추가했어요');
        await this.renderCategories();
      } catch (err) { showError(errorEl, err.message, nameInput); }
    });

    // 미분류는 늘 맨 위에 따로, 나머지는 ≡ 손잡이를 끌어서(또는 ↑↓ 키) 순서를 바꾼다
    const fixed = shared.categories.findIndex((c) => c.is_default);
    const top = el('ul', { class: 'cat-list' }, fixed >= 0 ? [rows[fixed]] : []);
    const list = el('ul', { class: 'cat-list cat-sortable' }, rows.filter((_, i) => i !== fixed));
    const movable = shared.categories.filter((c) => !c.is_default);
    if (movable.length > 1 && editingId === null) {
      makeSortable(list, {
        scroller: this.bodyEl,
        onChange: async (ids) => {
          try {
            await api.reorderCategories(ids);
            await dataChanged();
          } catch (e) { toast(e.message, 'error'); await this.renderCategories(); }
        },
      });
    }
    const spread = movable.length > 1 && editingId === null
      ? el('button', { type: 'button', class: 'btn sm ghost cat-spread', onclick: () => this.spreadColors() }, '🎨 색 골고루 나누기')
      : null;
    this.setBody(top, list,
      movable.length > 1 ? el('div', { class: 'cat-tools' }, el('p', { class: 'list-hint' }, '≡를 끌어서 순서를 바꿔요. 일정 입력 창의 카테고리도 이 순서로 보여요.'), spread) : null,
      addForm);
    this.setFoot();
  }

  categoryRow(c, editingId) {
    const sortable = !c.is_default && editingId === null && shared.categories.filter((x) => !x.is_default).length > 1;
    return el('li', { class: 'cat-row', style: { '--cat': c.color }, dataset: { id: String(c.id) } },
      sortable
        ? el('button', { type: 'button', class: 'drag-handle', 'aria-label': `순서 바꾸기: ${c.name} (위아래 화살표로 이동)`, title: '끌어서 순서 바꾸기' }, icon('M5 9h14M5 15h14'))
        : null,
      el('span', { class: 'dot lg' }),
      el('span', { class: 'cat-name' }, c.name),
      // 줄마다 '일정 N개'는 보여 주지 않는다 (삭제할 때 확인 창에서만 알려 준다)
      c.is_default
        ? el('span', { class: 'cat-lock', title: '기본 카테고리는 지울 수 없어요' }, '기본')
        : el('span', { class: 'cat-actions' },
            el('button', { type: 'button', class: 'btn sm ghost', disabled: editingId !== null, onclick: () => this.renderCategories(c.id) }, '수정'),
            el('button', { type: 'button', class: 'btn sm ghost danger', disabled: editingId !== null, onclick: () => this.deleteCategory(c) }, '삭제'),
          ),
    );
  }

  categoryEditRow(c) {
    const nameInput = el('input', { type: 'text', class: 'input', maxlength: '20', value: c.name, 'aria-label': '카테고리 이름' });
    const colors = colorPicker(c.color, `edit-${c.id}`);
    const errorEl = el('p', { class: 'form-error', role: 'alert', hidden: true });
    const form = el('form', { class: 'cat-edit', novalidate: true },
      el('div', { class: 'cat-add-row' },
        nameInput,
        el('button', { type: 'button', class: 'btn ghost', onclick: () => this.renderCategories() }, '취소'),
        el('button', { type: 'submit', class: 'btn primary' }, '저장'),
      ),
      colors.node,
      errorEl,
    );
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      try {
        await api.updateCategory(c.id, { name: nameInput.value, color: colors.value });
        toast('카테고리를 바꿨어요');
        await dataChanged();
        await this.renderCategories();
      } catch (err) { showError(errorEl, err.message, nameInput); }
    });
    setTimeout(() => nameInput.focus());
    return el('li', { class: 'cat-row editing', dataset: { id: String(c.id) } }, form);
  }

  // 카테고리들에 서로 가장 잘 구분되는 색을 순서대로 한 번에 나눠 준다 (되돌리기 가능)
  async spreadColors() {
    const movable = shared.categories.filter((c) => !c.is_default);
    const ok = await ask(`카테고리 ${movable.length}개에 서로 잘 구분되는 색을 위에서부터 차례로 나눠 줄까요? 지금 색은 바뀌어요.`, [
      { label: '나누기', value: true, kind: 'primary' },
      { label: '취소', value: null, kind: 'ghost' },
    ]);
    if (!ok) return;
    const before = movable.map((c) => ({ id: c.id, name: c.name, color: c.color }));
    try {
      await Promise.all(movable.map((c, i) => api.updateCategory(c.id, { name: c.name, color: SPREAD[i % SPREAD.length] })));
      await dataChanged();
      await this.renderCategories();
      toast('색을 골고루 나눴어요', 'info', {
        action: {
          label: '되돌리기',
          run: async () => {
            await Promise.all(before.map((c) => api.updateCategory(c.id, { name: c.name, color: c.color })));
            await dataChanged();
            if (this.view === 'categories') await this.renderCategories();
          },
        },
      });
    } catch (e) { toast(e.message, 'error'); await this.renderCategories(); }
  }

  async deleteCategory(c) {
    const moved = c.item_count ? ` 일정 ${c.item_count}개는 미분류로 옮겨져요.` : '';
    const ok = await ask(`'${c.name}' 카테고리를 삭제할까요?${moved}`, [
      { label: '삭제', value: true, kind: 'danger-fill' },
      { label: '취소', value: null, kind: 'ghost' },
    ]);
    if (!ok) return;
    try {
      await api.deleteCategory(c.id);
      toast('카테고리를 삭제했어요');
      await dataChanged();
      await this.renderCategories();
    } catch (e) { toast(e.message, 'error'); }
  }
}

// ======================================================================= 화면 조각

// 날짜 목록에 연달아 있는 두 날이 있는지 (이어서 보기 스위치를 보여 줄지)
function hasRun(dates) {
  const sorted = [...dates].sort();
  return sorted.some((d, i) => i > 0 && addDays(sorted[i - 1], 1) === d);
}

// 이어서 보기를 켠 일정의 '2/4일째'
function runBadge(o) {
  if (!o.span || !o.run_start) return null;
  return `${daysBetween(o.run_start, o.date) + 1}/${daysBetween(o.run_start, o.run_end) + 1}일째`;
}

// 일정 한 줄 (하루 목록)
//   showTime=false : 시간 칸을 아예 빼서 제목을 왼쪽에 붙인다 (시간 있는 일정이 하나도 없는 목록용)
//   sortable=true  : 오른쪽에 순서 바꾸기 손잡이(≡)를 붙인다
function itemRow({ id, title, memo, date = null, start_time, end_time, category, badge, dday = null, onclick, oncontextmenu = null, showTime = true, sortable = false, toCalendar = false }) {
  // 시작 시간이 있으면 '그 시간의 날씨'를 붙일 수 있게 표시해 둔다 (weather.js의 decorateTimed)
  const wx = date && start_time ? { wxDate: date, wxTime: start_time } : {};
  const li = el('li', { class: 'item-li', dataset: { id: String(id), ...wx }, style: { '--cat': category.color }, oncontextmenu },
    el('button', { type: 'button', class: showTime ? 'item-row' : 'item-row no-time', onclick },
      showTime ? timeCell(start_time, end_time) : null,
      el('span', { class: 'item-main' },
        el('span', { class: 'item-title' }, dday ? el('span', { class: 'item-dday' }, dday) : null, title),
        el('span', { class: 'item-meta', dataset: { wxSlot: '' } },
          el('span', { class: 'item-cat' }, category.name),
          memo ? el('span', { class: 'item-memo' }, memo.split('\n')[0]) : null,
        ),
      ),
      badge ? el('span', { class: 'item-badge' }, badge) : null,
    ),
    sortable
      ? el('button', {
          type: 'button',
          class: 'drag-handle',
          'aria-label': `순서 바꾸기: ${title} (위아래 화살표로 이동)`,
          title: '끌어서 순서 바꾸기',
        }, icon('M5 9h14M5 15h14'))
      : null,
  );
  // 넓은 화면의 오른쪽 칸에서는 달력의 다른 날짜로 끌어다 놓을 수 있다 (놓으면 옮기기·복사를 고른다)
  return toCalendar && date ? dragToCalendar(li, { type: 'item', id, date, title }, title) : li;
}

// 시간 칸 (시간 없는 일정은 빈칸)
//   둘 다  → 09:00~ (윗줄, 굵게) / 10:30 (아랫줄)
//   시작만 → 09:00~
//   끝만   → ~18:00
function timeCell(start, end) {
  return el('span', { class: 'item-time' },
    start ? el('span', { class: 't-start' }, `${start}~`) : null,
    end ? el('span', { class: start ? 't-end' : 't-start' }, start ? end : `~${end}`) : null,
  );
}

function field(label, input, id) {
  return el('div', { class: 'field' }, el('label', { class: 'label', for: id }, label), input);
}

function fieldset(legend, content) {
  return el('fieldset', { class: 'field' }, el('legend', { class: 'label' }, legend), content);
}

function showError(errorEl, message, focusEl) {
  errorEl.textContent = message;
  errorEl.hidden = false;
  focusEl?.focus();
}

// 색 고르기: 미리 정한 12색 + 직접 고르기(컬러 피커)
function colorPicker(initial, name) {
  let value = initial.toUpperCase();
  const custom = el('input', { type: 'color', class: 'swatch-custom', value: value.toLowerCase(), title: '직접 고르기', 'aria-label': '직접 고르기' });
  const radios = PALETTE.map((color, i) =>
    el('label', { class: 'swatch', style: { '--cat': color }, title: COLOR_NAMES[i] },
      el('input', { type: 'radio', name: `color-${name}`, value: color, checked: color === value, 'aria-label': COLOR_NAMES[i] }),
    ));
  const node = el('div', { class: 'swatches', role: 'radiogroup', 'aria-label': '색상' }, radios, custom);

  node.addEventListener('change', (e) => {
    if (e.target.type === 'radio') {
      value = e.target.value;
      custom.value = value.toLowerCase();
    }
  });
  custom.addEventListener('input', () => {
    value = custom.value.toUpperCase();
    node.querySelectorAll('input[type=radio]').forEach((r) => { r.checked = r.value === value; });
  });
  return { node, get value() { return value; } };
}
