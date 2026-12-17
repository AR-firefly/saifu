/**
 * pages/login.js — P2 登录 / 注册
 *
 * UI 先行：登录 / 注册表单已就位。账号体系（POST /api/auth/*）第 3 周接后端，
 * 现在提供「演示进入」走本地 mock 登录，方便先把画像表单等流程跑通。
 */

import { store } from '../store.js';
import { toast } from '../components/toast.js';
import { get, post } from '../api/client.js';

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (m) =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));

export default function login(ctx) {
  const next = String(ctx.query.next || '#/');

  return {
    title: '登录 / 注册',
    nav: 'login',
    html: `<div class="page">
  <div class="auth-wrap">
    <div class="auth-card">
      <div class="auth-tabs">
        <button class="auth-tab on" type="button" data-tab="login">登录</button>
        <button class="auth-tab" type="button" data-tab="register">注册</button>
      </div>

      <form id="loginForm" class="auth-form" novalidate>
        <div class="form-group">
          <label class="form-label" for="loginUser">用户名</label>
          <input class="input" id="loginUser" autocomplete="username" placeholder="用户名">
        </div>
        <div class="form-group">
          <label class="form-label" for="loginPass">密码</label>
          <input class="input" id="loginPass" type="password" autocomplete="current-password" placeholder="密码">
        </div>
        <button class="btn btn-primary auth-submit" type="submit">登录</button>
        <p class="form-hint center">还没有账号？<a href="javascript:;" data-switch="register">去注册</a></p>
      </form>

      <form id="registerForm" class="auth-form" hidden novalidate>
        <div class="form-group">
          <label class="form-label" for="regUser">用户名</label>
          <input class="input" id="regUser" autocomplete="username" placeholder="用户名">
        </div>
        <div class="form-group">
          <label class="form-label" for="regPass">密码</label>
          <input class="input" id="regPass" type="password" autocomplete="new-password" placeholder="密码">
        </div>
        <div class="form-group">
          <label class="form-label" for="regPass2">确认密码</label>
          <input class="input" id="regPass2" type="password" autocomplete="new-password" placeholder="再输一遍密码">
        </div>
        <div class="form-group">
          <label class="form-label" for="regEmail">邮箱（选填）</label>
          <input class="input" id="regEmail" type="email" autocomplete="email" placeholder="example@mail.com">
        </div>
        <button class="btn btn-primary auth-submit" type="submit">注册</button>
        <p class="form-hint center">已有账号？<a href="javascript:;" data-switch="login">去登录</a></p>
      </form>

      <div class="auth-divider"><span>或</span></div>
      <button class="btn btn-ghost auth-submit" id="demoEnter" type="button">以演示身份进入（本地，不连后端）</button>
      <p class="form-hint center">账号体系第 3 周接后端，现在先用演示身份体验完整流程。</p>
    </div>
  </div>
</div>`,

    after(root) {
      const tabs = root.querySelectorAll('.auth-tab');
      const loginForm = root.querySelector('#loginForm');
      const registerForm = root.querySelector('#registerForm');

      function switchTab(name) {
        const isLogin = name === 'login';
        loginForm.hidden = !isLogin;
        registerForm.hidden = isLogin;
        tabs.forEach((t) => t.classList.toggle('on', t.dataset.tab === name));
      }

      tabs.forEach((t) => t.addEventListener('click', () => switchTab(t.dataset.tab)));
      root.querySelectorAll('[data-switch]').forEach((a) =>
        a.addEventListener('click', () => switchTab(a.dataset.switch)));

      // 提交按钮 loading 态，防止连点重复提交
      function setLoading(form, loading) {
        const btn = form.querySelector('.auth-submit');
        if (!btn) return;
        btn.disabled = loading;
        btn.textContent = loading ? '请稍候…' : (form.id === 'loginForm' ? '登录' : '注册');
      }

      // 登录后异步拉云端画像填充 store（失败不阻塞；进画像页还会再拉一次）
      async function loadProfileIntoStore() {
        const res = await get('/api/profile');
        if (res.ok && res.data && res.data.profile) {
          store.setProfile(res.data.profile);
        }
      }

      loginForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const username = loginForm.querySelector('#loginUser').value.trim();
        const password = loginForm.querySelector('#loginPass').value;
        if (!username) { toast('请输入用户名', 'err'); return; }
        if (!password) { toast('请输入密码', 'err'); return; }

        setLoading(loginForm, true);
        try {
          const res = await post('/api/auth/login', { username, password }, { auth: false });
          if (res.ok && res.data && res.data.success) {
            store.signIn(res.data.token, { username: res.data.username });
            loadProfileIntoStore();
            toast('登录成功');
            location.hash = next;
          } else {
            toast(res.error || '登录失败', 'err');
          }
        } finally {
          setLoading(loginForm, false);
        }
      });

      registerForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const username = registerForm.querySelector('#regUser').value.trim();
        const password = registerForm.querySelector('#regPass').value;
        const password2 = registerForm.querySelector('#regPass2').value;
        const email = registerForm.querySelector('#regEmail').value.trim();

        if (!username) { toast('请输入用户名', 'err'); return; }
        if (password.length < 6) { toast('密码至少 6 位', 'err'); return; }
        if (password !== password2) { toast('两次输入的密码不一致', 'err'); return; }

        setLoading(registerForm, true);
        try {
          const res = await post('/api/auth/register', { username, password, email: email || null }, { auth: false });
          if (res.ok && res.data && res.data.success) {
            store.signIn(res.data.token, { username: res.data.username });
            loadProfileIntoStore();
            toast('注册成功，已自动登录');
            location.hash = next;
          } else {
            toast(res.error || '注册失败', 'err');
          }
        } finally {
          setLoading(registerForm, false);
        }
      });

      root.querySelector('#demoEnter').addEventListener('click', () => {
        store.signIn('demo-token', { username: '演示用户' });
        toast('已进入演示模式');
        location.hash = next;
      });
    },
  };
}
