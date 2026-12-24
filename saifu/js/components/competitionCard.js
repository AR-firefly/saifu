/** competitionCard.js — 竞赛卡片（P5 列表页 与 P4 结果页共用） */

import { registrationLabel, registrationInfo } from './registration.js';

export function esc(s) {
  return String(s ?? '').replace(/[&<>"']/g, (m) =>
    ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
}

let whySeq = 0;

const WHY_PENDING_LABELS = new Set(['分组要求见详情', '设高职或专科组', '含专科或高职', '职业院校在校生']);
const WHY_KIND_LABEL = { major: '专业匹配', skill: '技能匹配', interest: '兴趣匹配', goal: '目标匹配' };

function whyEligibility(c) {
  const explanation = c.match_explanation && typeof c.match_explanation === 'object'
    ? c.match_explanation : {};
  const eligibility = explanation.eligibility && typeof explanation.eligibility === 'object'
    ? explanation.eligibility : null;
  if (eligibility) {
    return {
      status: eligibility.status === 'pending' ? 'pending' : '',
      value: String(eligibility.value || ''),
      detail: String(eligibility.detail || ''),
    };
  }
  // Old records do not have the structured explanation; only use fields they really contain.
  const label = String(c.education_label || '').trim();
  if (!label) return null;
  return { status: WHY_PENDING_LABELS.has(label) ? 'pending' : '', value: label, detail: '' };
}

function whyStrengthText(item) {
  const kind = String(item.kind || '');
  const profile = esc(item.profile_value);
  const field = esc(item.field);
  const term = esc(item.term);
  if (kind === 'major') return `你的专业「${profile}」与赛事${field}中的「${term}」相关。`;
  if (kind === 'skill') return `你填写的技能「${profile}」在赛事${field}中有对应依据：「${term}」。`;
  if (kind === 'interest') return `你的兴趣领域「${profile}」与赛事${field}中的「${term}」相关。`;
  if (kind === 'goal') return `你的参赛目标「${profile}」与赛事${field}中的「${term}」相符。`;
  return `你的「${profile}」与赛事${field}中的「${term}」相关。`;
}

/** 只在结果卡片里使用：默认收起，展开后显示引擎给过的依据。 */
function whyHTML(c, id) {
  const reason = String(c.match_reason || '').trim();
  const exp = c.match_explanation && typeof c.match_explanation === 'object' ? c.match_explanation : null;
  if (!reason && !exp) return '';
  const strengths = Array.isArray(exp?.strengths) ? exp.strengths.filter((item) => item && typeof item === 'object') : [];
  const gaps = Array.isArray(exp?.gaps) ? exp.gaps.map(String).filter(Boolean) : [];
  const dimensions = Array.isArray(exp?.dimensions)
    ? exp.dimensions.map((item) => {
      if (!item) return null;
      const raw = item.score;
      if (raw === null || raw === undefined || (typeof raw === 'string' && raw.trim() === '')) return null;
      const number = Number(raw);
      if (!Number.isFinite(number)) return null;
      return {
        key: String(item.key || ''),
        label: String(item.label || WHY_KIND_LABEL[item.key] || '分项'),
        score: Math.max(0, Math.min(100, number)),
      };
    }).filter(Boolean) : [];
  const eligibility = whyEligibility(c);
  const scope = String(c.registration?.scope || '').trim();
  const blocks = [];

  if (reason) {
    blocks.push(`<div class="why-block">
      <h4 class="why-heading">推荐理由原文</h4>
      <p class="why-original">${esc(reason)}</p>
    </div>`);
  }
  if (eligibility) {
    const detail = eligibility.detail && eligibility.detail !== eligibility.value
      ? `<p class="why-detail">${esc(eligibility.detail)}</p>` : '';
    blocks.push(`<div class="why-block">
      <div class="why-block-head">
        <h4 class="why-heading">硬性资格</h4>
        ${eligibility.status === 'pending' ? '<span class="why-pending">待确认</span>' : ''}
      </div>
      <p class="why-qualification">学历/组别${eligibility.value ? '：' + esc(eligibility.value) : '要求待确认'}</p>
      ${detail}${scope ? `<p class="why-detail">适用范围：${esc(scope)}（以本届通知为准）</p>` : ''}
    </div>`);
  }
  if (exp) {
    if (strengths.length) {
      blocks.push(`<div class="why-block">
        <h4 class="why-heading">已有优势</h4>
        <ul class="why-evidence-list">${strengths.map((item) => `<li class="why-evidence">
          <span class="why-kind">${esc(item.label || WHY_KIND_LABEL[item.kind] || '已有优势')}</span>
          <span class="why-claim">${whyStrengthText(item)}</span>
          ${item.excerpt ? `<div class="why-quote">赛事原文：${esc(item.excerpt)}</div>` : ''}
        </li>`).join('')}</ul>
      </div>`);
    }
    blocks.push(`<div class="why-block">
      <h4 class="why-heading">需要补足的能力</h4>
      ${gaps.length
        ? `<ul class="why-gap-list">${gaps.map((item) => `<li>${esc(item)}</li>`).join('')}</ul>`
        : '<p class="why-muted">暂无明确的短板提醒，可以在备赛规划里做一次自测。</p>'}
    </div>`);
    if (dimensions.length) {
      blocks.push(`<div class="why-block">
        <h4 class="why-heading">引擎分项</h4>
        <div class="why-dimensions">${dimensions.map((item) => `<div class="why-dim">
          <span class="why-dim-label">${esc(item.label)}</span>
          <span class="why-dim-bar" role="progressbar" aria-label="${esc(item.label)}" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${item.score}"><span style="width:${item.score}%"></span></span>
          <span class="why-dim-score">${esc(String(item.score))}</span>
        </div>`).join('')}</div>
        <p class="why-muted">分项分数取自引擎原始结果，不用总分换算。</p>
      </div>`);
    }
  } else {
    blocks.push('<p class="why-muted">这条记录只保存了当时的文字推荐理由，没有更细的分项依据。</p>');
  }
  return `<div class="why-panel" id="${esc(id)}" hidden>${blocks.join('')}</div>`;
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
  const reason = String(c.match_reason || '').trim();
  const hasWhy = Boolean(opt.showWhy && (c.match_explanation || reason));
  const whyId = hasWhy ? `why-${++whySeq}` : '';

  return `<article class="comp-card${topClass}" tabindex="0" data-id="${esc(c.id)}" role="button" aria-label="${esc(c.name)}">
  ${score}
  <div class="comp-top">
    <h3 class="comp-title">${esc(c.name)}</h3>
    <span class="comp-idx">${String(c.id).startsWith('public-') ? '已核验' : esc(String(c.id).padStart(2, '0'))}</span>
  </div>
  ${alt ? `<div class="comp-alt">🏷️ 简称：${esc(alt)}</div>` : ''}
  <div class="comp-chips">${chips}</div>
  ${opt.showWhy && reason ? `<p class="card-reason">${esc(reason)}</p>` : ''}
  ${registrationInfo(c, esc)}
  <div class="comp-actions">
    <button class="btn btn-ghost btn-sm" type="button" data-action="detail" data-id="${esc(c.id)}">👁️ 查看详情</button>
    ${opt.showPlan === false ? '' : `<button class="btn btn-primary btn-sm" type="button" data-action="plan" data-id="${esc(c.id)}">🗓️ 开始规划</button>`}
  </div>
  ${hasWhy ? `<button class="why-toggle" type="button" data-action="why" data-id="${esc(c.id)}" aria-expanded="false" aria-controls="${esc(whyId)}"><span class="why-toggle-text">为什么推荐</span><span class="why-caret" aria-hidden="true">⌄</span></button>${whyHTML(c, whyId)}` : ''}
</article>`;
}

/** 卡片网格 + 点击委托（卡片任意处进详情，规划按钮单独拦截） */
export function bindCards(container, { onDetail, onPlan }) {
  container.addEventListener('click', (e) => {
    if (e.target.closest('a')) return;
    if (e.target.closest('.why-panel')) return;
    const btn = e.target.closest('[data-action]');
    if (btn) {
      e.stopPropagation();
      const id = btn.dataset.id;
      if (btn.dataset.action === 'plan') onPlan && onPlan(id);
      else if (btn.dataset.action === 'why') {
        const panel = document.getElementById(btn.getAttribute('aria-controls'));
        if (panel) {
          const open = panel.hidden;
          panel.hidden = !open;
          btn.setAttribute('aria-expanded', String(open));
          btn.querySelector('.why-toggle-text').textContent = open ? '收起理由' : '为什么推荐';
        }
      }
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
