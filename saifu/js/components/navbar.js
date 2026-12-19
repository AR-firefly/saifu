/** navbar.js — 顶部导航（logo · 首页 · 填写画像 · 竞赛面板 · 我的竞赛规划 · 系统设置 · 登录/注册）
 *  桌面端横向胶囊；移动端（≤720px）收进汉堡菜单，点开下拉列出全部项。 */

import { store } from '../store.js';

const ITEMS = [
  { key: 'home', label: '首页', href: '#/' },
  { key: 'profile', label: '填写画像', href: '#/profile' },
  { key: 'match', label: '我的匹配', href: '#/matches' },
  { key: 'competitions', label: '竞赛面板', href: '#/competitions' },
  { key: 'plans', label: '我的竞赛规划', href: '#/plans' },
  { key: 'settings', label: '系统设置', href: '#/settings' },
];

export function renderNav(activeKey) {
  const links = ITEMS.map((it) => {
    const on = it.key === activeKey ? ' on' : '';
    const status = it.key === 'match' ? '<small class="nav-match-status" hidden></small>' : '';
    return `<a class="nav-link${on}" href="${it.href}">${it.label}${status}</a>`;
  }).join('');

  // 桌面端右侧：登录/注册 或 用户名+退出
  const right = store.isLoggedIn
    ? `<div class="nav-user">
         <span class="who">${esc(store.user?.username || '已登录')}</span>
         <button class="nav-logout" type="button" data-action="logout">退出</button>
       </div>`
    : `<a class="nav-link nav-login${activeKey === 'login' ? ' on' : ''}" href="#/login">登录 / 注册</a>`;

  // 移动端汉堡菜单里的账号区
  const menuAuth = store.isLoggedIn
    ? `<div class="nav-menu-auth">
         <span class="who">${esc(store.user?.username || '已登录')}</span>
         <button class="nav-logout" type="button" data-action="logout">退出登录</button>
       </div>`
    : `<a class="nav-menu-login" href="#/login">登录 / 注册</a>`;

  return `<nav class="nav">
  <div class="nav-inner">
    <a class="nav-brand" href="#/">
      <img src="logo/ScreenShot_2026-05-20_001400_372.png" alt="赛赋" onerror="this.style.display='none'">
      <span>赛赋 SaiFu</span>
    </a>
    <div class="nav-links">${links}</div>
    ${right}
    <button class="nav-burger" type="button" data-action="menu" aria-label="菜单" aria-expanded="false">
      <span></span><span></span><span></span>
    </button>
  </div>
  <div class="nav-menu">
    ${links}
    ${menuAuth}
  </div>
</nav>`;
}

export function bindNav(root) {
  root.addEventListener('click', (e) => {
    const logout = e.target.closest('[data-action="logout"]');
    if (logout) {
      e.preventDefault();
      store.signOut();
      location.hash = '#/';
      return;
    }

    const burger = e.target.closest('[data-action="menu"]');
    if (burger) {
      const menu = root.querySelector('.nav-menu');
      const open = menu.classList.toggle('open');
      burger.classList.toggle('open', open);
      burger.setAttribute('aria-expanded', open ? 'true' : 'false');
      return;
    }

    // 点击菜单里的链接后关闭菜单（切页时导航会重渲染，这里兜底“点当前页”的情况）
    if (e.target.closest('.nav-menu .nav-link, .nav-menu-login')) {
      root.querySelector('.nav-menu')?.classList.remove('open');
      const b = root.querySelector('.nav-burger');
      b?.classList.remove('open');
      b?.setAttribute('aria-expanded', 'false');
    }
  });
}

function esc(s) {
  return String(s).replace(/[&<>"']/g, (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
}
