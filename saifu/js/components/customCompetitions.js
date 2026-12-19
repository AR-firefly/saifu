import { get, post } from '../api/client.js';
import { generatePlan } from '../api/plan.js';
import { toStoredPlan } from '../pages/plan.js';
import { store } from '../store.js';
import { go } from '../router.js';
import { esc } from './competitionCard.js';
import { toast } from './toast.js';

const apiPath = '/api/custom-competitions';
let pendingDraft;

export const customCompetitionForm = `<section class="custom-competition-panel" id="customCompetitionPanel" hidden>
  <h2>自定义竞赛</h2>
  <form id="customCompetitionForm">
    <div class="custom-competition-fields">
      <label>竞赛名称（必填）<input class="input" name="name" required maxlength="120"></label>
      <label>主办单位<input class="input" name="organizer" maxlength="120"></label>
      <label>报名或举办时间<input class="input" name="timing" maxlength="120"></label>
      <label>参赛费用<input class="input" name="fee" maxlength="120"></label>
      <label>参赛形式<input class="input" name="form" placeholder="个人 / 组队" maxlength="120"></label>
      <label>公开链接<input class="input" name="url" type="url" placeholder="https://" maxlength="500"></label>
    </div>
    <label>规则或备注<textarea class="input" name="requirements" rows="3" maxlength="1500"></textarea></label>
    <div class="custom-competition-fields">
      <div><p><strong>仅自己可见</strong>。适合校内、院系或未公开的比赛。仅在你的竞赛面板显示，可以用来做个人备赛规划。</p>
        <button class="btn btn-primary" type="submit" value="private">保存为私有竞赛</button></div>
      <div><p><strong>提交管理员核验</strong>。适合已有公开信息的比赛。管理员会看到本次填写的全部字段，请勿填写内部通知或个人信息。</p>
        <button class="btn btn-ghost" type="submit" value="review">向管理员补充竞赛信息</button></div>
    </div>
    <p id="customCompetitionMessage" role="status" hidden></p>
  </form>
</section>
<section class="custom-competition-panel" id="privateCompetitions" hidden>
  <h2>我的自定义竞赛 <small>仅自己可见</small></h2>
  <div id="privateCompetitionItems"></div>
</section>`;

export function bindCustomCompetitions(root, searchInput) {
  const panel = root.querySelector('#customCompetitionPanel');
  const form = root.querySelector('#customCompetitionForm');
  const name = form.querySelector('[name="name"]');
  const message = root.querySelector('#customCompetitionMessage');
  const section = root.querySelector('#privateCompetitions');
  const cards = root.querySelector('#privateCompetitionItems');
  const account = store.token && store.token !== 'demo-token';
  let competitions = [];
  const planning = new Set();

  function notify(text) {
    message.textContent = text;
    message.hidden = !text;
  }

  function filterPrivate() {
    const query = searchInput.value.trim().toLowerCase();
    const visible = competitions.filter(item => [item.name, item.organizer].some(value => value?.toLowerCase().includes(query)));
    section.hidden = !visible.length;
    cards.innerHTML = visible.map(item => `<article class="custom-competition-item">
      <h3>${esc(item.name)}</h3>
      <p>${[item.organizer, item.timing, item.fee, item.form].filter(Boolean).map(esc).join(' · ')}</p>
      ${item.requirements ? `<p>${esc(item.requirements)}</p>` : ''}
      <button class="btn btn-ghost" type="button" data-private-plan="${esc(item.id)}"${planning.has(item.id) ? ' disabled' : ''}>${planning.has(item.id) ? '正在生成规划…' : '生成个人规划'}</button>
    </article>`).join('');
  }

  panel.closest('.page').addEventListener('click', event => {
    const button = event.target.closest('[data-add-competition]');
    if (!button || !root.contains(button)) return;
    panel.hidden = false;
    if (account && pendingDraft) {
      for (const [key, value] of Object.entries(pendingDraft)) form.querySelector(`[name="${key}"]`).value = value;
      pendingDraft = undefined;
    }
    if (button.hasAttribute('data-prefill-search') && !name.value) name.value = searchInput.value.trim().slice(0, 120);
    name.focus();
  });

  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (form.dataset.busy) return;
    const destination = event.submitter?.value || 'private';
    const data = Object.fromEntries([...new FormData(form)].map(([key, value]) => [key, value.trim()]));
    if (!data.name) { notify('请填写竞赛名称'); return; }
    if (data.url && !/^https?:\/\//i.test(data.url)) { notify('公开链接须以 http:// 或 https:// 开头'); return; }
    if (destination === 'review' && !data.organizer && !data.url) { notify('请至少填写主办单位或公开链接，便于管理员核实'); return; }
    if (!account) {
      pendingDraft = data;
      toast('登录后可继续保存，已填写的内容会带回来');
      go('/login', {next: '#/competitions?add=1' + (searchInput.value.trim() ? '&q=' + encodeURIComponent(searchInput.value.trim()) : '')});
      return;
    }
    form.dataset.busy = '1';
    const buttons = form.querySelectorAll('[type="submit"]');
    buttons.forEach(button => { button.disabled = true; });
    notify(destination === 'private' ? '正在保存…' : '正在提交…');
    try {
      const response = await post(apiPath, {...data, url: data.url || null, destination});
      if (!response.ok) { notify(response.error); return; }
      if (destination === 'private') {
        competitions.unshift(response.data.item);
        searchInput.value = '';
        searchInput.dispatchEvent(new Event('input'));
        notify('已保存到「我的自定义竞赛」，仅你可见。');
      } else {
        notify('已送交管理员核验，暂未进入公共竞赛库。');
      }
      form.reset();
    } finally {
      delete form.dataset.busy;
      buttons.forEach(button => { button.disabled = false; });
    }
  });

  cards.addEventListener('click', async event => {
    const button = event.target.closest('[data-private-plan]');
    if (!button || button.disabled) return;
    const item = competitions.find(entry => entry.id === button.dataset.privatePlan);
    if (!item || planning.has(item.id)) return;
    if (store.getPlan(item.id)) { go('/plans/' + item.id); return; }
    if (!confirm('生成规划时，会把本竞赛的填写内容提供给 AI 生成服务。请确认赛事资料可以用于生成规划。')) return;
    const token = store.token;
    planning.add(item.id);
    button.disabled = true;
    button.textContent = '正在生成规划…';
    try {
      const response = await generatePlan(item.id);
      if (store.token !== token || !section.isConnected) return;
      if (!response.ok || !response.data?.plan) { toast(response.error || '规划生成失败', 'err'); return; }
      store.addPlan({...toStoredPlan(response.data.plan, item), owner: store.user?.username});
      go('/plans/' + item.id);
    } finally {
      planning.delete(item.id);
      button.disabled = false;
      button.textContent = '生成个人规划';
      if (section.isConnected) filterPrivate();
    }
  });

  searchInput.addEventListener('input', filterPrivate);
  if (account) get(apiPath).then(response => {
    if (!section.isConnected) return;
    if (!response.ok) { toast(response.error || '无法读取自定义竞赛', 'err'); return; }
    const known = new Set(competitions.map(item => item.id));
    competitions.push(...response.data.items.filter(item => !known.has(item.id)));
    filterPrivate();
  });
}
