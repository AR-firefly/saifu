import { WINDOWS } from '../data/registration.js';

export const STATUS = {
  open: '🟢 正在报名',
  upcoming: '🔵 即将开放',
  pending: '🟡 时间待确认',
  closed: '⚪ 已截止',
};

function windowFor(c) {
  return WINDOWS[c._kb_id ?? c.id] || c.registration || {};
}

function classify(c, now) {
  const w = windowFor(c);
  const parse = value => Date.parse(value?.length === 10 ? value + 'T00:00:00+08:00' : value);
  const start = parse(w.start);
  const end = parse(w.end) + (w.end?.length === 10 ? 86400000 : 0);
  if (!w.verified_at || !/^https?:\/\//i.test(w.notice_url) || !Number.isFinite(end) || (w.start && !(start < end))) return 'pending';
  const beijingYear = timestamp => new Date(timestamp + 8 * 3600000).getUTCFullYear();
  if (beijingYear(end - 1) < beijingYear(now)) return 'pending';
  if (!w.start) return now >= end ? 'closed' : 'deadline_only';
  if (now < start) return 'upcoming';
  return now >= end ? 'closed' : 'open';
}

export function registrationStatus(c, now = Date.now()) {
  const state = classify(c, now);
  return state === 'deadline_only' ? 'pending' : state;
}

export function registrationLabel(c) {
  const state = classify(c, Date.now());
  const scope = windowFor(c).scope;
  const label = state === 'deadline_only' ? '🟡 开放时间待确认' : STATUS[state];
  return scope ? scope + ' · ' + label : label;
}

function displayTime(iso) {
  if (!iso) return '尚未核验';
  return iso.slice(0, iso[16] === ':' ? 19 : 16).replace('T', ' ');
}

export function registrationInfo(c, esc) {
  const w = windowFor(c);
  const state = classify(c, Date.now());
  const source = w.source || c.organizer || (String(c.id).startsWith('custom-') ? '个人填写' :
    Number.isInteger(c.id) ? '内置竞赛库' : '赛事资料');
  const hasNotice = /^https?:\/\//i.test(w.notice_url);
  const link = hasNotice ? w.notice_url : w.source_url || w.homepage;
  const label = hasNotice ? '官方通知' : w.source_url ? '参考资料' : '赛事官网';
  const notice = !/^https?:\/\//i.test(link) ? '官方通知待补充' :
    `<a href="${esc(link)}" target="_blank" rel="noopener noreferrer">${label} ↗</a>`;
  const title = state === 'pending' ? '往年参考' : w.start ? '报名' : '报名截止';
  const from = w.start ? esc(displayTime(w.start)) + ' 至 ' : '';
  const dates = !hasNotice || !w.verified_at || !w.end ? '' :
    `<div>${title}（北京时间） ${from}${esc(displayTime(w.end))}</div>`;
  return `<div class="form-hint">${dates}${w.note ? `<div>${esc(w.note)}</div>` : ""}<div>来源 · ${esc(source)}</div>
    <div>${w.verified_at ? '最后核验' : '最近查找'} · ${esc(displayTime(w.verified_at || w.checked_at))} · ${notice}</div></div>`;
}
