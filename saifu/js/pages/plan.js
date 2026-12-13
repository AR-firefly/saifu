/**
 * pages/plan.js — P7 我的竞赛规划
 *
 * 前端架构版：规划列表 + 三段式详情 + 空状态 + 导出/删除，数据用本地 mock 生成。
 * 后端就绪后：带 competitionId 进入时调用真实规划接口；规划结构保持
 * { process, timePlan, learning, experience }（见拼合契约）。
 */

import { byId } from '../api/competitions.js';
import { esc } from '../components/competitionCard.js';
import { toast } from '../components/toast.js';
import { store } from '../store.js';

/** mock 规划生成：后端规划接口就绪后替换。输出结构见拼合契约。 */
function mockPlan(c) {
  const name = c?.name || '这项竞赛';
  const form = c?.form || '团队';
  return {
    id: c?.id,
    name,
    process: [
      '了解规则与时间节点：去官网确认本届报名时间、赛制与作品要求',
      '组队与选题：结合专业与优势，确定参赛形式与方向',
      '备赛与产出：按赛题完成作品 / 论文 / 代码，反复打磨',
      '提交与答辩：按时提交材料，准备好现场或线上答辩',
    ],
    timePlan: `从现在到报名截止约还有 1~2 个月：前 1/3 时间定题与组队，中间 1/3 集中产出，最后 1/3 打磨 + 预答辩。以「${name}」${form}形式参赛，时间通常来得及，越早启动越从容。`,
    learning: [
      '先把官方往届优秀作品 / 获奖论文过一遍，建立标准感',
      '针对薄弱技能补课：算法类看 B 站专题 + 刷题，设计类多看案例拆解',
      '找一位有经验的学长学姐或指导老师，早期做一次方向校准',
    ],
    experience: '真实参赛经验（预置样例）：尽早定题比什么都重要；答辩前把「为什么选这个题、难点在哪、怎么解决」讲成一条完整故事线，比堆技术细节更打动人。',
  };
}

function detailHTML(p) {
  return `<div class="plan-detail">
  <div class="plan-detail-head">
    <h2>${esc(p.name)}</h2>
    <div class="plan-actions">
      <button class="btn btn-ghost btn-sm" id="exportHtml" type="button">导出 HTML</button>
      <button class="btn btn-ghost btn-sm" id="removePlan" type="button">删除</button>
    </div>
  </div>
  <section class="plan-block">
    <h3>① 比赛大致流程</h3>
    <ol class="plan-steps">${p.process.map((s) => `<li>${esc(s)}</li>`).join('')}</ol>
  </section>
  <section class="plan-block">
    <h3>② 需准备的内容与大致时间</h3>
    <p class="plan-text">${esc(p.timePlan)}</p>
  </section>
  <section class="plan-block">
    <h3>③ 备赛学习建议 + 参赛经验</h3>
    <ul class="plan-steps">${p.learning.map((s) => `<li>${esc(s)}</li>`).join('')}</ul>
    <p class="plan-text plan-exp">${esc(p.experience)}</p>
  </section>
</div>`;
}

function exportHTML(p) {
  const body = [
    ['比赛大致流程', p.process.map((s, i) => `${i + 1}. ${s}`).join('<br>')],
    ['需准备的内容与大致时间', p.timePlan],
    ['备赛学习建议 + 参赛经验', p.learning.map((s) => '• ' + s).join('<br>') + '<br>' + p.experience],
  ].map(([t, c]) => `<h2>${t}</h2><div>${c}</div>`).join('');
  return `<!DOCTYPE html><html><head><meta charset="utf-8"><title>${p.name} · 备赛规划</title>
<style>body{font-family:system-ui,-apple-system,sans-serif;max-width:720px;margin:40px auto;padding:0 20px;color:#1f2937;line-height:1.85}h1{font-size:26px}h2{font-size:17px;margin-top:30px;color:#4f5be8}div{font-size:15px}</style></head>
<body><h1>${p.name}</h1>${body}</body></html>`;
}

export default function plan(ctx) {
  const plans = store.plans || [];
  const activeId = ctx.params.id || (plans.length ? String(plans[0].id) : '');

  // 带 competitionId 首次进入 → mock 生成该比赛规划
  let active = activeId ? store.getPlan(activeId) : null;
  if (activeId && !active) {
    const c = byId(activeId);
    if (c) {
      active = mockPlan(c);
      store.addPlan(active);
    }
  }

  const listHTML = plans.map((p) => {
    const on = String(p.id) === String(activeId) ? ' on' : '';
    return `<button class="plan-item${on}" type="button" data-id="${esc(p.id)}">${esc(p.name)}</button>`;
  }).join('');

  const body = plans.length
    ? `<div class="plan-layout">
        <aside class="plan-side">
          <div class="plan-side-head">规划过的比赛（${plans.length}）</div>
          ${listHTML}
          <a class="btn btn-outline btn-sm plan-add" href="#/competitions">+ 新增规划</a>
        </aside>
        <div class="plan-main">${active ? detailHTML(active) : ''}</div>
      </div>`
    : `<div class="empty">
        <div class="empty-icon">🗓️</div>
        <h3>还没有规划</h3>
        <p>去竞赛列表挑一个比赛，点「开始规划」，这里就会出现你的备赛路线。</p>
        <p style="margin-top:14px"><a class="btn btn-primary" href="#/competitions">去规划</a></p>
      </div>`;

  return {
    title: '我的竞赛规划',
    nav: 'plans',
    html: `<div class="page">
  <div class="page-head">
    <h1>🗓️ 我的竞赛规划</h1>
    <p>规划过的比赛都在这里，点左边切换查看；也可以去竞赛列表新增规划。</p>
  </div>
  ${body}
</div>`,

    after(root) {
      root.querySelectorAll('.plan-item').forEach((btn) => {
        btn.addEventListener('click', () => { location.hash = '#/plans/' + btn.dataset.id; });
      });

      if (active) {
        root.querySelector('#exportHtml')?.addEventListener('click', () => {
          const w = window.open('', '_blank');
          if (w) { w.document.write(exportHTML(active)); w.document.close(); }
          else toast('浏览器拦截了新窗口，请允许弹出', 'err');
        });
        root.querySelector('#removePlan')?.addEventListener('click', () => {
          location.hash = '#/plans'; // 先跳无 id 列表，避免重渲染时被重新 mock 生成
          store.removePlan(active.id);
          toast('已删除');
        });
      }
    },
  };
}
