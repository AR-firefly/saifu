/**
 * pages/settings.js — P9 系统设置
 *
 * 设置中心：账号（登录态 / 退出）+ 画像入口（跳转 P3 编辑）+ 关于信息。
 * 画像的编辑与保存统一走「填写画像」页（P3），这里只做入口与账号管理，避免和 P3 重复。
 */

import { store } from '../store.js';
import { toast } from '../components/toast.js';
import { loadMessages, readMessages } from './messages.js';

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (m) =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));

export default function settings() {
  const loggedIn = store.isLoggedIn;
  const user = store.user || {};
  const p = store.profile || {};
  const hasProfile = !!(String(p.school || '').trim() || String(p.major || '').trim() || p.grade);
  const skills = p.skills || [];

  return {
    title: '系统设置',
    nav: 'settings',
    html: `<div class="page">
  <div class="page-head">
    <h1>⚙️ 系统设置</h1>
    <p>管理账号、画像和消息。</p>
  </div>

  <div class="settings-list">
    <section class="setting-card">
      <div class="setting-icon">👤</div>
      <div class="setting-body">
        <h2>账号</h2>
        ${loggedIn
          ? `<p>当前登录：<b>${esc(user.username || '已登录')}</b></p>`
          : `<p>当前未登录。</p>`}
      </div>
      <div class="setting-action">
        ${loggedIn
          ? `<button class="btn btn-outline btn-sm" id="logoutBtn" type="button">退出登录</button>`
          : `<a class="btn btn-primary btn-sm" href="#/login">去登录 / 注册</a>`}
      </div>
    </section>

    <section class="setting-card">
      <div class="setting-icon">🎯</div>
      <div class="setting-body">
        <h2>参赛画像</h2>
        ${hasProfile
          ? `<p>${[p.school, p.major, p.education_level, p.grade, p.time_commitment].filter(Boolean).map(esc).join(' · ')}${skills.length ? ' · 技能 ' + skills.length + ' 项' : ''}</p>`
          : `<p>还没有填写画像，先完善一下吧。</p>`}
      </div>
      <div class="setting-action">
        <a class="btn btn-primary btn-sm" href="#/profile">${hasProfile ? '编辑画像' : '去填写画像'}</a>
      </div>
    </section>

    <section class="setting-card">
      <div class="setting-icon">🔔</div>
      <div class="setting-body">
        <h2>消息中心 <small class="chip" id="unreadMessages" hidden></small></h2>
        <p>查看竞赛审核反馈、新增竞赛和系统公告。</p>
      </div>
      <div class="setting-action">
        <a class="btn btn-primary btn-sm" href="#/settings/messages">查看消息</a>
      </div>
    </section>

    <section class="setting-card">
      <div class="setting-icon">📌</div>
      <div class="setting-body">
        <h2>关于赛赋</h2>
        <p>AI 驱动的大学生竞赛服务平台 · 前端架构版 0.1</p>
      </div>
    </section>
  </div>
</div>`,

    after(root) {
      const badge = root.querySelector('#unreadMessages');
      loadMessages().then(response => {
        if (!badge.isConnected || !response.ok) return;
        const count = response.data.items.filter(item => !readMessages().has(item.id)).length;
        badge.hidden = !count;
        badge.textContent = `${count} 条未读`;
      });
      root.querySelector('#logoutBtn')?.addEventListener('click', () => {
        store.signOut();
        toast('已退出登录');
        location.hash = '#/';
      });
    },
  };
}
