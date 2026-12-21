/**
 * pages/matchResult.js — P4 AI 调研结果
 *
 * 传入 task_id 时轮询真实任务，展示排队/处理中/完成状态与真实结果。
 * 没有 task_id 时提示先填写画像，不再生成假分数或假结果。
 */

import { all } from '../api/competitions.js';
import { competitionCard, bindCards, esc } from '../components/competitionCard.js';
import { toast } from '../components/toast.js';
import { store } from '../store.js';
import { go } from '../router.js';
import { pollMatchTask, submitMatch } from '../api/match.js';
import { STATUS, registrationStatus } from '../components/registration.js';
import { openCompetitionPlan } from '../components/customCompetitions.js';

function sectionHTML(title, list) {
  return `<div class="match-section">
    <h2 class="match-section-title">${title} <span class="match-count">${list.length} 项</span></h2>
    <div class="comp-grid">${list.map((c) => competitionCard(c, { score: c.score, showWhy: true })).join('')}</div>
  </div>`;
}

const EMPTY_VALUE = new Set(['', '未知', '未找到', '待公布', '待查', '待确认', '无', 'None', 'null']);

function firstFilled(...values) {
  for (const value of values) {
    const text = String(value ?? '').trim();
    if (text && !EMPTY_VALUE.has(text)) return text;
  }
  return '';
}

function findLocalCompetition(item) {
  const rawId = item._kb_id ?? item.id;
  if (String(rawId).startsWith('public-')) return null;
  if (rawId !== null && rawId !== undefined && rawId !== '') {
    const byId = all().find((c) => String(c.id) === String(rawId));
    if (byId) return byId;
  }
  const name = String(item.name || '').trim();
  if (!name) return null;
  return all().find((c) => c.name === name || String(c.alt_name || '')
    .split(/[;；、,，/|]/)
    .map((alias) => alias.trim())
    .includes(name)) || null;
}

/** 把后端匹配条目的字段适配成 competitionCard 需要的卡片字段。 */
export function toResultCard(item = {}) {
  const local = findLocalCompetition(item);
  const rawScore = Number(item.score ?? item.match_score ?? 0);
  return {
    ...item,
    id: local ? local.id : (item.id ?? item._kb_id ?? ''),
    education_label: item.education_label || local?.education_label,
    alt_name: firstFilled(item.alt_name, local?.alt_name),
    score: Number.isFinite(rawScore) ? Math.max(0, Math.min(100, Math.round(rawScore))) : 0,
    timing: firstFilled(item.timing, local?.timing),
    fee: firstFilled(item.fee, item.fee_amount, local?.fee) || '费用待确认',
    form: firstFilled(item.form, item.registration_form, item.participation_type, local?.form) || '形式待确认',
  };
}

function profileSummaryText(profile = {}) {
  const p = profile || {};
  const parts = [p.school, p.major, p.education_level, p.grade, p.time_commitment]
    .map((value) => String(value || '').trim()).filter(Boolean);
  const skills = Array.isArray(p.skills) ? p.skills : (p.skills ? [p.skills] : []);
  if (skills.length) parts.push('技能：' + skills.join('、'));
  const goals = Array.isArray(p.goals) ? p.goals : (p.goals ? [p.goals] : []);
  if (goals.length) parts.push('目标：' + goals.join('、'));
  return parts.join(' · ');
}

let activeSubscription;

export function stopMatchView() {
  activeSubscription?.abort();
  activeSubscription = null;
}

export default function matchResult(ctx = {}) {
  const taskId = String(ctx.query?.task_id || '').trim();
  const profile = store.profile || {};

  if (!taskId) {
    return {
      title: 'AI 调研结果',
      nav: 'match',
      html: `<div class="page">
  <div class="page-head">
    <h1>🎯 AI 调研结果</h1>
  </div>
  <div class="empty">
    <div class="empty-icon">📝</div>
    <h3>还没有调研任务</h3>
    <p>先填写画像，提交后这里会显示对应的调研结果。</p>
    <p style="margin-top:14px"><a class="btn btn-primary" href="#/matches">查看我的匹配</a></p>
  </div>
</div>`,
    };
  }

  return {
    title: 'AI 调研结果',
    nav: 'match',
    html: `<div class="page">
  <div class="page-head">
    <h2>${ctx.embedded ? '最近匹配进度与结果' : '🎯 AI 调研结果'}</h2>
    <p id="matchProfileSummary"></p>
    ${ctx.embedded ? '' : '<a href="#/matches">查看全部匹配记录</a>'}
  </div>

  <div class="match-loading" id="matchLoading">
    <div class="spinner"></div>
    <p id="matchStatus">任务已提交，正在等待调研结果…</p>
    <ol class="match-progress" id="matchTimeline" role="log" aria-label="调研进度" aria-live="polite" aria-relevant="additions" tabindex="0" hidden></ol>
    <button class="btn btn-ghost" id="backgroundMatch" type="button" ${ctx.embedded ? 'hidden' : ''}>后台继续</button>
  </div>

  <div class="match-error" id="matchError" hidden>
    <div class="empty">
      <div class="empty-icon">⚠️</div>
      <h3>调研出错了</h3>
      <p id="matchErrorText">可能是网络或服务暂时不可用，重试一次试试。</p>
      <button class="btn btn-primary" id="retryBtn" type="button">重新调研</button>
    </div>
  </div>

  <div class="match-result" id="matchResult" hidden></div>
</div>`,

    after(root) {
      activeSubscription?.abort();
      const loading = root.querySelector('#matchLoading');
      const status = root.querySelector('#matchStatus');
      const errorBox = root.querySelector('#matchError');
      const resultBox = root.querySelector('#matchResult');
      const retryBtn = root.querySelector('#retryBtn');
      const timeline = root.querySelector('#matchTimeline');
      const profileSummary = root.querySelector('#matchProfileSummary');
      let snapshot = profile;
      let stageCount = 0;
      profileSummary.textContent = profileSummaryText(snapshot);
      root.querySelector('#backgroundMatch').addEventListener('click', () => {
        toast('调研会在后台继续，可从「我的匹配」返回');
        go('/matches');
      });

      function showProgress(task) {
        if (task.profile) {
          snapshot = task.profile;
          profileSummary.textContent = profileSummaryText(snapshot);
        }
        if (task.status !== 'queued' && task.status !== 'processing') return;
        const stages = task.progress || [];
        if (stages.length <= stageCount) return;
        const following = timeline.scrollHeight - timeline.scrollTop - timeline.clientHeight < 32;
        timeline.hidden = false;
        const additions = stages.slice(stageCount).map(({ message, sources, at }) => {
          const links = (sources || []).filter(source => /^https?:\/\//i.test(source.url));
          const list = links.length ? `<ul>${links.map(source => `<li><a href="${esc(source.url)}" target="_blank" rel="noopener noreferrer">${esc(source.title)}</a></li>`).join('')}</ul>` : '';
          const time = at ? `<time>${esc(new Date(at * 1000).toLocaleTimeString('zh-CN', { hour12: false }))}</time>` : '';
          return `<li>${time}<span>${esc(message)}</span>${list}</li>`;
        }).join('');
        timeline.insertAdjacentHTML('beforeend', additions);
        stageCount = stages.length;
        if (following) timeline.scrollTop = timeline.scrollHeight;
      }

      function clearProgress() {
        timeline.hidden = true;
        timeline.replaceChildren();
        stageCount = 0;
      }

      if (taskId) {
        let pollAbort = null;

        function setStatus(text) {
          status.textContent = text;
        }

        function showError(message) {
          loading.hidden = true;
          clearProgress();
          errorBox.hidden = false;
          resultBox.hidden = true;
          const text = root.querySelector('#matchErrorText');
          if (text) text.textContent = message || '调研失败，请重试';
          toast(message || '调研失败，请重试', 'err');
        }

        function showDone(result) {
          clearProgress();
          renderResult(result || {});
        }

        async function startPolling(id) {
          if (pollAbort) pollAbort.abort();
          pollAbort = new AbortController();
          activeSubscription = pollAbort;
          loading.hidden = false;
          errorBox.hidden = true;
          resultBox.hidden = true;
          setStatus('任务已提交，正在获取调研进度…');
          try {
            const result = await pollMatchTask(id, {
              signal: pollAbort.signal,
              onStatus(task) {
                showProgress(task);
                if (task.status === 'queued') {
                  const ahead = Number(task.queue_position) || 0;
                  setStatus(ahead > 0
                    ? `正在排队，前面还有 ${ahead} 个任务…`
                    : '已进入队列，正在等待处理…');
                } else if (task.status === 'processing') {
                  setStatus('正在匹配竞赛，通常需要几分钟。你可以离开页面，任务会继续运行。');
                }
              },
            });
            if (pollAbort.signal.aborted) return;
            showDone(result);
          } catch (err) {
            if (err?.name === 'AbortError') return;
            showError(err?.message);
          }
        }



        retryBtn.addEventListener('click', async () => {
          retryBtn.disabled = true;
          try {
            const res = await submitMatch(snapshot);
            if (!res.ok || !res.data?.task_id) {
              showError('重新提交失败：' + (res.error || '没有拿到任务编号'));
              return;
            }
            go('/match', { task_id: res.data.task_id });
          } finally {
            retryBtn.disabled = false;
          }
        });

        startPolling(taskId);
        return;
      }

      function renderResult(data = {}) {
        // 旧记录的 open 可能只有往年月份，重看时统一按核验窗口计算。
        const merged = Object.keys(STATUS).flatMap(key => data[key] || []).map(toResultCard);
        const now = Date.now();
        const hasLocal = (id) => String(id).startsWith('public-') || all().some((c) => String(c.id) === String(id));
        if (!merged.length) {
          resultBox.innerHTML = `<div class="empty">
            <div class="empty-icon">📭</div>
            <h3>暂时没有匹配结果</h3>
            <p>可以回去调整画像后再试一次。</p>
          </div>`;
        } else {
          resultBox.innerHTML = Object.entries(STATUS).map(([key, title]) => {
            const rows = merged.filter(item => registrationStatus(item, now) === key);
            return rows.length ? sectionHTML(title, rows) : '';
          }).join('');
        }
        bindCards(resultBox, {
          onDetail: (id) => {
            if (!hasLocal(id)) { toast('这条结果暂时没有详情页'); return; }
            go('/competitions/' + id);
          },
          onPlan: (id) => {
            if (!hasLocal(id)) { toast('这条结果暂时不能生成规划'); return; }
            if (!store.isLoggedIn) {
              toast('先登录再生成规划');
              go('/login', { next: '#/match?task_id=' + encodeURIComponent(taskId) });
              return;
            }
            const c = merged.find((x) => String(x.id) === String(id));
            if (String(id).startsWith('public-')) {
              const button = [...resultBox.querySelectorAll('[data-action="plan"]')].find(control => control.dataset.id === id);
              if (button && c) openCompetitionPlan(c, button);
              return;
            }
            go('/plans/' + id, c ? { name: c.name } : {});
          },
        });
        loading.hidden = true;
        errorBox.hidden = true;
        resultBox.hidden = false;
      }

    },
  };
}
