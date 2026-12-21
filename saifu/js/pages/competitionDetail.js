/**
 * pages/competitionDetail.js — P6 竞赛详情
 *
 * 需求（xlsx 第 33–36 行）：展示全部字段
 *   名称/全称/简称、举办时间、费用、参赛形式、赛制、参赛类别、参赛要求、其他赛道、官网链接
 *   点官网链接 → 跳外部；点返回 → 上一界面；点「规划」→ 生成规划并跳「我的竞赛规划」
 */

import { registrationLabel, registrationInfo } from '../components/registration.js';
import { byId } from '../api/competitions.js';
import { esc } from '../components/competitionCard.js';
import { toast } from '../components/toast.js';
import { store } from '../store.js';
import { go } from '../router.js';
import { privateCompetitionPage, publishedCompetitionPage } from '../components/customCompetitions.js';

const FIELDS = [
  { k: 'full_name', label: '🏛️ 全称' },
  { k: 'alt_name', label: '🏷️ 简称 / 别名' },
  { k: 'timing', label: '举办或往年时间参考' },
  { k: 'fee', label: '💰 费用' },
  { k: 'form', label: '👥 参赛形式' },
  { k: 'format', label: '🗂️ 赛制', wide: true },
  { k: 'work_type', label: '🧩 参赛类别', wide: true },
  { k: 'education_label', label: '在读层次与组别' },
  { k: 'requirements', label: '📋 参赛要求', wide: true },
  { k: 'side_events', label: '🚩 其他赛道', wide: true },
];

export default function competitionDetail(ctx) {
  if (ctx.params.id.startsWith('public-')) return publishedCompetitionPage(ctx.params.id);
  if (ctx.params.id.startsWith('custom-')) return privateCompetitionPage(ctx.params.id);
  const c = byId(ctx.params.id);

  if (!c) {
    return {
      title: '竞赛不存在',
      html: `<div class="page">
        <div class="empty">
          <div class="empty-icon">?</div>
          <h3>没有这个竞赛</h3>
          <p>可能是链接里的编号不对。回到竞赛面板重新挑一个。</p>
          <p style="margin-top:14px"><a class="btn btn-primary" href="#/competitions">回到竞赛面板</a></p>
        </div>
      </div>`,
    };
  }

  const fields = FIELDS.map((f) => {
    const v = f.k === 'education_label'
      ? (c.education_label || '在读层次要求待核实') + ' · 以本届对应组别通知为准'
      : String(c[f.k] || '').trim();
    return `<div class="detail-field${f.wide ? ' wide' : ''}">
      <div class="k">${f.label}</div>
      <div class="v${v ? '' : ' muted'}">${v ? esc(v) : '待补'}</div>
    </div>`;
  }).join('');

  const url = String(c.url || '').trim();

  return {
    title: c.name,
    html: `<div class="page">
  <button class="detail-back" id="back" type="button">← 返回</button>

  <div class="detail-head">
    <h1>${esc(c.name)}</h1>
    <div class="sub">
      ${c.alt_name ? `<span class="chip chip-brand">🏷️ ${esc(c.alt_name)}</span> ` : ''}
      <span class="chip">${esc(registrationLabel(c))}</span>
      ${url ? `<a class="chip" href="${esc(url)}" target="_blank" rel="noopener noreferrer">🌐 官网 ↗</a>` : ''}
    </div>
  </div>

  ${registrationInfo(c, esc)}
  <div class="detail-fields">${fields}</div>

  <div style="display:flex;gap:10px;margin-top:22px;flex-wrap:wrap">
    <button class="btn btn-primary" id="plan" type="button">🗓️ 开始规划</button>
    ${url ? `<a class="btn btn-ghost" href="${esc(url)}" target="_blank" rel="noopener noreferrer">🌐 打开官网</a>` : ''}
  </div>
</div>`,

    after(root) {
      root.querySelector('#back').addEventListener('click', () => {
        if (history.length > 1) history.back();
        else go('/competitions');
      });

      root.querySelector('#plan').addEventListener('click', () => {
        if (!store.isLoggedIn) {
          toast('先登录再生成规划');
          go('/login', { next: '#/competitions/' + c.id });
          return;
        }
        go('/plans/' + c.id, { name: c.name });
      });
    },
  };
}
