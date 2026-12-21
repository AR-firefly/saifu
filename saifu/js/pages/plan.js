/**
 * pages/plan.js — P7 我的竞赛规划
 *
 * 规划列表 + 三段式详情 + 空状态 + 导出/删除。
 * 带 competitionId 进入时调用真实规划接口；生成结果按 { process, timePlan, learning, experience } 保存。
 */

import { byId } from '../api/competitions.js';
import { esc } from '../components/competitionCard.js';
import { toast } from '../components/toast.js';
import { store } from '../store.js';
import { go } from '../router.js';
import { generatePlan } from '../api/plan.js';

import { importLocalPlans, accountItems, cloudEnabled, loadAccountPlans, needsLoad, refreshOnEntry, removeSavedPlan, savePlan } from '../api/savedPlans.js';

window.addEventListener('hashchange', refreshOnEntry);
const PLAN_SOURCE = 'api';

function cleanList(value) {
  if (!Array.isArray(value)) return [];
  return value.map((item) => String(item ?? '').trim()).filter(Boolean);
}

/** 把接口返回的规划整理成列表页保存的结构（旧本地 mock 数据没有 source，会被隐藏）。 */
export function toStoredPlan(raw, competition) {
  const p = raw || {};
  const c = competition || {};
  return {
    id: c.id,
    name: String(p.name || c.name || '这项竞赛'),
    process: cleanList(p.process),
    timePlan: String(p.timePlan || ''),
    learning: cleanList(p.learning),
    experience: String(p.experience || ''),
    source: PLAN_SOURCE,
  };
}

function localPlans() {
  return (store.plans || []).filter((p) => p && p.source === PLAN_SOURCE &&
    (!String(p.id).startsWith('custom-') || (p.owner && p.owner === store.user?.username)));
}

function detailHTML(p) {
  const process = Array.isArray(p.process) ? p.process : [];
  const learning = Array.isArray(p.learning) ? p.learning : [];
  return `<div class="plan-detail">
  <button class="detail-back" id="planBack" type="button">← 返回</button>
  <div class="plan-detail-head">
    <h2>${esc(p.name)}</h2>
    <div class="plan-actions">
      <a class="btn btn-primary btn-sm" href="#/competitions">继续规划</a>
      <button class="btn btn-ghost btn-sm" id="exportHtml" type="button">导出 HTML</button>
      <button class="btn btn-ghost btn-sm" id="removePlan" type="button">删除</button>
    </div>
  </div>
  <section class="plan-block">
    <h3>① 比赛大致流程</h3>
    <ol class="plan-steps">${process.map((s) => `<li>${esc(s)}</li>`).join('')}</ol>
  </section>
  <section class="plan-block">
    <h3>② 需准备的内容与大致时间</h3>
    <p class="plan-text">${esc(p.timePlan)}</p>
  </section>
  <section class="plan-block">
    <h3>③ 备赛学习建议 + 参赛经验</h3>
    <ul class="plan-steps">${learning.map((s) => `<li>${esc(s)}</li>`).join('')}</ul>
    <p class="plan-text plan-exp">${esc(p.experience)}</p>
  </section>
</div>`;
}

function loadingHTML(competition) {
  return `<div class="match-loading" id="planLoading">
    <div class="spinner"></div>
    <p id="planLoadingText">正在生成「${esc(competition.name)}」的备赛规划…</p>
    <p class="form-hint">AI 正在结合比赛信息和备赛素材整理规划，请稍候</p>
  </div>
  <div class="match-error" id="planError" hidden>
    <div class="empty">
      <div class="empty-icon">⚠️</div>
      <h3>规划生成失败</h3>
      <p id="planErrorText">可能是网络或服务暂时不可用，重试一次试试。</p>
      <button class="btn btn-primary" id="planRetryBtn" type="button">重试生成</button>
    </div>
  </div>`;
}

function missingHTML() {
  return `<div class="empty">
    <div class="empty-icon">?</div>
    <h3>没有找到这个竞赛</h3>
    <p>可能是链接里的编号不对。回到竞赛列表重新挑一个吧。</p>
    <p style="margin-top:14px"><a class="btn btn-primary" href="#/competitions">回到竞赛列表</a></p>
  </div>`;
}

function htmlText(value) {
  return esc(String(value ?? '')).replace(/\r?\n/g, '<br>');
}

function exportHTML(p) {
  const process = Array.isArray(p.process) ? p.process : [];
  const learning = Array.isArray(p.learning) ? p.learning : [];
  const body = [
    ['比赛大致流程', `<ol>${process.map((s) => `<li>${htmlText(s)}</li>`).join('')}</ol>`],
    ['需准备的内容与大致时间', `<p>${htmlText(p.timePlan)}</p>`],
    ['备赛学习建议 + 参赛经验', `<ul>${learning.map((s) => `<li>${htmlText(s)}</li>`).join('')}</ul><p>${htmlText(p.experience)}</p>`],
  ].map(([title, content]) => `<h2>${title}</h2><div>${content}</div>`).join('');
  return `<!DOCTYPE html><html><head><meta charset="utf-8"><title>${esc(p.name)} · 备赛规划</title>
<style>body{font-family:system-ui,-apple-system,sans-serif;max-width:720px;margin:40px auto;padding:0 20px;color:#1f2937;line-height:1.85}h1{font-size:26px}h2{font-size:17px;margin-top:30px;color:#4f5be8}div{font-size:15px}</style></head>
<body><h1>${esc(p.name)}</h1>${body}</body></html>`;
}

export default function plan(ctx = {}) {
  if (needsLoad()) return {
    title: '我的竞赛规划', nav: 'plans',
    html: '<div class="page" id="planSync">正在读取账号规划…</div>',
    async after(root) {
      const box = root.querySelector('#planSync');
      try { await loadAccountPlans(); if (box.isConnected) store.emit(); }
      catch (err) {
        if (!box.isConnected) return;
        box.textContent = err.message + ' ';
        const retry = document.createElement('button');
        retry.textContent = '重新读取';
        retry.onclick = () => store.emit();
        box.append(retry);
      }
    },
  };
  const plans = cloudEnabled() ? accountItems() : localPlans();
  const legacy = cloudEnabled() ? localPlans() : [];
  const pageToken = store.token;
  const activeId = ctx.params?.id ? String(ctx.params.id) : (plans.length ? String(plans[0].id) : '');
  const competition = activeId ? byId(activeId) : null;
  const active = activeId ? plans.find((p) => String(p.id) === activeId) : null;
  const shouldGenerate = !active && !!competition;

  const listHTML = plans.map((p) => {
    const on = String(p.id) === activeId ? ' on' : '';
    return `<button class="plan-item${on}" type="button" data-id="${esc(p.id)}">${esc(p.name)}</button>`;
  }).join('');

  let mainHTML = '';
  if (active) mainHTML = detailHTML(active);
  else if (activeId) mainHTML = competition ? loadingHTML(competition) : missingHTML();

  const hasPanel = plans.length > 0 || !!activeId;
  const body = hasPanel
    ? `<div class="plan-layout">
        <aside class="plan-side">
          <div class="plan-side-head">规划过的比赛（${plans.length}）</div>
          ${listHTML}
          <a class="btn btn-outline btn-sm plan-add" href="#/competitions">+ 新增规划</a>
        </aside>
        <div class="plan-main">${mainHTML}</div>
      </div>`
    : `<div class="empty">
        <div class="empty-icon">🗓️</div>
        <h3>还没有规划</h3>
        <p>还没有规划，去竞赛列表挑个比赛开始规划吧。</p>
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
  ${legacy.length ? '<button class="btn btn-outline" id="importPlans">导入本机旧规划（' + legacy.length + '）</button>' : ''}
  ${body}
</div>`,
    after(root) {
      root.querySelector('#importPlans')?.addEventListener('click', async () => {
        if (!confirm('导入本机旧规划到当前账号？同一赛事已有云端规划时保留云端版本。')) return;
        try {
          await importLocalPlans(legacy);
        } catch (err) { toast(err.message, 'err'); }
      });
      root.querySelectorAll('.plan-item').forEach((btn) => {
        btn.addEventListener('click', () => { location.hash = '#/plans/' + btn.dataset.id; });
      });

      if (active) {
        root.querySelector('#planBack')?.addEventListener('click', () => {
          if (history.length > 1) history.back();
          else go('/competitions');
        });
        root.querySelector('#exportHtml')?.addEventListener('click', () => {
          const w = window.open('', '_blank');
          if (w) { w.document.write(exportHTML(active)); w.document.close(); }
          else toast('浏览器拦截了新窗口，请允许弹出', 'err');
        });
        root.querySelector('#removePlan')?.addEventListener('click', async () => {
          if (!cloudEnabled()) location.hash = '#/plans';
          try { await removeSavedPlan(active.id); } catch (err) { toast(err.message, 'err'); return; }
          location.hash = '#/plans'; // 先离开带 id 的路由，避免重渲染时重新生成
          store.emit();
          toast('已删除');
        });
      }

      if (!shouldGenerate) return;

      let alive = true;
      let busy = false;
      window.addEventListener('hashchange', () => { alive = false; }, { once: true });
      const loading = root.querySelector('#planLoading');
      const errorBox = root.querySelector('#planError');
      const errorText = root.querySelector('#planErrorText');
      const retryBtn = root.querySelector('#planRetryBtn');

      function showError(message) {
        loading.hidden = true;
        errorBox.hidden = false;
        if (errorText) errorText.textContent = message || '规划生成失败，请稍后重试';
        toast(message || '规划生成失败，请稍后重试', 'err');
      }

      async function loadPlan() {
        if (busy) return;
        busy = true;
        loading.hidden = false;
        errorBox.hidden = true;
        if (retryBtn) retryBtn.disabled = true;
        try {
          const res = await generatePlan(activeId);
          if (!alive) return;
          if (!res.ok || !res.data?.plan) {
            showError(res.error || '规划生成失败，请稍后重试');
            return;
          }
          const saved = toStoredPlan(res.data.plan, competition);

          if (pageToken === store.token) await savePlan(saved);
        } catch (err) {
          if (!alive) return;
          showError(err.message || '规划生成失败，请稍后重试');
        } finally {
          busy = false;
          if (alive && retryBtn) retryBtn.disabled = false;
        }
      }

      retryBtn?.addEventListener('click', loadPlan);
      loadPlan();
    },
  };
}
