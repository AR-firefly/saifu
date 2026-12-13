/**
 * pages/matchResult.js — P4 AI 调研结果
 *
 * 前端架构版：页面结构 + 纯前端交互已就位，数据用本地 mock 跑通。
 * 后端就绪后替换 runMatch()（见下注释），结果结构保持 { open, closed }，
 * 卡片复用 competitionCard（已支持 score 匹配度 + 金银铜顶边）。
 */

import { all } from '../api/competitions.js';
import { competitionCard, bindCards } from '../components/competitionCard.js';
import { toast } from '../components/toast.js';
import { store } from '../store.js';
import { go } from '../router.js';

/** 确定性伪随机：同一画像 + 同一竞赛，分数稳定，刷新不乱跳 */
function scoreOf(id, profile) {
  let h = Number(id) * 31;
  for (const k of ['school', 'major', 'grade']) {
    h += String(profile?.[k] || '').split('').reduce((a, ch) => a + ch.charCodeAt(0), 0);
  }
  h += (profile?.skills?.length || 0) * 17 + (profile?.interests?.length || 0) * 11;
  return 62 + (h % 36); // 62 ~ 97
}

/**
 * mock 调研：模拟「POST /api/match 提交画像 → 轮询 GET /api/match/{task_id}」。
 * TODO 后端就绪：把本函数换成真实提交 + 轮询，最终 resolve({ open:[], closed:[] })。
 */
function runMatch(profile) {
  return new Promise((resolve) => {
    setTimeout(() => {
      const items = all().slice(0, 12).map((c) => ({
        ...c,
        score: scoreOf(c.id, profile),
        // 真实「可报名 / 已截止」由后端按报名时间判断，这里 mock：前 8 项可报名
        status: Number(c.id) <= 8 ? 'open' : 'closed',
      }));
      items.sort((a, b) => b.score - a.score);
      resolve({
        open: items.filter((c) => c.status === 'open'),
        closed: items.filter((c) => c.status === 'closed'),
      });
    }, 1200);
  });
}

function sectionHTML(title, list) {
  return `<div class="match-section">
    <h2 class="match-section-title">${title} <span class="match-count">${list.length} 项</span></h2>
    <div class="comp-grid">${list.map((c) => competitionCard(c, { score: c.score })).join('')}</div>
  </div>`;
}

export default function matchResult() {
  const profile = store.profile || {};

  return {
    title: 'AI 调研结果',
    nav: 'match',
    html: `<div class="page">
  <div class="page-head">
    <h1>🎯 AI 调研结果</h1>
    <p>根据你的画像，AI 挑出了适合你的竞赛，按「可报名 / 已截止」分类展示。</p>
  </div>

  <div class="match-loading" id="matchLoading">
    <div class="spinner"></div>
    <p id="matchStatus">AI 正在调研你的画像…</p>
  </div>

  <div class="match-error" id="matchError" hidden>
    <div class="empty">
      <div class="empty-icon">⚠️</div>
      <h3>调研出错了</h3>
      <p>可能是网络或服务暂时不可用，重试一次试试。</p>
      <button class="btn btn-primary" id="retryBtn" type="button">重新调研</button>
    </div>
  </div>

  <div class="match-result" id="matchResult" hidden></div>
</div>`,

    after(root) {
      const loading = root.querySelector('#matchLoading');
      const status = root.querySelector('#matchStatus');
      const errorBox = root.querySelector('#matchError');
      const resultBox = root.querySelector('#matchResult');
      const retryBtn = root.querySelector('#retryBtn');

      function renderResult(data) {
        const open = data.open || [];
        const closed = data.closed || [];
        const merged = [...open, ...closed];
        resultBox.innerHTML =
          sectionHTML('✅ 可报名', open) +
          sectionHTML('⏸️ 已截止', closed);
        bindCards(resultBox, {
          onDetail: (id) => go('/competitions/' + id),
          onPlan: (id) => {
            if (!store.isLoggedIn) {
              toast('先登录再生成规划');
              go('/login', { next: '#/match' });
              return;
            }
            const c = merged.find((x) => String(x.id) === String(id));
            go('/plans/' + id, c ? { name: c.name } : {});
          },
        });
        loading.hidden = true;
        errorBox.hidden = true;
        resultBox.hidden = false;
      }

      function run() {
        loading.hidden = false;
        errorBox.hidden = true;
        resultBox.hidden = true;
        status.textContent = 'AI 正在调研你的画像…';
        const t1 = setTimeout(() => { status.textContent = '正在排队，预计 30~60 秒…'; }, 600);
        runMatch(profile)
          .then((data) => { clearTimeout(t1); renderResult(data); })
          .catch(() => {
            clearTimeout(t1);
            loading.hidden = true;
            errorBox.hidden = false;
            resultBox.hidden = true;
            toast('调研失败，请重试', 'err');
          });
      }

      retryBtn.addEventListener('click', run);
      run();
    },
  };
}
