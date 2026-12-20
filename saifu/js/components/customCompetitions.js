import { del, get, post } from '../api/client.js';
import { generatePlan } from '../api/plan.js';
import { toStoredPlan } from '../pages/plan.js';
import { store } from '../store.js';
import { buildHash, go } from '../router.js';
import { esc } from './competitionCard.js';
import { toast } from './toast.js';

const apiPath = '/api/custom-competitions';
const publicPath = '/api/public-custom-competitions';
const fields = [
  ['name', '竞赛名称（必填）'], ['organizer', '主办单位'], ['timing', '报名或举办时间'],
  ['fee', '参赛费用'], ['form', '参赛形式'], ['url', '公开链接'],
];
let pendingDraft;
const signedIn = () => Boolean(store.token && store.token !== 'demo-token');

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
        <div><p><strong>提交管理员核验</strong>。提交后会先为你保存一份私有竞赛，公开后可选择是否更新副本。管理员会看到所填内容，请勿提交内部通知或个人信息。</p>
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
      if (destination === 'review' && !data.organizer && !data.url) { notify('请至少填写主办单位或公开链接，便于管理员核实'); return; }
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
  let competitions = [];
  function render() {
    const words = searchInput.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const visible = competitions.filter(item => words.every(word => `${item.name} ${item.organizer || ''}`.toLowerCase().includes(word)));
    section.hidden = !visible.length;
    cards.innerHTML = visible.map(item => `<article class="custom-competition-item">
      <h3>${esc(item.name)} <small class="chip">仅自己可见</small> ${item.status === 'pending' ? '<small class="chip">待审核</small>' : ''}</h3>
      <p>${[item.organizer, item.timing, item.fee, item.form].filter(Boolean).map(esc).join(' · ')}</p>
      ${item.requirements ? `<p>${esc(item.requirements)}</p>` : ''}
      ${item.status === 'rejected' ? `<p><strong>未通过审核</strong> · ${esc(item.rejection_reason)}</p>` : ''}
      ${item.public_id ? `<p>${item.updated_from_public ? '此私有副本已按公开资料更新。' : '管理员已发布补充后的公开版。你可以保留原版，或用公开资料更新这个副本。'}
        <a href="#/competitions/${encodeURIComponent(item.public_id)}">查看公开版</a></p>` : ''}
      ${item.public_id && !item.updated_from_public ? `<button class="btn btn-ghost" type="button" data-private-update="${esc(item.id)}">用公开资料更新副本</button>` : ''}
      <button class="btn btn-ghost" type="button" data-private-plan="${esc(item.id)}">生成个人规划</button>
      <button class="btn btn-ghost" type="button" data-private-delete="${esc(item.id)}">删除私有竞赛</button>
    </article>`).join('');
  }
  cards.addEventListener('click', async event => {
    const button = event.target.closest('[data-private-update], [data-private-plan], [data-private-delete]');
    if (!button || button.disabled) return;
    const item = competitions.find(entry => entry.id === (button.dataset.privateUpdate || button.dataset.privatePlan || button.dataset.privateDelete));
    if (!item) return;
    if (button.dataset.privateDelete) {
      const warning = item.status === 'pending' ? '删除后会同时撤回待审核申请。' :
        item.public_id ? '已发布的公开竞赛仍可查看。' : '此操作无法撤销。';
      if (!confirm(`删除「${item.name}」？${warning}`)) return;
      button.disabled = true;
      try {
        const response = await del(`${apiPath}/${encodeURIComponent(item.id)}`);
        if (!response.ok) { toast(response.error, 'err'); return; }
        competitions = competitions.filter(entry => entry.id !== item.id);
        render();
        toast('已删除私有竞赛');
      } finally {
        button.disabled = false;
      }
      return;
    }
    if (!button.dataset.privateUpdate) { await openCompetitionPlan(item, button, true); return; }
    if (!confirm('用管理员发布的公开资料替换这个私有副本的现有字段？该副本仍仅你可见。')) return;
    button.disabled = true;
    try {
      const response = await post(`${apiPath}/${encodeURIComponent(item.id)}/apply-public`, {});
      if (!response.ok) { toast(response.error, 'err'); return; }
      competitions = competitions.map(entry => entry.id === item.id ? response.data.item : entry);
      render();
      toast('已用公开资料更新私有副本');
    } finally {
      button.disabled = false;
    }
  });
  searchInput.addEventListener('input', render);
  get(apiPath).then(response => {
    if (!section.isConnected) return;
    if (!response.ok) { toast(response.error || '无法读取自定义竞赛', 'err'); return; }
    competitions = response.data.items;
    render();
  });
}

const planning = new Set();
export async function openCompetitionPlan(item, button, isPrivate = false) {
  if (!signedIn()) { go('/login', {next: location.hash}); return; }
  if (store.getPlan(item.id)) { go('/plans/' + item.id); return; }
  if (planning.has(item.id)) return;
  if (isPrivate && !confirm('生成规划时，会把本竞赛的填写内容提供给 AI 生成服务。请确认资料可以用于生成规划。')) return;
  const token = store.token;
  const originalLabel = button.textContent;
  planning.add(item.id);
  button.disabled = true;
  button.textContent = '正在生成规划…';
  try {
    const response = await generatePlan(item.id);
    if (store.token !== token || !button.isConnected) return;
    if (!response.ok || !response.data?.plan) { toast(response.error || '规划生成失败', 'err'); return; }
    store.addPlan({...toStoredPlan(response.data.plan, item), owner: store.user?.username});
    go('/plans/' + item.id);
  } finally {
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
    const labels = [...fields.slice(1, -1), ['format', '赛制'], ['work_type', '参赛类别'], ['side_events', '其他赛道'], ['requirements', '参赛要求']];
    detail.innerHTML = `<div class="page-head"><h1>${esc(item.name)}</h1><span class="chip">管理员核验</span></div>
      <dl class="detail-fields">${labels.filter(([key]) => item[key]).map(([key, label]) => `<div class="detail-field"><dt class="k">${label}</dt><dd class="v">${esc(item[key])}</dd></div>`).join('')}</dl>
      <p><button class="btn btn-primary" type="button" id="publishedPlan">开始规划</button>
      ${/^https?:\/\//i.test(item.url || '') ? `<a class="btn btn-ghost" href="${esc(item.url)}" target="_blank" rel="noopener noreferrer">打开官网</a>` : ''}</p>`;
    const button = detail.querySelector('#publishedPlan');
    button.addEventListener('click', () => openCompetitionPlan(item, button));
  } };
}
