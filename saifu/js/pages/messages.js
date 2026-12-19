import { get } from '../api/client.js';
import { esc } from '../components/competitionCard.js';
import { store } from '../store.js';

const readInMemory = new Map();
const labels = {competition: '竞赛审核', publication: '新增竞赛', announcement: '系统公告'};
const readKey = () => 'saifu_read_messages:' + (store.user?.username || 'guest');

export function readMessages() {
  const key = readKey();
  if (!readInMemory.has(key)) {
    let saved;
    try { saved = JSON.parse(localStorage.getItem(key) || '[]'); } catch {}
    readInMemory.set(key, new Set(Array.isArray(saved) ? saved : []));
  }
  return readInMemory.get(key);
}

function markRead(ids) {
  const read = readMessages();
  ids.forEach(id => read.add(id));
  try { localStorage.setItem(readKey(), JSON.stringify([...read])); } catch {}
}

export function loadMessages() {
  return get('/api/messages', { auth: Boolean(store.token && store.token !== 'demo-token') });
}

export default function messages() {
  return { title: '消息', nav: 'settings', html: `<div class="page">
    <a class="detail-back" href="#/settings">← 返回系统设置</a>
    <div class="page-head competition-heading"><h1>消息</h1>
      <button class="btn btn-ghost" type="button" id="readAllMessages" hidden>全部标为已读</button>
    </div>
    <div class="settings-list" id="messageList" aria-live="polite">正在加载消息…</div>
  </div>`, async after(root) {
    const list = root.querySelector('#messageList');
    const readAll = root.querySelector('#readAllMessages');
    const response = await loadMessages();
    if (!list.isConnected) return;
    if (!response.ok) { list.textContent = response.error || '无法读取消息，请稍后再试'; return; }
    const items = response.data.items;
    function render() {
      const read = readMessages();
      readAll.hidden = !items.some(item => !read.has(item.id));
      if (!items.length) { list.textContent = '暂无消息'; return; }
      list.innerHTML = items.map(item => `<article class="setting-card">
        <div class="setting-body">
          <p>${labels[item.kind] || '赛赋消息'} · ${esc(new Date(item.created_at * 1000).toLocaleString('zh-CN', {hour12: false}))}${read.has(item.id) ? '' : ' · 未读'}</p>
          <h2>${esc(item.title)}</h2><p class="message-copy">${esc(item.body)}</p>
          ${item.competition_id ? `<a data-mark-message="${esc(item.id)}" href="#/competitions/${encodeURIComponent(item.competition_id)}">查看公开竞赛 →</a>` : ''}
        </div>
        ${read.has(item.id) ? '' : `<button class="btn btn-ghost btn-sm" data-mark-message="${esc(item.id)}" type="button">标为已读</button>`}
      </article>`).join('');
    }
    readAll.addEventListener('click', () => { markRead(items.map(item => item.id)); render(); });
    list.addEventListener('click', event => {
      const control = event.target.closest('[data-mark-message]');
      if (!control) return;
      markRead([control.dataset.markMessage]);
      if (control.tagName === 'BUTTON') render();
    });
    render();
  } };
}
