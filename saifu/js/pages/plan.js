/**
 * pages/plan.js — P7 我的竞赛规划
 *
 * 规划列表 + 三段式详情 + 空状态 + 导出/删除。
 * 新规划用首屏摘要、流程、纵向时间轴、学习路径展示；旧记录继续走旧字段兜底。
 */

import { byId } from '../api/competitions.js';
import { esc } from '../components/competitionCard.js';
import { toast } from '../components/toast.js';
import { store } from '../store.js';
import { get } from '../api/client.js';
import { go } from '../router.js';
import { generatePlan } from '../api/plan.js';
import { WINDOWS } from '../data/registration.js';
import { registrationInfo } from '../components/registration.js';

import { importLocalPlans, accountItems, cloudEnabled, loadAccountPlans, needsLoad, refreshOnEntry, removeSavedPlan, savePlan } from '../api/savedPlans.js';

window.addEventListener('hashchange', refreshOnEntry);
const PLAN_SOURCE = 'api';

function text(value) {
  return String(value ?? '').trim();
}

function cleanList(value) {
  if (!Array.isArray(value)) return [];
  return value.map((item) => text(item)).filter(Boolean);
}

function positiveNumber(value) {
  if (value === null || value === undefined || value === '') return null;
  const number = Number(value);
  return Number.isFinite(number) && number > 0 ? Math.round(number * 100) / 100 : null;
}

function formatHours(value) {
  const number = Number(value);
  if (!Number.isFinite(number)) return '';
  return Number.isInteger(number) ? String(number) : String(Math.round(number * 100) / 100);
}

function isoDay(value) {
  const match = /^(\d{4}-\d{2}-\d{2})/.exec(text(value));
  if (!match) return '';
  return Number.isFinite(Date.parse(match[1] + 'T00:00:00Z')) ? match[1] : '';
}

function isHttpUrl(value) {
  return /^https?:\/\//i.test(text(value));
}

function cleanFlow(value) {
  if (!value || typeof value !== 'object' || !Array.isArray(value.steps)) return null;
  const steps = value.steps.map((step, index) => ({
    title: text(step?.title) || `步骤 ${index + 1}`,
    action: text(step?.action),
    deliverable: text(step?.deliverable),
  })).filter((step) => step.action && step.deliverable);
  if (!steps.length) return null;
  return {
    type: value.type === 'official' ? 'official' : 'reference',
    deliverable: text(value.deliverable),
    sourceTitle: text(value.sourceTitle),
    sourceUrl: isHttpUrl(value.sourceUrl) ? text(value.sourceUrl) : '',
    verifiedAt: isoDay(value.verifiedAt),
    note: text(value.note),
    steps,
  };
}

function cleanLearningPath(value) {
  if (!Array.isArray(value)) return [];
  return value.map((step) => ({
    stage: text(step?.stage),
    title: text(step?.title),
    learn: text(step?.learn),
    practice: text(step?.practice),
    output: text(step?.output),
    resources: cleanList(step?.resources),
  })).filter((step) => step.learn && step.practice && step.output);
}

function cleanExperienceTips(value) {
  if (!Array.isArray(value)) return [];
  return value.map((item) => ({ stage: text(item?.stage), tip: text(item?.tip) }))
    .filter((item) => item.stage && item.tip);
}

function cleanWeeklyPlan(value) {
  if (!Array.isArray(value)) return [];
  return value.map((week, index) => {
    const tasks = (Array.isArray(week?.tasks) ? week.tasks : []).map((task) => {
      const name = text(task?.task);
      const outcome = text(task?.outcome);
      const hours = positiveNumber(task?.hours);
      return name && outcome && hours ? { task: name, hours, outcome } : null;
    }).filter(Boolean);
    if (!tasks.length) return null;
    const sum = Math.round(tasks.reduce((total, task) => total + task.hours, 0) * 100) / 100;
    return {
      week: Number.isFinite(Number(week?.week)) ? Number(week.week) : index + 1,
      focus: text(week?.focus),
      tasks,
      totalHours: sum,
    };
  }).filter(Boolean);
}

function cleanTimeFit(value) {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return null;
  const tasks = Array.isArray(value.priorityTasks) ? value.priorityTasks.map((task) => ({
    week: task?.week,
    task: text(task?.task),
    outcome: text(task?.outcome),
  })).filter((task) => task.task) : [];
  return { ...value, priorityTasks: tasks };
}

/** 把接口返回的规划整理成列表页保存的结构（旧本地 mock 数据没有 source，会被隐藏）。 */
export function toStoredPlan(raw, competition) {
  const p = raw || {};
  const c = competition || {};
  const weeklyBudget = positiveNumber(p.weeklyBudget);
  return {
    id: c.id,
    name: text(p.name) || c.name || '这项竞赛',
    process: cleanList(p.process),
    timePlan: text(p.timePlan),
    learning: cleanList(p.learning),
    experience: text(p.experience),
    weeklyPlan: cleanWeeklyPlan(p.weeklyPlan),
    weeklyBudget,
    weeklyBudgetNote: text(p.weeklyBudgetNote),
    startDate: isoDay(p.startDate),
    updatedAt: isoDay(p.updatedAt) || isoDay(p.startDate),
    flow: cleanFlow(p.flow),
    learningPath: cleanLearningPath(p.learningPath),
    experienceTips: cleanExperienceTips(p.experienceTips),
    timeFit: cleanTimeFit(p.timeFit),
    source: PLAN_SOURCE,
  };
}

function localPlans() {
  return (store.plans || []).filter((p) => p && p.source === PLAN_SOURCE &&
    (!String(p.id).startsWith('custom-') || (p.owner && p.owner === store.user?.username)));
}

function currentBeijingDay() {
  return new Date(Date.now() + 8 * 3600000).toISOString().slice(0, 10);
}

function dayValue(value) {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(isoDay(value));
  if (!match) return NaN;
  return Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
}

/** 第 1 周从起算日当天算，7 天为一周。 */
function weekState(p) {
  const weeks = Array.isArray(p.weeklyPlan) ? p.weeklyPlan : [];
  if (!weeks.length || !p.startDate) return { index: -1, ended: false };
  const diff = Math.floor((dayValue(currentBeijingDay()) - dayValue(p.startDate)) / 86400000);
  if (!Number.isFinite(diff)) return { index: -1, ended: false };
  if (diff < 0) return { index: 0, ended: false };
  if (diff >= weeks.length * 7) return { index: weeks.length, ended: true };
  return { index: Math.floor(diff / 7), ended: false };
}

function fitHeadline(fit) {
  if (!fit || fit.status === 'unknown') return '备赛日期待核实，先按相对周次安排';
  if (fit.status === 'no_budget') return '未填每周可投入时间，先按任务用时安排';
  if (fit.status === 'tight') return `时间偏紧，约差 ${formatHours(fit.shortfallHours)} 小时`;
  return '按已核验日期估算：时间够用';
}

function registrationWindow(competition) {
  if (!competition) return null;
  return WINDOWS[competition._kb_id ?? competition.id] || competition.registration || null;
}

function asTimestamp(value) {
  if (!value) return NaN;
  const raw = text(value);
  return Date.parse(raw.length === 10 ? raw + 'T00:00:00+08:00' : raw);
}

function displayDateTime(value) {
  if (!value) return '尚未核验';
  const raw = text(value);
  return raw.slice(0, raw[16] === ':' ? 19 : 16).replace('T', ' ');
}

/** 报名只由已核验的报名窗口判断；它绝不拿来当备赛截止日。 */
function registrationOutcome(competition) {
  const w = registrationWindow(competition);
  if (!w) return { tone: 'pending', text: '报名时间待确认' };
  const hasNotice = isHttpUrl(w.notice_url);
  const end = asTimestamp(w.end);
  if (!hasNotice || !w.verified_at || !Number.isFinite(end)) {
    return { tone: 'pending', text: '报名时间待确认' };
  }
  const endWithDay = end + (text(w.end).length === 10 ? 86400000 : 0);
  const start = asTimestamp(w.start);
  const now = Date.now();
  if (Number.isFinite(start) && now < start) {
    return { tone: 'upcoming', text: `报名将于 ${displayDateTime(w.start)} 开放` };
  }
  if (now < endWithDay) {
    return { tone: 'open', text: `可报名至 ${displayDateTime(w.end)}` };
  }
  return {
    tone: 'closed',
    text: `已截止（${displayDateTime(w.end)}）；新一届以官网通知为准`,
  };
}

function richPlan(p) {
  return Boolean(p.flow && p.learningPath && p.learningPath.length && p.timeFit);
}

function finalDeliverable(p) {
  const flow = p.flow || {};
  if (flow.deliverable) return flow.deliverable;
  return flow.steps && flow.steps.length ? flow.steps[flow.steps.length - 1].deliverable : '';
}

function overviewHTML(p, competition) {
  const state = weekState(p);
  const weeks = Array.isArray(p.weeklyPlan) ? p.weeklyPlan : [];
  const reg = registrationOutcome(competition);
  let weekBlock = '<p class="plan-q-sub">更新规划后会生成可执行的周任务。</p>';
  let weekLabel = '这周先做什么';
  if (weeks.length) {
    const index = state.index >= 0 ? state.index : 0;
    if (state.ended) {
      weekLabel = '这周先做什么';
      weekBlock = `<p class="plan-q-answer">计划期已过</p>
        <p class="plan-q-sub">点“更新规划”按今天重新排。</p>`;
    } else {
      const week = weeks[Math.min(index, weeks.length - 1)];
      const task = week.tasks?.[0];
      if (task) {
        weekLabel = index === 0 ? '这周先做什么' : `这周先做什么（第 ${week.week} 周）`;
        weekBlock = `<p class="plan-q-answer">${esc(task.task)}</p>
          <p class="plan-q-sub">完成后：${esc(task.outcome)}</p>`;
      }
    }
  }
  return `<section class="plan-overview" aria-label="规划三问速览">
    <div class="plan-q plan-q-deliver">
      <span class="plan-q-label">这场要交什么</span>
      <p class="plan-q-answer">${esc(finalDeliverable(p))}</p>
      <p class="plan-q-sub">按官方要求准备最终交付</p>
    </div>
    <div class="plan-q plan-q-time">
      <span class="plan-q-label">现在开始来得及吗</span>
      <p class="plan-q-answer plan-fit-headline tone-${esc(p.timeFit?.status || 'unknown')}">${esc(fitHeadline(p.timeFit))}</p>
      <p class="plan-q-sub">报名：${esc(reg.text)}</p>
    </div>
    <div class="plan-q plan-q-next">
      <span class="plan-q-label">${esc(weekLabel)}</span>
      ${weekBlock}
    </div>
  </section>`;
}

function flowHTML(p) {
  const flow = p.flow;
  if (!flow || !flow.steps?.length) return '';
  const official = flow.type === 'official';
  const source = flow.sourceUrl
    ? `<a href="${esc(flow.sourceUrl)}" target="_blank" rel="noopener noreferrer">${esc(flow.sourceTitle || '查看来源')} ↗</a>`
    : esc(flow.sourceTitle || '');
  const sourceLine = official
    ? `依据：${source}${flow.verifiedAt ? ` · 核验 <time>${esc(flow.verifiedAt)}</time>` : ''}`
    : `${source ? '官方入口：' + source : ''}${flow.sourceTitle ? ' · ' : ''}按现有赛事资料整理`;
  return `<section class="plan-block plan-flow-block" aria-labelledby="planFlowTitle">
    <div class="plan-section-head">
      <h3 id="planFlowTitle">① 比赛大致流程</h3>
      <span class="plan-pill ${official ? 'plan-pill-official' : 'plan-pill-reference'}">${official ? '官方依据' : '参考路线'}</span>
    </div>
    <ol class="plan-flow">
      ${flow.steps.map((step, index) => `<li class="plan-flow-step">
        <span class="plan-flow-index" aria-hidden="true">${index + 1}</span>
        <div class="plan-flow-body">
          <h4>${esc(step.title)}</h4>
          <p class="plan-flow-action">${esc(step.action)}</p>
          <p class="plan-flow-deliverable"><span>交付物</span>${esc(step.deliverable)}</p>
        </div>
      </li>`).join('')}
    </ol>
    <p class="plan-source">${esc(flow.note || '')}${flow.note ? ' ' : ''}${sourceLine}</p>
  </section>`;
}

function timelineHTML(p) {
  const weeks = Array.isArray(p.weeklyPlan) ? p.weeklyPlan : [];
  if (!weeks.length) return '';
  const state = weekState(p);
  const current = state.ended ? -1 : state.index;
  return `<ol class="plan-timeline">
    ${weeks.map((week, index) => {
      const deliverables = (week.tasks || []).map((task) => esc(task.outcome)).join('；');
      const isCurrent = index === current;
      const monthStart = index % 4 === 0
        ? `<li class="plan-month-marker">第 ${Math.floor(index / 4) + 1} 个月 <span>第 ${index + 1}–${Math.min(weeks.length, index + 4)} 周</span></li>`
        : '';
      return `${monthStart}<li class="plan-week${isCurrent ? ' is-current' : ''}"${isCurrent ? ' aria-current="step"' : ''}>
        <span class="plan-week-dot" aria-hidden="true"></span>
        <div class="plan-week-head">
          <span class="plan-week-num">第 ${esc(String(week.week))} 周</span>
          ${isCurrent ? '<span class="plan-week-now">本周</span>' : ''}
          <span class="plan-week-total">总工时 ${esc(formatHours(week.totalHours))} 小时</span>
        </div>
        <p class="plan-week-focus">目标：${esc(week.focus)}</p>
        <p class="plan-week-deliverable"><span>交付物</span>${deliverables || '查看本周任务'}</p>
        <details class="plan-week-detail">
          <summary>查看本周 ${week.tasks.length} 项任务明细</summary>
          <ul class="plan-week-tasks">${(week.tasks || []).map((task) => `<li>
            <div class="plan-task-name">${esc(task.task)}</div>
            <div class="plan-task-meta">预计用时 ${esc(formatHours(task.hours))} 小时 · 可检查成果：${esc(task.outcome)}</div>
          </li>`).join('')}</ul>
        </details>
      </li>`;
    }).join('')}
  </ol>`;
}

function timeSectionHTML(p, competition) {
  const fit = p.timeFit || {};
  const budget = fit.weeklyHours ?? p.weeklyBudget;
  const planned = fit.plannedHours ?? (p.weeklyPlan || []).reduce((sum, week) => sum + Number(week.totalHours || 0), 0);
  const reg = registrationOutcome(competition);
  const deadline = fit.deadline;
  const hasDeadline = deadline && deadline.date;
  const priority = Array.isArray(fit.priorityTasks) ? fit.priorityTasks : [];
  const tight = fit.status === 'tight' && priority.length > 0;
  const deadlineBlock = hasDeadline ? `<div class="plan-deadline">
    <p class="plan-evidence"><strong>${esc(deadline.label || '已核验截止时间')}</strong> · ${esc(deadline.date)}${deadline.scope ? ` · ${esc(deadline.scope)}` : ''}</p>
    <p class="plan-source">来源：${isHttpUrl(deadline.sourceUrl) ? `<a href="${esc(deadline.sourceUrl)}" target="_blank" rel="noopener noreferrer">${esc(deadline.sourceTitle || '官方通知')} ↗</a>` : esc(deadline.sourceTitle || '官方通知')} · 核验于 ${esc(deadline.verifiedAt || '未知')}</p>
  </div>` : '';
  const registerInfo = competition ? registrationInfo(competition, esc) : '';
  return `<section class="plan-block plan-time-block" aria-labelledby="planTimeTitle">
    <div class="plan-section-head">
      <h3 id="planTimeTitle">② 准备内容与时间</h3>
      <span class="plan-pill plan-pill-soft">${esc(fitHeadline(fit))}</span>
    </div>
    <div class="plan-check-row">
      <div class="plan-check plan-check-registration">
        <span class="plan-check-label">报名</span>
        <strong class="tone-${esc(reg.tone)}">${esc(reg.text)}</strong>
      </div>
      <div class="plan-check plan-check-preparation">
        <span class="plan-check-label">备赛时间</span>
        <strong class="tone-${esc(fit.status || 'unknown')}">${esc(fitHeadline(fit))}</strong>
      </div>
    </div>
    <div class="plan-base">
      <div class="plan-base-item"><span>起算日</span><strong>${esc(p.startDate || '未记录')}</strong><small>第 1 周从当天起算，共 7 天</small></div>
      <div class="plan-base-item"><span>每周可投入</span><strong>${budget == null ? '未填写' : esc(formatHours(budget)) + ' 小时'}</strong><small>${budget == null ? '按任务预计用时自行安排' : '按填写时间换算'}</small></div>
      <div class="plan-base-item"><span>计划工时</span><strong>${esc(formatHours(planned))} 小时</strong><small>按每周任务合计</small></div>
    </div>
    ${p.weeklyBudgetNote ? `<p class="plan-budget-note">${esc(p.weeklyBudgetNote)}</p>` : ''}
    <div class="plan-fit plan-fit-${esc(fit.status || 'unknown')}">
      <p>${esc(fit.message || '')}</p>
      ${deadlineBlock}
      ${tight ? `<div class="plan-priority"><strong>时间紧，先保住这些核心任务：</strong>
        <ol>${priority.slice(0, 5).map((task) => `<li><span>第 ${esc(String(task.week))} 周</span> ${esc(task.task)} <em>→ ${esc(task.outcome)}</em></li>`).join('')}</ol>
      </div>` : ''}
      ${registerInfo ? `<details class="plan-reg-details"><summary>报名资料与来源</summary>${registerInfo}</details>` : ''}
    </div>
    ${stateEndedNote(p)}
    ${timelineHTML(p)}
  </section>`;
}

function stateEndedNote(p) {
  const state = weekState(p);
  if (!state.ended) return '';
  return '<p class="plan-ended-note">计划的相对周次已经走完，点“更新规划”可按今天重新起算。</p>';
}

function learningSectionHTML(p) {
  const path = p.learningPath || [];
  const tips = p.experienceTips || [];
  const pathHTML = path.map((step) => `<li class="plan-path-step">
    <div class="plan-path-head">
      <span class="plan-path-stage">${esc(step.stage)}</span>
      <h4>${esc(step.title)}</h4>
    </div>
    <dl class="plan-path-grid">
      <div><dt>先学</dt><dd>${esc(step.learn)}</dd></div>
      <div><dt>练习</dt><dd>${esc(step.practice)}</dd></div>
      <div><dt>产出</dt><dd>${esc(step.output)}</dd></div>
    </dl>
    ${step.resources?.length ? `<details class="plan-resources"><summary>资料与检索线索</summary>
      <ul>${step.resources.map((resource) => `<li>${esc(resource)}</li>`).join('')}</ul>
    </details>` : ''}
  </li>`).join('');
  const oldLearning = p.learning?.length ? `<div class="plan-old-advice">
    <h4>更多学习建议</h4>
    <ul class="plan-steps">${p.learning.map((item) => `<li>${esc(item)}</li>`).join('')}</ul>
  </div>` : '';
  return `<section class="plan-block plan-learning-block" aria-labelledby="planLearningTitle">
    <div class="plan-section-head"><h3 id="planLearningTitle">③ 学习建议与参赛经验</h3></div>
    <p class="plan-section-lede">先补哪块、怎么练、做出什么，按这条路径走。</p>
    <ol class="plan-path">${pathHTML}</ol>
    <details class="plan-advice-details">
      <summary>参赛经验与易错提醒${tips.length ? `（${tips.length} 条）` : ''}</summary>
      ${tips.length ? `<ul class="plan-tips">${tips.map((tip) => `<li><span class="plan-tip-stage">${esc(tip.stage)}</span>${esc(tip.tip)}</li>`).join('')}</ul>` : ''}
      ${p.experience ? `<p class="plan-text plan-exp">${esc(p.experience)}</p>` : ''}
      ${oldLearning}
    </details>
  </section>`;
}

function richBodyHTML(p, competition) {
  return `${overviewHTML(p, competition)}${flowHTML(p)}${timeSectionHTML(p, competition)}${learningSectionHTML(p)}`;
}

function weeklyHTML(p) {
  const weeks = Array.isArray(p.weeklyPlan) ? p.weeklyPlan : [];
  if (!weeks.length) return '';
  const budget = positiveNumber(p.weeklyBudget);
  const budgetNote = text(p.weeklyBudgetNote) || (budget ? `每周预算 ${formatHours(budget)} 小时。` : '');
  return `<section class="plan-block plan-week-block">
    <h3>🗓️ 每周任务与可检查成果</h3>
    ${budgetNote ? `<p class="plan-budget-note">${esc(budgetNote)}</p>` : ''}
    <div class="plan-weeks">${weeks.map((week) => `<div class="plan-week">
      <div class="plan-week-head">
        <span class="plan-week-num">第 ${esc(String(week.week))} 周</span>
        ${week.focus ? `<span class="plan-week-focus">${esc(week.focus)}</span>` : ''}
        <span class="plan-week-total">本周合计 ${esc(formatHours(week.totalHours))} 小时</span>
      </div>
      <ul class="plan-week-tasks">${(week.tasks || []).map((task) => `<li>
        <div class="plan-task-name">${esc(task.task)}</div>
        <div class="plan-task-meta">预计用时 ${esc(formatHours(task.hours))} 小时 · 可检查成果：${esc(task.outcome)}</div>
      </li>`).join('')}</ul>
    </div>`).join('')}</div>
  </section>`;
}

function legacyBodyHTML(p) {
  const process = Array.isArray(p.process) ? p.process : [];
  const learning = Array.isArray(p.learning) ? p.learning : [];
  return `<p class="plan-legacy-note">这份规划较早，以下保留它当时的原有内容。</p>
    <section class="plan-block">
      <h3>① 比赛大致流程</h3>
      <ol class="plan-steps">${process.map((s) => `<li>${esc(s)}</li>`).join('')}</ol>
    </section>
    <section class="plan-block">
      <h3>② 需准备的内容与大致时间</h3>
      <p class="plan-text">${esc(p.timePlan)}</p>
    </section>
    ${weeklyHTML(p)}
    <section class="plan-block">
      <h3>③ 备赛学习建议 + 参赛经验</h3>
      <ul class="plan-steps">${learning.map((s) => `<li>${esc(s)}</li>`).join('')}</ul>
      <p class="plan-text plan-exp">${esc(p.experience)}</p>
    </section>`;
}

function detailHTML(p, competition) {
  const updated = isoDay(p.updatedAt) || isoDay(p.startDate);
  return `<div class="plan-detail">
    <div class="plan-detail-head">
      <div>
        <button class="detail-back" id="planBack" type="button">← 返回</button>
        <h2>${esc(p.name)}</h2>
        ${updated ? `<p class="plan-updated" id="planUpdated">最近更新于 ${esc(updated)}</p>` : ''}
      </div>
      <div class="plan-actions">
        <button class="btn btn-primary btn-sm" id="updatePlan" type="button">更新规划</button>
        <a class="btn btn-outline btn-sm" href="#/competitions">继续规划</a>
        <button class="btn btn-ghost btn-sm" id="exportHtml" type="button">导出 HTML</button>
        <button class="btn btn-ghost btn-sm" id="removePlan" type="button">删除</button>
      </div>
    </div>
    <p class="plan-update-error" id="planUpdateError" role="alert" hidden></p>
    ${richPlan(p) ? richBodyHTML(p, competition) : legacyBodyHTML(p)}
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

function weeklyExportHTML(p) {
  const weeks = cleanWeeklyPlan(p.weeklyPlan);
  if (!weeks.length) return '';
  const budget = positiveNumber(p.weeklyBudget);
  const budgetNote = text(p.weeklyBudgetNote) || (budget ? `每周预算 ${formatHours(budget)} 小时。` : '');
  return `<h2>每周任务与可检查成果</h2>${budgetNote ? `<p>${htmlText(budgetNote)}</p>` : ''}${weeks.map((week) => `<h3>第 ${esc(String(week.week))} 周${week.focus ? ' · ' + esc(week.focus) : ''}</h3>
<ul>${week.tasks.map((task) => `<li>${htmlText(task.task)}（预计 ${esc(formatHours(task.hours))} 小时）<br>可检查成果：${htmlText(task.outcome)}</li>`).join('')}</ul>
<p>本周合计：${esc(formatHours(week.totalHours))} 小时</p>`).join('')}`;
}

function exportRichBlocks(p) {
  const flow = p.flow;
  const fit = p.timeFit || {};
  const flowBlock = `<h2>比赛大致流程</h2><ol>${(flow.steps || []).map((step) => `<li>${htmlText(step.title)}：${htmlText(step.action)}<br>交付物：${htmlText(step.deliverable)}</li>`).join('')}</ol>
    <p>${htmlText(flow.note || '')}${flow.sourceUrl ? ` 来源：<a href="${esc(flow.sourceUrl)}">${esc(flow.sourceTitle || '查看来源')}</a>` : ''}</p>`;
  const timeBlock = `<h2>准备内容与时间</h2>
    <p>起算日：${esc(p.startDate || '未记录')}；每周可投入：${fit.weeklyHours == null ? '未填写' : esc(formatHours(fit.weeklyHours)) + ' 小时'}；计划工时：${esc(formatHours(fit.plannedHours))} 小时。</p>
    <p>${htmlText(fit.message || '')}</p>
    ${p.weeklyBudgetNote ? `<p>${htmlText(p.weeklyBudgetNote)}</p>` : ''}`;
  const pathBlock = `<h2>学习建议与参赛经验</h2>
    <ol>${(p.learningPath || []).map((step) => `<li>${htmlText(step.stage)} · ${htmlText(step.title)}<br>先学：${htmlText(step.learn)}<br>练习：${htmlText(step.practice)}<br>产出：${htmlText(step.output)}${(step.resources || []).length ? `<br>资料：${step.resources.map(htmlText).join('；')}` : ''}</li>`).join('')}</ol>
    <h3>参赛经验与易错提醒</h3><ul>${(p.experienceTips || []).map((tip) => `<li>${htmlText(tip.stage)}：${htmlText(tip.tip)}</li>`).join('')}</ul>`;
  return `${flowBlock}${timeBlock}${pathBlock}`;
}

function exportHTML(p) {
  const rich = richPlan(p);
  const body = rich ? exportRichBlocks(p) : [
    ['比赛大致流程', `<ol>${(p.process || []).map((s) => `<li>${htmlText(s)}</li>`).join('')}</ol>`],
    ['需准备的内容与大致时间', `<p>${htmlText(p.timePlan)}</p>`],
    ['备赛学习建议 + 参赛经验', `<ul>${(p.learning || []).map((s) => `<li>${htmlText(s)}</li>`).join('')}</ul><p>${htmlText(p.experience)}</p>`],
  ].map(([title, content]) => `<h2>${title}</h2><div>${content}</div>`).join('');
  const weekly = weeklyExportHTML(p);
  return `<!DOCTYPE html><html><head><meta charset="utf-8"><title>${esc(p.name)} · 备赛规划</title>
<style>body{font-family:system-ui,-apple-system,sans-serif;max-width:720px;margin:40px auto;padding:0 20px;color:#1f2937;line-height:1.85}h1{font-size:26px}h2{font-size:17px;margin-top:30px;color:#4f5be8}div{font-size:15px}</style></head>
<body><h1>${esc(p.name)}</h1>${body}${weekly}</body></html>`;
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
  if (active) mainHTML = detailHTML(active, competition);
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

        const updateBtn = root.querySelector('#updatePlan');
        const updateError = root.querySelector('#planUpdateError');
        let updating = false;
        updateBtn?.addEventListener('click', async () => {
          if (updating) return;
          const tokenAtStart = store.token;
          const routeAtStart = location.hash;
          const stillHere = () => updateBtn.isConnected && store.token === tokenAtStart && location.hash === routeAtStart;
          updating = true;
          updateBtn.disabled = true;
          updateBtn.textContent = '正在更新';
          updateBtn.setAttribute('aria-busy', 'true');
          if (updateError) { updateError.hidden = true; updateError.textContent = ''; }
          try {
            let latestProfile = store.profile || {};
            if (cloudEnabled()) {
              const profileRes = await get('/api/profile');
              if (!profileRes.ok) throw new Error(profileRes.error || '读取最新画像失败，请稍后重试');
              if (profileRes.data?.profile && typeof profileRes.data.profile === 'object') {
                latestProfile = profileRes.data.profile;
              }
            }
            if (!stillHere()) return;
            const res = await generatePlan(activeId, latestProfile);
            if (!res.ok || !res.data?.plan) throw new Error(res.error || '规划生成失败，请稍后重试');
            if (!stillHere()) return;
            const updated = toStoredPlan(res.data.plan, competition || { id: activeId, name: active.name });
            updated.owner = active.owner;
            await savePlan(updated);
            if (!stillHere()) return;
            toast('规划已更新');
          } catch (err) {
            if (!stillHere()) return;
            const message = err.message || '规划更新失败，请稍后重试';
            if (updateError) {
              updateError.textContent = message + '。当前规划未改动，可以再试一次。';
              updateError.hidden = false;
            }
            toast(message, 'err');
          } finally {
            updating = false;
            if (updateBtn.isConnected) {
              updateBtn.disabled = false;
              updateBtn.removeAttribute('aria-busy');
              updateBtn.textContent = '更新规划';
            }
          }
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
