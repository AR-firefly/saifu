/** competitionCard.js — 竞赛卡片（P5 列表页 与 P4 结果页共用） */

import { registrationLabel, registrationInfo } from './registration.js';

export function esc(s) {
  return String(s ?? '').replace(/[&<>"']/g, (m) =>
    ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
}

/** 从知识库字段生成彩色 emoji 标签 */
function emojiTags(c) {
  const tags = [{ html: esc(registrationLabel(c)), cls: 'tag-deadline' }];
  if (c.fee) {
    if (c.fee.includes('免费')) tags.push({ html: '🆓 免费', cls: 'tag-score' });
    else tags.push({ html: '💰 ' + c.fee, cls: 'tag-focus' });
  }
  if (c.form) {
    const f = c.form;
    if (f.includes('个人') && f.includes('团队')) tags.push({ html: '🧑‍🤝‍🧑 均可', cls: 'tag-cat' });
    else if (f.includes('团队')) tags.push({ html: '👥 团队', cls: 'tag-cat' });
    else if (f.includes('个人')) tags.push({ html: '🧑 个人', cls: 'tag-cat' });
  }
  if (c.education_label) tags.push({ html: c.education_label, cls: 'tag-cat' });

  return tags;
}

/**
 * @param {object} c 竞赛对象
 * @param {object} opt { score?: number, index?: number, showPlan?: boolean }
 */
export function competitionCard(c, opt = {}) {
  const tags = emojiTags(c);
  const alt = String(c.alt_name || '').split(/[;；、,，/|]/).map((s) => s.trim()).filter(Boolean)[0];

  // 排名渐变顶边条（金银铜）
  const topClass = typeof opt.index === 'number' && opt.index < 3 ? ` top-${opt.index + 1}` : '';

  // 大号匹配度百分比（调研结果页才有 score）
  const score = typeof opt.score === 'number'
    ? `<div class="card-score">${Math.round(opt.score)}<small>%</small></div>`
    : '';

  const chips = tags.map((t) => `<span class="card-tag ${t.cls}">${esc(t.html)}</span>`).join('');

  return `<article class="comp-card${topClass}" tabindex="0" data-id="${esc(c.id)}" role="button" aria-label="${esc(c.name)}">
  ${score}
  <div class="comp-top">
    <h3 class="comp-title">${esc(c.name)}</h3>
    <span class="comp-idx">${String(c.id).startsWith('public-') ? '已核验' : esc(String(c.id).padStart(2, '0'))}</span>
  </div>
  ${alt ? `<div class="comp-alt">🏷️ 简称：${esc(alt)}</div>` : ''}
  <div class="comp-chips">${chips}</div>
  ${registrationInfo(c, esc)}
  <div class="comp-actions">
    <button class="btn btn-ghost btn-sm" type="button" data-action="detail" data-id="${esc(c.id)}">👁️ 查看详情</button>
    ${opt.showPlan === false ? '' : `<button class="btn btn-primary btn-sm" type="button" data-action="plan" data-id="${esc(c.id)}">🗓️ 开始规划</button>`}
  </div>
</article>`;
}

/** 卡片网格 + 点击委托（卡片任意处进详情，规划按钮单独拦截） */
export function bindCards(container, { onDetail, onPlan }) {
  container.addEventListener('click', (e) => {
    if (e.target.closest('a')) return;
    const btn = e.target.closest('[data-action]');
    if (btn) {
      e.stopPropagation();
      const id = btn.dataset.id;
      if (btn.dataset.action === 'plan') onPlan && onPlan(id);
      else onDetail && onDetail(id);
      return;
    }
    const card = e.target.closest('.comp-card');
    if (card) onDetail && onDetail(card.dataset.id);
  });

  container.addEventListener('keydown', (e) => {
    if (e.target.closest('a, button')) return;
    if (e.key !== 'Enter' && e.key !== ' ') return;
    const card = e.target.closest('.comp-card');
    if (!card) return;
    e.preventDefault();
    onDetail && onDetail(card.dataset.id);
  });
}
