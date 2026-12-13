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
import matchResult from './pages/matchResult.js';
import competitionList from './pages/competitionList.js';
import competitionDetail from './pages/competitionDetail.js';
import plan from './pages/plan.js';
import experience from './pages/experience.js';
import settings from './pages/settings.js';

const ROUTES = [
  { path: '/', page: home, nav: 'home', title: '首页' },
  { path: '/login', page: login, nav: 'login', title: '登录 / 注册' },
  { path: '/profile', page: profileForm, nav: 'profile', auth: true, title: '填写画像' },
  { path: '/match', page: matchResult, nav: 'match', auth: true, title: 'AI 调研结果' },
  { path: '/competitions', page: competitionList, nav: 'competitions', title: '竞赛面板' },
  { path: '/competitions/:id', page: competitionDetail, nav: 'competitions', title: '竞赛详情' },
  { path: '/plans', page: plan, nav: 'plans', auth: true, title: '我的竞赛规划' },
  { path: '/plans/:id', page: plan, nav: 'plans', auth: true, title: '竞赛规划' },
  { path: '/experience', page: experience, nav: 'experience', title: '经验模块' },
  { path: '/settings', page: settings, nav: 'settings', auth: true, title: '系统设置' },
];

const app = document.getElementById('app');
const navHost = document.getElementById('nav-host');

bindNav(navHost);
store.onChange(() => render());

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

  const page = route.page({ params, query, path });
  const navKey = page.nav || route.nav;

  navHost.innerHTML = renderNav(navKey);
  document.title = (page.title || route.title || '') + ' · 赛赋 SaiFu';
  app.innerHTML = page.html;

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

window.addEventListener('hashchange', render);

// 首次进入：没有 hash 就补一个，保证地址栏可分享
if (!location.hash) location.replace('#/');
render();
