/** navbar.js — 顶部 7 项导航（logo · 首页 · 填写画像 · 竞赛面板 · 我的竞赛规划 · 系统设置 · 登录/注册） */

import { store } from '../store.js';

const ITEMS = [
  { key: 'home', label: '首页', href: '#/' },
  { key: 'profile', label: '填写画像', href: '#/profile' },
  { key: 'competitions', label: '竞赛面板', href: '#/competitions' },
  { key: 'plans', label: '我的竞赛规划', href: '#/plans' },
  { key: 'settings', label: '系统设置', href: '#/settings' },
];

export function renderNav(activeKey) {
  const links = ITEMS.map((it) => {
    const on = it.key === activeKey ? ' on' : '';
    return `<a class="nav-link${on}" href="${it.href}">${it.label}</a>`;
  }).join('');

  const right = store.isLoggedIn
    ? `<div class="nav-user">
         <span class="who">${esc(store.user?.username || '已登录')}</span>
         <button class="nav-logout" type="button" data-action="logout">退出</button>
       </div>`
    : `<a class="nav-link${activeKey === 'login' ? ' on' : ''}" href="#/login">登录 / 注册</a>`;

  return `<nav class="nav">
  <div class="nav-inner">
    <a class="nav-brand" href="#/">
      <img src="logo/ScreenShot_2026-05-20_001400_372.png" alt="赛赋" onerror="this.style.display='none'">
      <span>赛赋 SaiFu</span>
    </a>
    <div class="nav-links">${links}</div>
    ${right}
  </div>
</nav>`;
}

export function bindNav(root) {
  root.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-action="logout"]');
    if (!btn) return;
    e.preventDefault();
    store.signOut();
    location.hash = '#/';
  });
}

function esc(s) {
  return String(s).replace(/[&<>"']/g, (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
}
