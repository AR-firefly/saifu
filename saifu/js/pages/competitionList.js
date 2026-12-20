/**
 * pages/competitionList.js — P5 竞赛列表 / 面板搜索
 *
 * 需求（xlsx 第 27–32 行）：
 *   · 顶部搜索框，placeholder「输入竞赛名称，如：蓝桥杯 / 数模 / 挑战杯」
 *   · 卡片：竞赛名、简称、举办时间、费用、参赛形式、标签
 *   · 点卡片 → 竞赛详情；点「规划」→ 生成规划并跳「我的竞赛规划」
 *   · 搜索：实时模糊过滤（名称/简称/别名），无匹配 →「没找到，换个关键词试试」
 */

import { all, search, count, coverage } from '../api/competitions.js';
import { competitionCard, bindCards, esc } from '../components/competitionCard.js';
import { toast } from '../components/toast.js';
import { store } from '../store.js';
import { go } from '../router.js';
import { bindPrivateCompetitions, loadPublishedCompetitions, openCompetitionPlan, privateCompetitionSection } from '../components/customCompetitions.js';

let kw = '';

function gridHTML(list) {
  return list.map((c, i) => competitionCard(c, { index: i })).join('');
}

function countText(n, total) {
  return n === total
    ? `📚 共 <b>${total}</b> 项竞赛`
    : `🔍 找到 <b>${n}</b> 项 / 共 ${total} 项`;
}

function dataNote() {
  const cv = coverage();
  if (cv.feePct >= 50 && cv.formPct >= 50) return '';
  return `<div class="data-note">
    <b>ℹ️ 数据完整度</b>名称 · 举办时间 · 赛制 100%，费用 ${cv.feePct}%（${cv.fee}/${cv.total}）、
    参赛形式 ${cv.formPct}%（${cv.form}/${cv.total}）、简称 ${Math.round((cv.alt_name / cv.total) * 100)}%。
    卡片上这几项空白不是 bug，是知识库还没补全。
  </div>`;
}

export default function competitionList(ctx) {
  kw = String(ctx.query.q || '');
  const total = count();
  const list = kw ? search(kw) : all();

  return {
    title: '竞赛面板',
    html: `<div class="page">
  <div class="page-head">
    <div class="competition-heading">
      <h1>🏆 竞赛面板</h1>
      <a class="btn btn-primary" href="#/competitions/new">＋ 自定义竞赛</a>
    </div>
    <p>共 ${total} 项 A 类竞赛知识库。按竞赛名、简称或别名搜索；点卡片看全部字段，点「开始规划」直接让它给出备赛路线。</p>
  </div>

  ${dataNote()}

  <div class="toolbar">
    <div class="search-box">
      <svg class="search-icon" viewBox="0 0 16 16" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
        <circle cx="7" cy="7" r="4.6" stroke="currentColor" stroke-width="1.4"/>
        <path d="M10.5 10.5L14 14" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/>
      </svg>
      <input class="input" id="kw" type="search" autocomplete="off"
             placeholder="输入竞赛名称，如：蓝桥杯 / 数模 / 挑战杯" value="${esc(kw)}">
      <button class="search-clear${kw ? ' show' : ''}" id="kwClear" type="button" aria-label="清空">×</button>
    </div>
    <div class="toolbar-count" id="kwCount">${countText(list.length, total)}</div>
  </div>

  ${privateCompetitionSection}
  <div class="competition-search-empty" id="competitionSearchEmpty"${list.length ? ' hidden' : ''}>
    <p><strong>公共竞赛库里没找到。</strong> 可以把这项比赛添加为私有竞赛，或提交管理员核验。</p>
    <button class="btn btn-primary" type="button" data-add-competition data-prefill-search>补充这项竞赛</button>
  </div>
  <div class="comp-grid" id="grid">${gridHTML(list)}</div>
</div>`,

    after(root) {
      const input = root.querySelector('#kw');
      const clear = root.querySelector('#kwClear');
      const grid = root.querySelector('#grid');
      const cnt = root.querySelector('#kwCount');
      const empty = root.querySelector('#competitionSearchEmpty');
      let published = [];
      bindPrivateCompetitions(root, input);
      empty.querySelector('[data-prefill-search]').addEventListener('click', () => go('/competitions/new', {q: input.value.trim()}));

      const refresh = () => {
        const q = input.value.trim();
        kw = q;
        const words = q.toLowerCase().split(/\s+/).filter(Boolean);
        const visiblePublic = published.filter(item => words.every(word => `${item.name} ${item.organizer || ''}`.toLowerCase().includes(word)));
        const next = [...visiblePublic, ...(q ? search(q) : all())];
        grid.innerHTML = gridHTML(next);
        cnt.innerHTML = countText(next.length, total + published.length);
        empty.hidden = next.length > 0;
        clear.classList.toggle('show', q.length > 0);
      };

      loadPublishedCompetitions().then(response => {
        if (!grid.isConnected || !response.ok) return;
        published = response.data.items;
        refresh();
      });

      input.addEventListener('input', refresh);
      input.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') { input.value = ''; input.dispatchEvent(new Event('input')); }
      });
      clear.addEventListener('click', () => {
        input.value = '';
        input.dispatchEvent(new Event('input'));
        input.focus();
      });

      bindCards(grid, {
        onDetail: (id) => go('/competitions/' + id),
        onPlan: (id) => {
          const publicItem = published.find(item => item.id === id);
          if (publicItem) {
            const button = [...grid.querySelectorAll('[data-action="plan"]')].find(item => item.dataset.id === id);
            if (button) openCompetitionPlan(publicItem, button);
            return;
          }
          if (!store.isLoggedIn) {
            toast('先登录再生成规划');
            go('/login', { next: '#/competitions/' + id });
            return;
          }
          const c = list.find((x) => String(x.id) === String(id));
          go('/plans/' + id, c ? { name: c.name } : {});
        },
      });

      // 首次进入就把焦点放到搜索框，少一次点击
      if (!kw) input.focus({ preventScroll: true });
    },
  };
}
