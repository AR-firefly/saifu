/**
 * pages/profileForm.js — P3 画像表单
 *
 * 在读层次和时间偏好 + 学校模糊搜索 + 动态追问（按技能方向推测细分字段）+ 自定义技能（其他）+ 必填校验。
 * 「动态追问」：选了某个技能方向，就推测你可能需要补充的细分信息并展示对应追问，
 * 没选的技能不会出现追问——既保证字段可选，又不会一次铺开一堆字段。
 */

import { store } from '../store.js';
import { go } from '../router.js';
import { toast } from '../components/toast.js';
import { SCHOOLS } from '../data/schools.js';
import { get, put } from '../api/client.js';
import { submitMatch } from '../api/match.js';

const LEVELS = ['专科（高职）', '本科', '硕士', '博士'];
const HOURS = ['少于 5 小时', '5–10 小时', '超过 10 小时', '暂不确定'];
function gradeChips(level, grade = '') {
  let choices = ['大一', '大二', '大三', '大四'];
  if (level === '专科（高职）') choices = ['大一', '大二', '大三'];
  if (level === '硕士' || (!level && grade.startsWith('研'))) choices = ['研一', '研二', '研三'];
  if (level === '博士' || (!level && grade.startsWith('博'))) choices = ['博一', '博二', '博三'];
  const selected = grade && !choices.includes(grade) ? '其他' : grade;
  return chipGroup('grade', [...choices, '其他'], [selected], true);
}
const SKILLS = [
  '编程开发', '算法竞赛', '人工智能 / 大模型', '数据分析',
  'UI / 视觉设计', '文案写作', '视频 / 剪辑', '硬件 / 嵌入式',
  '产品 / 策划', '演讲 / 答辩',
];
const GOALS = ['保研加分', '求职直通', '拿奖金', '丰富简历', '能力锻炼', '企业实习'];
const INTERESTS = ['计算机 / 技术', '设计 / 艺术', '商业 / 创业', '学术 / 科研', '文体 / 竞赛', '公益 / 实践'];

// 选某个技能方向 → 推测可能需要的细分追问（拓展：动态关联提问）
const SKILL_FOLLOWUPS = {
  '算法竞赛': { q: '是否参加过 ACM / 数模这类算法竞赛？', options: ['参加过', '没参加过'], single: true },
  '编程开发': { q: '熟悉哪些语言？', options: ['C/C++', 'Java', 'Python', '前端 JS/TS', 'Go/Rust'] },
  '人工智能 / 大模型': { q: '用过哪些框架 / 工具？', options: ['PyTorch', 'TensorFlow', '大模型 API', 'OpenCV', '没怎么用过'] },
  '数据分析': { q: '熟悉哪些工具？', options: ['Python', 'SQL', 'Excel', '可视化（Tableau / BI）'] },
  'UI / 视觉设计': { q: '擅长哪些方向？', options: ['平面', '插画', '交互 / UI', '动效'] },
  '文案写作': { q: '擅长哪些类型？', options: ['公众号 / 自媒体', '短视频脚本', '学术写作', '商业文案'] },
  '视频 / 剪辑': { q: '擅长哪些？', options: ['剪辑', '拍摄', '动画', '特效'] },
  '硬件 / 嵌入式': { q: '熟悉哪些？', options: ['单片机', '树莓派', 'FPGA', '传感器 / 电路'] },
  '产品 / 策划': { q: '擅长哪些？', options: ['产品设计', '项目策划', '运营', '路演 / 答辩'] },
  '演讲 / 答辩': { q: '参加过哪些？', options: ['辩论', '演讲比赛', '项目路演', '没参加过'] },
};

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (m) =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));

function chipGroup(name, options, selected, single, otherLabel) {
  const sel = new Set(profileChoices(selected));
  const other = otherLabel ? otherText(selected, options) : '';
  const panelId = `${name}Other`;
  return `<div class="chip-select" data-group="${name}"${single ? ' data-single="1"' : ''}>` +
    options.map((o) => `<button type="button" class="chip-opt${sel.has(o) ? ' on' : ''}" data-value="${esc(o)}">${esc(o)}</button>`).join('') +
    (otherLabel ? `<button type="button" class="chip-opt chip-other" data-other-toggle aria-controls="${panelId}" aria-expanded="${Boolean(other)}">➕ 其他</button>` : '') +
    `</div>` + (otherLabel ? `<div class="skill-add" id="${panelId}"${other ? '' : ' hidden'}>
      <input class="input" type="text" aria-label="${otherLabel}" placeholder="${otherLabel}" maxlength="120" value="${esc(other)}">
    </div>` : '');
}

function otherText(values, options) {
  return profileChoices(values).filter((value) => !options.includes(value)).join('、');
}

function profileChoices(values) {
  if (Array.isArray(values)) return values;
  return typeof values === 'string' && values.trim() ? [values.trim()] : [];
}

let activeAction = ''; // store.setProfile 会同步重渲染，操作状态要跨渲染保留

export default function profileForm() {
  const p = store.profile || {};
  const legacy = Boolean(p.school && p.major && p.grade && !Object.hasOwn(p, 'education_level'));
  const level = p.education_level === '专科' ? LEVELS[0] : p.education_level;
  const hourOptions = [...new Set([...HOURS, p.time_commitment].filter(Boolean))];

  return {
    title: '填写画像',
    nav: 'profile',
    html: `<div class="page">
  <div class="page-head">
    <h1>填写画像</h1>
    <p>填写当前就读信息，选择技能方向后可补充具体经验。</p>
  </div>

  <div class="progress-wrap">
    <div class="progress-info"><span>完成度</span><span id="progressPercent">0%</span></div>
    <div class="progress-track"><div class="progress-fill" id="progressFill" style="width:0%"></div></div>
  </div>

  <form class="profile-form" id="profileForm" novalidate>
    <div class="pf-header">
      <div class="pf-header-left">
        <h2>🎯 用户画像</h2>
        <span class="badge badge-required">⭐ 必填</span>
        <span class="badge badge-optional">△ 选填</span>
      </div>
      <div class="pf-header-actions">
        <button class="btn btn-ghost btn-sm" type="button" id="clearBtn">🗑 清空</button>
        <button class="btn btn-ghost btn-sm" type="button" id="draftBtn">📂 恢复草稿</button>
      </div>
    </div>

    <div class="section open" id="sec-basic">
      <div class="section-header" data-toggle="sec-basic">
        <span class="section-num num-required">一</span>
        <span class="section-title">基本信息</span>
        <span class="section-badge badge-required">⭐必填</span>
        <span class="section-arrow">▼</span>
      </div>
      <div class="section-body">
        <div class="form-group" data-field="school">
          <label class="form-label" for="schoolInput">学校 <i class="req">*</i></label>
          <div class="school-search">
            <input class="input" id="schoolInput" placeholder="输入学校名，如：华中科技 / 华科" autocomplete="off" value="${esc(p.school || '')}">
            <div class="school-drop" id="schoolDrop"></div>
          </div>
          <p class="form-hint">输入 1~2 个字自动下拉匹配（最多 8 条），没有的话直接手填即可。</p>
          <p class="err-tip">请填写学校</p>
        </div>
        <div class="form-group" data-field="major">
          <label class="form-label" for="majorInput">专业 <i class="req">*</i></label>
          <input class="input" id="majorInput" placeholder="如：软件工程 / 视觉传达设计 / 临床医学" autocomplete="off" value="${esc(p.major || '')}">
          <p class="err-tip">请填写专业</p>
        </div>
        <div class="form-group" data-field="education_level">
          <label class="form-label">当前在读层次 ${legacy ? '（可补填）' : '<i class="req">*</i>'}</label>
          ${chipGroup('education_level', LEVELS, [level], true)}
          <p class="form-hint">按当前学籍选择，方便筛选参赛组别。专升本在读请选择本科。</p>
          <p class="err-tip">请选择当前在读层次</p>
        </div>
        <div class="form-group" data-field="grade">
          <label class="form-label">年级 <i class="req">*</i></label>
          ${gradeChips(level, p.grade || '')}
          <p class="err-tip">请选择年级</p>
        </div>
      </div>
    </div>

    <div class="section open" id="sec-pref">
      <div class="section-header" data-toggle="sec-pref">
        <span class="section-num num-optional">二</span>
        <span class="section-title">参赛偏好</span>
        <span class="section-badge badge-optional">△选填</span>
        <span class="section-arrow">▼</span>
      </div>
      <div class="section-body">
        <div class="form-group">
          <label class="form-label">每周可投入时间</label>
          ${chipGroup('time_commitment', hourOptions, [p.time_commitment], true)}
          <p class="form-hint">用于安排每周备赛任务。再次点击可取消。</p>
        </div>
        <div class="form-group">
          <label class="form-label">核心技能 / 方向（多选）</label>
          <div class="chip-select" data-group="skills">
            ${SKILLS.map((o) => `<button type="button" class="chip-opt${(p.skills || []).includes(o) ? ' on' : ''}" data-value="${esc(o)}">${esc(o)}</button>`).join('')}
            <button type="button" class="chip-opt chip-other" id="addSkillBtn" data-other-toggle aria-controls="skillAdd" aria-expanded="false">➕ 其他</button>
          </div>
          <div class="custom-skills" id="customSkills"></div>
          <div class="skill-add" id="skillAdd" hidden>
            <input class="input" id="customSkillInput" placeholder="输入你的技能，回车添加（如：金融建模、摄影）">
          </div>
        </div>

        <div class="followups" id="followups"></div>

        <div class="form-group">
          <label class="form-label">参赛目标（多选）</label>
          ${chipGroup('goals', GOALS, p.goals, false, '输入其他参赛目标')}
        </div>
        <div class="form-group">
          <label class="form-label">兴趣领域（多选）</label>
          ${chipGroup('interests', INTERESTS, p.interests, false, '输入其他兴趣领域')}
        </div>
      </div>
    </div>

    <div class="form-actions">
      <div class="profile-action-buttons">
        <button class="btn btn-ghost" type="button" id="saveProfile">保存画像</button>
        <button class="btn btn-primary" type="submit" id="startResearch">🔍 开始调研 →</button>
      </div>
      <p class="form-note">调研通常需要几分钟，提交后可在「我的匹配」查看进度。</p>
    </div>
  </form>
</div>`,

    after(root) {
      const form = root.querySelector('#profileForm');
      const schoolInput = root.querySelector('#schoolInput');
      const schoolDrop = root.querySelector('#schoolDrop');
      const schoolGroup = form.querySelector('[data-field="school"]');
      const majorInput = root.querySelector('#majorInput');
      const majorGroup = form.querySelector('[data-field="major"]');
      const levelGroup = form.querySelector('[data-field="education_level"]');
      const gradeGroup = form.querySelector('[data-field="grade"]');
      let otherGrade = selectedOfOtherGrade(p.grade);
      const followupsBox = root.querySelector('#followups');
      const customSkillsBox = root.querySelector('#customSkills');
      const customSkillInput = root.querySelector('#customSkillInput');
      const goalOtherInput = root.querySelector('#goalsOther input');
      const interestOtherInput = root.querySelector('#interestsOther input');
      const progressPercent = root.querySelector('#progressPercent');
      const progressFill = root.querySelector('#progressFill');
      let customSkills = [...(p.customSkills || [])];
      let followupDraft = new Map(Object.entries(p.followups || {}));
      let edited = false;
      form.addEventListener('input', () => { edited = true; });
      form.addEventListener('click', (event) => {
        if (event.target.closest('.chip-opt, .custom-del, .school-item, #clearBtn, #draftBtn')) edited = true;
      });

      const selectedOf = (name) =>
        Array.from(form.querySelectorAll(`[data-group="${name}"] .chip-opt.on`)).map((b) => b.dataset.value).filter(Boolean);
      const choicesWithOther = (name, input) =>
        [...new Set([...selectedOf(name), input.value.trim()].filter(Boolean))];

      function setOtherExpanded(panel, expanded) {
        panel.hidden = !expanded;
        form.querySelector(`[aria-controls="${panel.id}"]`).setAttribute('aria-expanded', String(expanded));
      }

      function restoreOther(input, values, options) {
        input.value = otherText(values, options);
        setOtherExpanded(input.parentElement, Boolean(input.value));
      }

      function setChips(name, values) {
        const sel = new Set(profileChoices(values));
        form.querySelectorAll(`[data-group="${name}"] .chip-opt`).forEach((b) => {
          b.classList.toggle('on', sel.has(b.dataset.value));
        });
      }

      // ── 进度条 ──
      function updateProgress() {
        const filled = [
          schoolInput.value.trim(), majorInput.value.trim(), selectedOf('grade')[0],
          selectedOf('education_level')[0], selectedOf('time_commitment')[0],
          (selectedOf('skills').length + customSkills.length),
          choicesWithOther('goals', goalOtherInput).length, choicesWithOther('interests', interestOtherInput).length,
        ].filter(Boolean).length;
        const pct = Math.round((filled / 8) * 100);
        progressPercent.textContent = pct + '%';
        progressFill.style.width = pct + '%';
      }

      // ── 动态追问：按选中的技能方向渲染 ──
      function collectFollowups() {
        return Array.from(followupsBox.querySelectorAll('.followup')).map((block) => {
          const options = Array.from(block.querySelectorAll('.chip-opt.on'), (button) => button.dataset.value);
          const other = block.querySelector('.followup-other').value.trim();
          return [block.dataset.skill, [...new Set(other ? [...options, other] : options)]];
        });
      }

      function renderFollowups() {
        const selected = selectedOf('skills');
        followupsBox.innerHTML = selected.map((skill) => {
          const fu = SKILL_FOLLOWUPS[skill];
          if (!fu) return '';
          const prev = followupDraft.get(skill) || [];
          const other = prev.filter((value) => !fu.options.includes(value)).join('、');
          return `<div class="followup" data-skill="${esc(skill)}">
            <label class="form-label">追问：${fu.q}</label>
            ${chipGroup('fu:' + skill, fu.options, prev, fu.single)}
            <label class="form-hint followup-other-label">其他（选填）
              <input class="input followup-other" type="text" maxlength="120" value="${esc(other)}">
            </label>
          </div>`;
        }).join('');
      }

      // ── 自定义技能（其他）──
      function renderCustom() {
        customSkillsBox.innerHTML = customSkills.map((s, i) =>
          `<span class="custom-chip">${esc(s)}<button type="button" class="custom-del" data-idx="${i}">×</button></span>`
        ).join('');
      }
      function addCustomSkill() {
        const v = customSkillInput.value.trim();
        if (!v) return;
        if (customSkills.includes(v)) { toast('这个技能已经加过了', 'err'); return; }
        customSkills.push(v);
        customSkillInput.value = '';
        renderCustom();
        updateProgress();
      }
      form.querySelectorAll('[data-other-toggle]').forEach((button) => {
        const panel = root.querySelector('#' + button.getAttribute('aria-controls'));
        const input = panel.querySelector('input');
        button.addEventListener('click', () => {
          const expand = panel.hidden;
          setOtherExpanded(panel, expand);
          if (expand) input.focus();
        });
        input.addEventListener('keydown', (event) => {
          if (event.key !== 'Escape') return;
          setOtherExpanded(panel, false);
          button.focus();
        });
      });
      goalOtherInput.addEventListener('input', updateProgress);
      interestOtherInput.addEventListener('input', updateProgress);
      customSkillInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') { e.preventDefault(); addCustomSkill(); }
      });
      customSkillsBox.addEventListener('click', (e) => {
        const btn = e.target.closest('.custom-del');
        if (!btn) return;
        customSkills.splice(Number(btn.dataset.idx), 1);
        renderCustom();
        updateProgress();
      });

      // ── 折叠分段 ──
      form.querySelectorAll('.section-header').forEach((h) => {
        h.addEventListener('click', () => {
          const sec = document.getElementById(h.dataset.toggle);
          if (sec) sec.classList.toggle('open');
        });
      });

      // ── 学校模糊搜索 ──
      function matchSchools(kw) {
        if (!kw) return [];
        const chars = [...kw];
        const scored = SCHOOLS.map((s) => {
          if (s.includes(kw)) return { s, order: 0 };
          if (chars.every((c) => s.includes(c))) return { s, order: 1 };
          return null;
        }).filter(Boolean).sort((a, b) => a.order - b.order);
        return scored.map((x) => x.s).slice(0, 8);
      }
      function highlight(s, kw) {
        const i = s.indexOf(kw);
        if (i >= 0) return esc(s.slice(0, i)) + '<mark>' + esc(kw) + '</mark>' + esc(s.slice(i + kw.length));
        return esc(s);
      }
      function renderDrop(list) {
        if (!list.length) { schoolDrop.innerHTML = ''; schoolDrop.classList.remove('open'); return; }
        const kw = schoolInput.value.trim();
        schoolDrop.innerHTML = list.map((s) =>
          `<button type="button" class="school-item" data-school="${esc(s)}">${highlight(s, kw)}</button>`
        ).join('');
        schoolDrop.classList.add('open');
      }
      schoolInput.addEventListener('input', () => { renderDrop(matchSchools(schoolInput.value.trim())); schoolGroup.classList.remove('err'); updateProgress(); });
      schoolInput.addEventListener('focus', () => { if (schoolInput.value.trim()) renderDrop(matchSchools(schoolInput.value.trim())); });
      schoolInput.addEventListener('keydown', (e) => { if (e.key === 'Escape') schoolDrop.classList.remove('open'); if (e.key === 'Enter') { e.preventDefault(); schoolDrop.classList.remove('open'); } });
      schoolInput.addEventListener('blur', () => setTimeout(() => schoolDrop.classList.remove('open'), 150));
      schoolDrop.addEventListener('mousedown', (e) => {
        const item = e.target.closest('.school-item');
        if (!item) return;
        e.preventDefault();
        schoolInput.value = item.dataset.school;
        edited = true;
        schoolDrop.classList.remove('open');
        schoolGroup.classList.remove('err');
        updateProgress();
      });
      majorInput.addEventListener('input', () => { majorGroup.classList.remove('err'); updateProgress(); });

      // ── chips 切换（事件委托，动态追问组也能响应）──
      form.addEventListener('click', (e) => {
        const btn = e.target.closest('.chip-opt');
        if (!btn) return;
        if (btn.hasAttribute('data-other-toggle')) return;
        const group = btn.closest('.chip-select');
        if (!group) return;
        const name = group.dataset.group;
        const isSingle = group.dataset.single === '1';
        if (name === 'time_commitment' && btn.classList.contains('on')) btn.classList.remove('on');
        else if (isSingle) { group.querySelectorAll('.chip-opt').forEach((b) => b.classList.remove('on')); btn.classList.add('on'); }
        else { btn.classList.toggle('on'); }
        if (name === 'education_level') {
          const grade = currentGrade();
          const prefix = { '硕士': '研', '博士': '博' }[btn.dataset.value] || '大';
          refreshGrades(grade.startsWith(prefix) && !(btn.dataset.value === '专科（高职）' && grade === '大四') ? grade : '');
        }
        if (name === 'grade') gradeGroup.classList.remove('err');
        if (name === 'skills') {
          for (const [skill, answers] of collectFollowups()) followupDraft.set(skill, answers);
          renderFollowups();
        }
        updateProgress();
      });

      function selectedOfOtherGrade(grade) {
        // 旧画像中的大五等年级统一显示为其他，保留原值供再次保存。
        return gradeGroup.querySelector('.on')?.dataset.value === '其他' ? grade : '其他';
      }

      function currentGrade() {
        const selected = selectedOf('grade')[0] || '';
        return selected === '其他' ? otherGrade : selected;
      }

      function refreshGrades(grade = '') {
        grade = grade || '';
        gradeGroup.querySelector('.chip-select').outerHTML = gradeChips(selectedOf('education_level')[0], grade);
        otherGrade = selectedOfOtherGrade(grade);
        levelGroup.classList.remove('err');
        gradeGroup.classList.remove('err');
      }

      // ── 清空 / 恢复草稿 ──
      root.querySelector('#clearBtn').addEventListener('click', () => {
        schoolInput.value = ''; majorInput.value = '';
        form.querySelectorAll('.chip-opt.on').forEach((b) => b.classList.remove('on'));
        customSkills = [];
        customSkillInput.value = '';
        setOtherExpanded(customSkillInput.parentElement, false);
        restoreOther(goalOtherInput, [], GOALS);
        restoreOther(interestOtherInput, [], INTERESTS);
        refreshGrades();
        followupDraft.clear();
        renderCustom();
        renderFollowups();
        schoolGroup.classList.remove('err'); majorGroup.classList.remove('err'); gradeGroup.classList.remove('err');
        updateProgress();
        toast('已清空');
      });
      root.querySelector('#draftBtn').addEventListener('click', () => {
        const d = store.profile;
        if (!d) { toast('还没有可恢复的草稿', 'err'); return; }
        schoolInput.value = d.school || '';
        majorInput.value = d.major || '';
        setChips('education_level', [d.education_level === '专科' ? LEVELS[0] : d.education_level]);
        setChips('time_commitment', [d.time_commitment]);
        refreshGrades(d.grade);
        setChips('skills', d.skills || []);
        setChips('goals', d.goals || []);
        setChips('interests', d.interests || []);
        restoreOther(goalOtherInput, d.goals, GOALS);
        restoreOther(interestOtherInput, d.interests, INTERESTS);
        customSkills = [...(d.customSkills || [])];
        customSkillInput.value = '';
        setOtherExpanded(customSkillInput.parentElement, false);
        followupDraft = new Map(Object.entries(d.followups || {}));
        renderCustom();
        renderFollowups();
        updateProgress();
        toast('已恢复草稿');
      });

      // ── 提交 ──
      function updateActionButtons() {
        const save = root.querySelector('#saveProfile');
        const research = root.querySelector('#startResearch');
        if (!save || !research) return;
        save.disabled = research.disabled = Boolean(activeAction);
        save.textContent = activeAction === 'save' ? '正在保存…' : '保存画像';
        research.textContent = activeAction === 'research' ? '正在提交…' : '🔍 开始调研 →';
      }

      async function saveProfile(startResearch) {
        if (activeAction) return;
        const school = schoolInput.value.trim();
        const major = majorInput.value.trim();
        const education_level = selectedOf('education_level')[0] || '';
        const time_commitment = selectedOf('time_commitment')[0] || '';
        const grade = currentGrade();
        const skills = [...new Set([...selectedOf('skills'), ...customSkills])];
        const goals = choicesWithOther('goals', goalOtherInput);
        const interests = choicesWithOther('interests', interestOtherInput);
        const followups = Object.fromEntries(collectFollowups().filter(([, answers]) => answers.length));

        schoolGroup.classList.toggle('err', startResearch && !school);
        majorGroup.classList.toggle('err', startResearch && !major);
        gradeGroup.classList.toggle('err', startResearch && !grade);
        const needsLevel = !legacy && !education_level;
        levelGroup.classList.toggle('err', startResearch && needsLevel);
        if (startResearch && (!school || !major || !grade || needsLevel)) {
          toast('请补充标红的必填项', 'err');
          const firstErr = form.querySelector('.form-group.err');
          if (firstErr) firstErr.scrollIntoView({ block: 'center', behavior: 'smooth' });
          return;
        }

        const profileData = { school, major, grade, ...(legacy && !education_level ? {} : { education_level }), time_commitment, skills, goals, interests, customSkills, followups };
        const token = store.token;
        const page = location.hash;
        activeAction = startResearch ? 'research' : 'save';
        updateActionButtons();

        try {
          store.setProfile(profileData); // 本地先存一份，云端失败也有草稿
          if (token && token !== 'demo-token') {
            const res = await put('/api/profile', { profile: profileData });
            if (res.ok) {
              toast('画像已保存到云端');
            } else {
              toast('已保存到本机，但云端同步失败：' + res.error, 'err');
            }
          } else {
            toast('画像已保存在本机');
          }

          if (!startResearch || location.hash !== page || store.token !== token) return;
          const matchRes = await submitMatch(profileData);
          if (location.hash !== page || store.token !== token) return;
          if (!matchRes.ok || !matchRes.data?.task_id) {
            toast('提交调研失败：' + (matchRes.error || '没有拿到任务编号'), 'err');
            return;
          }
          go('/match', { task_id: matchRes.data.task_id });
        } finally {
          activeAction = '';
          updateActionButtons();
        }
      }

      root.querySelector('#saveProfile').addEventListener('click', () => saveProfile(false));
      form.addEventListener('submit', (e) => {
        e.preventDefault();
        saveProfile(true);
      });

      renderCustom();
      renderFollowups();
      updateProgress();
      updateActionButtons();

      // ── 登录态下从云端拉画像（换电脑登录画像不丢）──
      async function loadCloudProfile() {
        const token = store.token;
        if (!token || token === 'demo-token') return;
        // 本地已有画像就不再拉云端：登录/上次同步已写入 store，
        // 若此时再 setProfile 会触发 emit→render→loadCloudProfile 无限重渲染。
        if (store.profile && typeof store.profile === 'object' && Object.keys(store.profile).length) return;
        const res = await get('/api/profile');
        if (!res.ok || !form.isConnected || edited || store.token !== token) return;
        const cp = res.data && res.data.profile;
        if (!cp || typeof cp !== 'object') return;
        store.setProfile(cp);
      }
      loadCloudProfile();
    },
  };
}
