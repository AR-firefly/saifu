/** pages/experience.js — P8 经验模块（非核心，静态图文，最后做） */

import { stub } from '../components/stub.js';

export default function experience() {
  return stub({
    title: '经验模块',
    nav: 'experience',
    tag: '非核心',
    p: `这一页是需求里的 P8（非核心）。固定路线图文页，蓝桥杯等 1~2 个样例，
        预置书籍 / B站视频 / 参赛经验。纯静态，数据可以写死在前端，不依赖任何接口。`,
    bodyHtml: `<div style="margin-top:18px;font-size:13px;color:var(--ink-2)">内容待杨昕熠提供，格式定了随时能填。</div>`,
  });
}
