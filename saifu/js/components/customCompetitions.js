import { del, get, post, put } from '../api/client.js';
import { STATUS, registrationInfo, registrationStatus } from './registration.js';
import { savePlan } from '../api/savedPlans.js';
import { generatePlan } from '../api/plan.js';
import { toStoredPlan } from '../pages/plan.js';
import { store } from '../store.js';
import { buildHash, go } from '../router.js';
import { esc } from './competitionCard.js';
import { toast } from './toast.js';

const apiPath = '/api/custom-competitions';
const publicPath = '/api/public-custom-competitions';
const fields = [
  ['name', '竞赛名称（必填）'], ['organizer', '主办单位'], ['timing', '举办或往年时间参考'],
  ['fee', '参赛费用'], ['form', '参赛形式'], ['url', '公开链接（私有可留空）'],
];
const extraFields = [['format', '赛制'], ['work_type', '参赛类别'], ['side_events', '其他赛道'], ['requirements', '参赛要求或备注']];
let pendingDraft;
const signedIn = () => Boolean(store.token && store.token !== 'demo-token');
const cacheDuration = 30_000;
const privateCache = new Map();
let cachedToken = store.token;
let summaries = null;
let refreshedAt = 0;
let listRequest;
let version = 0;
const summaryKey = 'saifu-private-competition-list';

function restoreSummaries() {
  try {
    const saved = JSON.parse(sessionStorage.getItem(summaryKey));
    if (signedIn() && saved?.username === store.user?.username && Array.isArray(saved.items) && Date.now() - saved.at < 300_000) {
      summaries = saved.items;
      refreshedAt = 0;
    }
  } catch {}
}

function rememberSummaries(items) {
  summaries = items;
  try { sessionStorage.setItem(summaryKey, JSON.stringify({username: store.user?.username, at: Date.now(), items})); } catch {}
}

function loadPrivateSummaries() {
  if (!signedIn()) return Promise.resolve(null);
  if (summaries && Date.now() - refreshedAt < cacheDuration) return Promise.resolve(summaries);
  if (listRequest) return listRequest;
  const requestVersion = version;
  listRequest = get(`${apiPath}?summary=true`).then(result => {
    if (requestVersion !== version) return null;
    if (!result.ok) {
      if ([401, 403].includes(result.status)) {
        rememberSummaries([]);
        privateCache.clear();
      }
      return null;
    }
    refreshedAt = Date.now();
    rememberSummaries(result.data.items);
    return summaries;
  }).finally(() => { if (requestVersion === version) listRequest = null; });
  return listRequest;
}

function changeSummary(id, item) {
  version++;
  listRequest = null;
  const remaining = (summaries || []).filter(entry => entry.id !== id);
  rememberSummaries(item ? [{id: item.id, name: item.name, status: item.status, public_id: item.public_id, education_label: item.education_label}, ...remaining] : remaining);
  refreshedAt = 0;
}

restoreSummaries();
store.onChange(() => {
  if (cachedToken === store.token) return;
  cachedToken = store.token;
  version++;
  listRequest = null;
  summaries = null;
  refreshedAt = 0;
  try { sessionStorage.removeItem(summaryKey); } catch {}
  privateCache.clear();
  loadPrivateSummaries();
});
if (signedIn()) loadPrivateSummaries();

function cachePrivate(item) {
  privateCache.set(item.id, {item, savedAt: Date.now()});
  return item;
}

export function customCompetitionPage(ctx) {
  return { title: '自定义竞赛', nav: 'competitions', html: `<div class="page">
    <a class="detail-back" href="${esc(buildHash('/competitions', ctx.query.q ? {q: ctx.query.q} : {}))}">← 返回竞赛面板</a>
    <div class="page-head"><h1>自定义竞赛</h1></div>
    <form class="custom-competition-panel" id="customCompetitionForm">
      <div class="custom-competition-fields">${fields.map(([key, label]) => `<label>${label}<input class="input" name="${key}" ${key === 'name' ? 'required' : ''} ${key === 'url' ? 'type="url" maxlength="500"' : 'maxlength="120"'}></label>`).join('')}</div>
      <label>规则或备注<textarea class="input" name="requirements" rows="4" maxlength="1500"></textarea></label>
      <div class="custom-competition-fields">
        <div><p><strong>仅自己可见</strong>。校内、院系或未公开的比赛可保存在个人竞赛里，用于备赛规划。</p>
          <button class="btn btn-primary" type="submit" value="private">保存为私有竞赛</button></div>
        <div><p><strong>提交管理员核验</strong>。请填写可核验的公开链接。提交后先保存在你的私有列表，请勿提交内部通知或个人信息。</p>
          <button class="btn btn-ghost" type="submit" value="review">提交审核并保存私有副本</button></div>
      </div>
      <p id="customCompetitionMessage" role="status" hidden></p>
    </form>
  </div>`, after(root) {
    const form = root.querySelector('#customCompetitionForm');
    const message = root.querySelector('#customCompetitionMessage');
    const draft = pendingDraft || {name: ctx.query.q || ''};
    if (signedIn()) pendingDraft = undefined;
    for (const [key, value] of Object.entries(draft)) form.querySelector(`[name="${key}"]`).value = value;
    function notify(text) {
      message.textContent = text;
      message.hidden = !text;
    }
    form.addEventListener('submit', async event => {
      event.preventDefault();
      if (form.dataset.busy) return;
      const destination = event.submitter?.value || 'private';
      const data = Object.fromEntries([...new FormData(form)].map(([key, value]) => [key, value.trim()]));
      if (!data.name) { notify('请填写竞赛名称'); return; }
      if (data.url && !/^https?:\/\//i.test(data.url)) { notify('公开链接须以 http:// 或 https:// 开头'); return; }
      if (destination === 'review' && !data.url) { notify('提交管理员审核时，请填写赛事公开链接'); return; }
      if (!signedIn()) {
        pendingDraft = data;
        toast('登录后可继续保存，已填写的内容会带回来');
        go('/login', {next: location.hash});
        return;
      }
      form.dataset.busy = '1';
      const buttons = form.querySelectorAll('[type="submit"]');
      buttons.forEach(button => { button.disabled = true; });
      notify(destination === 'private' ? '正在保存…' : '正在提交…');
      try {
        const response = await post(apiPath, {...data, url: data.url || null, destination});
        if (!response.ok) { notify(response.error); return; }
        cachePrivate(response.data.item);
        changeSummary(response.data.item.id, response.data.item);
        pendingDraft = undefined;
        toast(destination === 'private' ? '已保存为私有竞赛' : '已提交审核，并保存了一份私有竞赛');
        if (form.isConnected) go('/competitions', {q: data.name});
      } finally {
        delete form.dataset.busy;
        buttons.forEach(button => { button.disabled = false; });
      }
    });
  } };
}

export const privateCompetitionSection = `<section class="custom-competition-panel" id="privateCompetitions" hidden>
  <h2>我的自定义竞赛</h2><div id="privateCompetitionItems"></div>
</section>`;

export function loadPublishedCompetitions() {
  return get(publicPath, {auth: false});
}

export function bindPrivateCompetitions(root, searchInput) {
  if (!signedIn()) return;
  const section = root.querySelector('#privateCompetitions');
  const cards = root.querySelector('#privateCompetitionItems');
  const token = store.token;
  let competitions = summaries || [];
  function render() {
    const words = searchInput.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const visible = competitions.filter(item => words.every(word => item.name.toLowerCase().includes(word)));
    section.hidden = !visible.length;
    cards.innerHTML = visible.map(item => `<article class="custom-competition-item competition-heading">
      <h3><a href="#/competitions/${encodeURIComponent(item.id)}">${esc(item.name)}</a> <small class="chip">仅自己可见</small>
        ${item.education_label ? `<small class="chip">${esc(item.education_label)}</small>` : ''}
        ${item.status === 'pending' ? '<small class="chip">待审核</small>' : ''}
        ${item.status === 'rejected' ? '<small class="chip">未通过审核</small>' : ''}
        ${item.public_id ? '<small class="chip">已有公开版</small>' : ''}</h3>
      <a class="btn btn-primary" href="#/competitions/${encodeURIComponent(item.id)}">查看详情</a>
    </article>`).join('');
  }
  searchInput.addEventListener('input', render);
  render();
  loadPrivateSummaries().then(items => {
    if (!section.isConnected || store.token !== token) return;
    competitions = items || summaries || [];
    render();
  });
}

async function deletePrivateCompetition(item, button) {
  const warning = item.status === 'pending' ? '删除后会同时撤回待审核申请。' :
    item.public_id ? '已发布的公开竞赛仍可查看。' : '此操作无法撤销。';
  if (!confirm(`确认删除「${item.name}」？${warning}`)) return false;
  button.disabled = true;
  try {
    const response = await del(`${apiPath}/${encodeURIComponent(item.id)}`);
    if (!response.ok) { toast(response.error || '删除失败', 'err'); return false; }
    privateCache.delete(item.id);
    changeSummary(item.id, null);
    toast('已删除私有竞赛');
    return true;
  } finally {
    button.disabled = false;
  }
}

function detailFields(item) {
  const labels = [...fields.slice(1, -1), ...extraFields];
  return `<dl class="detail-fields">${labels.filter(([key]) => item[key]).map(([key, label]) =>
    `<div class="detail-field"><dt class="k">${label}</dt><dd class="v">${esc(item[key])}</dd></div>`).join('')}</dl>`;
}

function detailHeader(item, badge) {
  const tags = [badge, STATUS[registrationStatus(item)], item.education_label || '在读层次要求待核实'].filter(Boolean).map(value => `<span class="chip">${esc(value)}</span>`).join(' ');
  const link = /^https?:\/\//i.test(item.url || '')
    ? `<a class="chip" href="${esc(item.url)}" target="_blank" rel="noopener noreferrer">🌐 官网 ↗</a>` : '';
  return `<div class="detail-head"><h1>${esc(item.name)}</h1><div class="sub">${tags} ${link}</div>${registrationInfo(item, esc)}</div>`;
}

export function privateCompetitionPage(id) {
  return { title: '自定义竞赛详情', nav: 'competitions', html: `<div class="page">
    <a class="detail-back" href="#/competitions">← 返回竞赛面板</a><div id="privateCompetitionDetail">正在加载…</div>
  </div>`, async after(root) {
    if (!signedIn()) { go('/login', {next: location.hash}); return; }
    const detail = root.querySelector('#privateCompetitionDetail');
    const api = `${apiPath}/${encodeURIComponent(id)}`;
    const token = store.token;
    const cached = privateCache.get(id);
    if (cached && Date.now() - cached.savedAt < cacheDuration) {
      render(cached.item);
      return;
    }
    const response = await get(api);
    if (!detail.isConnected || store.token !== token) return;
    if (!response.ok) { detail.textContent = response.error || '无法读取私有竞赛'; return; }

    function render(item) {
      detail.innerHTML = `${detailHeader(item, item.status === 'pending' ? '仅自己可见 · 待审核' : '仅自己可见')}
      ${item.status === 'rejected' ? `<p>未通过审核 · ${esc(item.rejection_reason)}</p>` : ''}
      ${detailFields(item)}
      <p class="profile-action-buttons">
        <button class="btn btn-primary" type="button" id="privatePlan">开始规划</button>
        <button class="btn btn-ghost" type="button" id="editPrivate">编辑竞赛信息</button>
        <button class="btn btn-ghost custom-delete" type="button" id="deletePrivate">删除自定义竞赛</button>
        ${item.public_id ? `<a class="btn btn-ghost" href="#/competitions/${encodeURIComponent(item.public_id)}">查看公开版</a>` : ''}
        ${item.public_id && !item.updated_from_public ? '<button class="btn btn-ghost" type="button" id="applyPublished">用公开资料更新副本</button>' : ''}
      </p>
      <form class="custom-competition-panel" id="privateEditForm" hidden>
        <div class="custom-competition-fields">${[...fields, ...extraFields].map(([key, label]) => `<label>${label}${key === 'requirements'
          ? `<textarea class="input" name="${key}" rows="4" maxlength="1500">${esc(item[key])}</textarea>`
          : `<input class="input" name="${key}" value="${esc(item[key])}" ${key === 'name' ? 'required' : ''} ${key === 'url' ? 'type="url" maxlength="500"' : 'maxlength="120"'}>`}</label>`).join('')}</div>
        ${item.education_label ? `<small class="chip">${esc(item.education_label)}</small>` : ''}
        ${item.status === 'pending' ? '<p>本次编辑只更新私有副本，已提交的审核资料保持原样。</p>' : ''}
        <button class="btn btn-primary" type="submit">保存修改</button>
        <button class="btn btn-ghost" type="button" id="cancelPrivateEdit">取消</button>
        <p role="status" id="privateEditStatus"></p>
      </form>`;
      const plan = detail.querySelector('#privatePlan');
      const remove = detail.querySelector('#deletePrivate');
      const form = detail.querySelector('#privateEditForm');
      plan.addEventListener('click', () => openCompetitionPlan(item, plan, true));
      const apply = detail.querySelector('#applyPublished');
      apply?.addEventListener('click', async () => {
        if (apply.disabled || !confirm('用已发布的资料更新私有副本？')) return;
        apply.disabled = true;
        try {
          const result = await post(`${api}/apply-public`, {});
          if (!result.ok) { toast(result.error, 'err'); return; }
          if (detail.isConnected && store.token === token) {
            changeSummary(item.id, result.data.item);
            render(cachePrivate(result.data.item));
          }
          toast('已用公开资料更新私有副本');
        } finally { apply.disabled = false; }
      });
      remove.addEventListener('click', async () => {
        if (await deletePrivateCompetition(item, remove) && detail.isConnected) go('/competitions');
      });
      detail.querySelector('#editPrivate').addEventListener('click', () => { form.hidden = false; form.querySelector('input').focus(); });
      detail.querySelector('#cancelPrivateEdit').addEventListener('click', () => { form.reset(); form.hidden = true; });
      form.addEventListener('submit', async event => {
        event.preventDefault();
        const save = form.querySelector('[type="submit"]');
        if (save.disabled) return;
        const status = detail.querySelector('#privateEditStatus');
        const data = Object.fromEntries([...new FormData(form)].map(([key, value]) => [key, value.trim()]));
        if (!data.name) { status.textContent = '请填写竞赛名称'; return; }
        if (data.url && !/^https?:\/\//i.test(data.url)) { status.textContent = '资料链接须以 http:// 或 https:// 开头'; return; }
        save.disabled = remove.disabled = true;
        try {
          const result = await put(api, {...data, url: data.url || null});
          if (!result.ok) { status.textContent = result.error || '保存失败'; return; }
          if (detail.isConnected && store.token === token) {
            changeSummary(item.id, result.data.item);
            render(cachePrivate(result.data.item));
          }
          toast('竞赛信息已更新');
        } finally {
          save.disabled = remove.disabled = false;
        }
      });
    }
    render(cachePrivate(response.data.item));
  } };
}

const planning = new Set();
export async function openCompetitionPlan(item, button, isPrivate = false) {
  if (!signedIn()) { go('/login', {next: location.hash}); return; }
  if (store.getPlan(item.id)) { go('/plans/' + item.id); return; }
  if (planning.has(item.id)) return;
  if (isPrivate && !confirm('生成规划时，会把本竞赛的填写内容、已填写的在读层次和每周可投入时间提供给 AI 生成服务。请确认资料可以用于生成规划。')) return;
  const token = store.token;
  const originalLabel = button.textContent;
  planning.add(item.id);
  button.disabled = true;
  button.textContent = '正在生成规划…';
  try {
    const response = await generatePlan(item.id);
    if (store.token !== token || !button.isConnected) return;
    if (!response.ok || !response.data?.plan) { toast(response.error || '规划生成失败', 'err'); return; }
    await savePlan({...toStoredPlan(response.data.plan, item), owner: store.user?.username});
    go('/plans/' + item.id);
  } catch (err) { toast(err.message, 'err'); } finally {
    planning.delete(item.id);
    button.disabled = false;
    button.textContent = originalLabel;
  }
}

export function publishedCompetitionPage(id) {
  return { title: '公开竞赛详情', nav: 'competitions', html: `<div class="page">
    <a class="detail-back" href="#/competitions">← 返回竞赛面板</a><div id="publishedCompetition">正在加载…</div>
  </div>`, async after(root) {
    const detail = root.querySelector('#publishedCompetition');
    const response = await get(`${publicPath}/${encodeURIComponent(id)}`, {auth: false});
    if (!detail.isConnected) return;
    if (!response.ok) { detail.textContent = response.error || '无法读取竞赛'; return; }
    const item = response.data.item;
    detail.innerHTML = `${detailHeader(item, '管理员核验')}
      ${detailFields(item)}
      <p><button class="btn btn-primary" type="button" id="publishedPlan">开始规划</button></p>`;
    const button = detail.querySelector('#publishedPlan');
    button.addEventListener('click', () => openCompetitionPlan(item, button));
  } };
}
