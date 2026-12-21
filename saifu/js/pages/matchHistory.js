import { esc } from '../components/competitionCard.js';

const labels = { queued: '排队中', processing: '调研中', done: '已完成', error: '失败', interrupted: '已中断' };

export function renderMatchHistory(records) {
  if (!records.length) return '<p class="muted">还没有调研记录。提交画像后，本次调研会出现在这里。</p>';
  return records.map((record) => {
    const status = labels[record.status] || '未知状态';
    const date = new Date(record.created_at * 1000).toLocaleString('zh-CN', { hour12: false });
    const { school, major, education_level, grade, time_commitment } = record.profile || {};
    const snapshot = [school, major, education_level, grade, time_commitment].filter(Boolean).join(' · ');
    const summary = status + (record.status === 'done' ? ` · ${record.count} 条推荐` : '');
    return `<a class="match-history-row" href="#/match?task_id=${encodeURIComponent(record.task_id)}">
      <strong>${esc(date)}</strong><span>${esc(snapshot)}</span><span>${esc(summary)}</span>
    </a>`;
  }).join('');
}

export default function matchHistory() {
  return { title: '我的匹配', nav: 'match', html: `<div class="page">
    <div class="page-head"><h1>我的匹配</h1><p>查看每次调研的进度和结果。</p></div>
    <p><a class="btn btn-primary" href="#/profile">开始新调研</a></p>
    <div id="matchPreview"></div>
    <div class="match-history" id="matchHistory" aria-live="polite">正在读取调研记录…</div>
  </div>` };
}
