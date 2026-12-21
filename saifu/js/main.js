/**
 * main.js — 入口
 * 职责：定义路由表 → 守卫登录 → 渲染页面 → 维护导航高亮。仅此而已。
 */

import { store } from './store.js';
import { parseHash, matchRoute, buildHash, go } from './router.js';
import { renderNav, bindNav } from './components/navbar.js';

import home from './pages/home.js';
import login from './pages/login.js';
import profileForm from './pages/profileForm.js';
import matchResult, { stopMatchView } from './pages/matchResult.js';
import matchHistory, { renderMatchHistory } from './pages/matchHistory.js';
import { listMatchHistory } from './api/match.js';
import { toast } from './components/toast.js';
import competitionList from './pages/competitionList.js';
import competitionDetail from './pages/competitionDetail.js';
import { customCompetitionPage } from './components/customCompetitions.js';
import plan from './pages/plan.js';
import experience from './pages/experience.js';
import settings from './pages/settings.js';
import messages from './pages/messages.js';

const ROUTES = [
  { path: '/', page: home, nav: 'home', title: '首页' },
  { path: '/login', page: login, nav: 'login', title: '登录 / 注册' },
  { path: '/profile', page: profileForm, nav: 'profile', title: '填写画像' },
  { path: '/matches', page: matchHistory, nav: 'match', title: '我的匹配' },
  { path: '/match', page: matchResult, nav: 'match', title: 'AI 调研结果' },
  { path: '/competitions', page: competitionList, nav: 'competitions', title: '竞赛面板' },
  { path: '/competitions/new', page: customCompetitionPage, nav: 'competitions', title: '自定义竞赛' },
  { path: '/competitions/:id', page: competitionDetail, nav: 'competitions', title: '竞赛详情' },
  { path: '/plans', page: plan, nav: 'plans', auth: true, title: '我的竞赛规划' },
  { path: '/plans/:id', page: plan, nav: 'plans', auth: true, title: '竞赛规划' },
  { path: '/experience', page: experience, nav: 'experience', title: '经验模块' },
  { path: '/settings', page: settings, nav: 'settings', title: '系统设置' },
  { path: '/settings/messages', page: messages, nav: 'settings', title: '消息' },
];

const app = document.getElementById('app');
const navHost = document.getElementById('nav-host');

bindNav(navHost);
let account = store.token;
let records = [];
let historyError = '';
let historyLoaded = false;
let historyTimer;
let requestVersion = 0;
const isActive = (record) => ['queued', 'processing'].includes(record.status);

function showMatchHistory() {
  const active = records.filter(isActive).length;
  for (const badge of navHost.querySelectorAll('.nav-match-status')) {
    badge.hidden = !active;
    badge.textContent = `${active} 进行中`;
  }
  const history = app.querySelector('#matchHistory');
  if (!history || !historyLoaded) return;
  const preview = app.querySelector('#matchPreview');
  const selected = records.find(isActive) || records[0];
  if (preview && selected && preview.dataset.task !== selected.task_id) {
    const page = matchResult({query: {task_id: selected.task_id}, embedded: true});
    preview.dataset.task = selected.task_id;
    preview.innerHTML = page.html;
    page.after(preview);
  }
  if (historyError) history.textContent = historyError;
  else history.innerHTML = renderMatchHistory(records);
}

async function refreshMatchHistory() {
  clearTimeout(historyTimer);
  const version = ++requestVersion;
  const result = await listMatchHistory();
  if (version !== requestVersion) return;
  historyLoaded = true;
  historyError = result.ok ? '' : (result.error || '无法读取调研记录');
  if (result.ok) {
    const previous = new Set(records.filter(isActive).map(record => record.task_id));
    records = result.data.records || [];
    if (parseHash().path !== '/match' && records.some(record => record.status === 'done' && previous.has(record.task_id))) {
      toast('匹配已完成，可在「我的匹配」查看结果');
    }
  }
  showMatchHistory();
  if (records.some(isActive)) historyTimer = setTimeout(refreshMatchHistory, 12000);
}

store.onChange(() => {
  if (account !== store.token) {
    account = store.token;
    records = [];
    historyLoaded = false;
    historyError = '';
    refreshMatchHistory();
  }
  render();
});
window.addEventListener('saifu-match-submitted', refreshMatchHistory);

function renderNotFound(path) {
  navHost.innerHTML = renderNav('');
  document.title = '页面不存在 · 赛赋 SaiFu';
  app.innerHTML = `<div class="page">
    <div class="empty">
      <div class="empty-icon">?</div>
      <h3>没有这个页面</h3>
      <p>地址是 <code>${escapeHtml(path)}</code>，可能输错了。</p>
      <p style="margin-top:14px"><a class="btn btn-primary" href="#/">回首页</a></p>
    </div>
  </div>`;
}

function render() {
  const { path, query } = parseHash();
  const hit = matchRoute(ROUTES, path);

  if (!hit) {
    renderNotFound(path);
    return;
  }

  const { route, params } = hit;

  // 登录守卫：未登录访问受保护页面 → 去登录，并记住来路
  if (route.auth && !store.isLoggedIn) {
    go('/login', { next: buildHash(path, query) });
    return;
  }

  stopMatchView();
  const restoreMatch = path === '/match' && !query.task_id;
  const page = (restoreMatch ? matchHistory : route.page)({ params, query, path });
  const navKey = page.nav || route.nav;

  navHost.innerHTML = renderNav(navKey);
  document.title = (page.title || route.title || '') + ' · 赛赋 SaiFu';
  app.innerHTML = page.html;
  showMatchHistory();

  if (typeof page.after === 'function') {
    try {
      page.after(app);
    } catch (e) {
      console.error('[page.after]', e);
    }
  }

  window.scrollTo({ top: 0, behavior: 'instant' in window ? 'instant' : 'auto' });
}

function escapeHtml(s) {
  return String(s ?? '').replace(/[&<>"']/g, (m) =>
    ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
}

window.addEventListener('hashchange', () => {
  render();
  const {path, query} = parseHash();
  if (path === '/matches' || (path === '/match' && !query.task_id)) refreshMatchHistory();
});

// 首次进入：没有 hash 就补一个，保证地址栏可分享
if (!location.hash) location.replace('#/');
render();
refreshMatchHistory();
