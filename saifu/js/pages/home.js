/**
 * pages/home.js — P1 首页
 *
 * 还原旧版（saifu.asia）的 Hero 首屏：
 *   大标题「赛赋 SaiFu」+ 副标题 + 说明 + 两个大按钮 + 右侧动态 Logo
 *   点按钮才进入下一步（填画像 / 进调研），不再是原来的 🔍/🎯 小卡片
 */

import { store } from '../store.js';

export default function home() {
  const canContinue = store.isLoggedIn && store.hasProfile;

  // 已登录且有画像 → 主按钮变「继续规划」；否则「开始填写画像」
  const primaryLabel = canContinue ? '继续规划' : '不知道参加什么';
  const primaryHref = canContinue ? '#/competitions' : '#/profile';
  const secondLabel = canContinue ? '重新填写画像' : '知道参加什么';
  const secondHref = canContinue ? '#/profile' : '#/competitions';

  return {
    title: '首页',
    nav: 'home',
    html: `<section class="home-screen">
  <div class="home-inner">
    <div class="home-copy">
      <p class="home-kicker">AI驱动的大学生竞赛服务平台</p>
      <h1 id="homeH1"><span class="hl">找到</span>适合你的竞赛<br>把备赛交给 <span class="hl">赛赋</span></h1>
      <p class="home-slogan">赛者非异也，<span class="slogan-accent">善假于赋也</span></p>
      <p class="home-desc">参赛者之间的差距，不在于谁更聪明，而在于谁掌握了更好的信息、资源和工具。赛赋要成为每个想参赛的学生「善假于物」的核心载体。</p>
      <div class="home-actions">
        <a class="btn btn-primary home-cta" href="${primaryHref}">${primaryLabel}</a>
        <a class="btn btn-outline home-cta" href="${secondHref}">${secondLabel}</a>
      </div>
    </div>
    <div class="home-logo-stage" aria-label="赛赋动态品牌展示">
      <div class="logo-motion-ring">
        <img class="home-logo-mark" src="logo/ScreenShot_2026-05-20_001400_372.png" alt="赛赋图形标识">
      </div>
    </div>
  </div>
</section>`,
    after(root) {
      const el = root.querySelector('#homeH1');
      if (!el) return;
      let out = '', i = 0;
      Array.from(el.childNodes).forEach((n) => {
        if (n.nodeType === 3) {
          out += n.textContent.split('').map((ch) =>
            ch === ' ' ? ' ' : `<span class="lr" style="--i:${i++}">${ch}</span>`
          ).join('');
        } else if (n.nodeType === 1) {
          if (n.tagName === 'BR') { out += '<br>'; }
          else {
            out += `<span class="hl">` + n.textContent.split('').map((ch) =>
              `<span class="lr" style="--i:${i++}">${ch}</span>`
            ).join('') + `</span>`;
          }
        }
      });
      el.innerHTML = out;
    },
  };
}
