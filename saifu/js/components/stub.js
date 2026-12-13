/** stub.js — 未实现页面的统一占位，明确写清「这页要做什么、卡在哪个接口」 */

export function stub({ title, p, tag = '待开发', bodyHtml = '', nav = '' }) {
  return {
    title,
    nav,
    html: `<div class="page">
  <div class="page-head"><h1>${title}</h1></div>
  <div class="stub">
    <span class="stub-tag">${tag}</span>
    <h2>${title}</h2>
    <p>${p}</p>
    ${bodyHtml}
  </div>
</div>`,
  };
}
