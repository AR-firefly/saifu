/** toast.js — 全站轻提示 */

let wrap = null;

function ensure() {
  if (wrap && document.body.contains(wrap)) return wrap;
  wrap = document.createElement('div');
  wrap.className = 'toast-wrap';
  document.body.appendChild(wrap);
  return wrap;
}

/**
 * @param {string} msg
 * @param {'info'|'err'} type
 * @param {number} ms
 */
export function toast(msg, type = 'info', ms = 2400) {
  if (!msg) return;
  const host = ensure();
  const el = document.createElement('div');
  el.className = 'toast' + (type === 'err' ? ' err' : '');
  el.textContent = msg;
  host.appendChild(el);

  setTimeout(() => {
    el.style.transition = 'opacity .2s';
    el.style.opacity = '0';
    setTimeout(() => el.remove(), 220);
  }, ms);
}
