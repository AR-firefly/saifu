/**
 * api/match.js — 匹配任务提交
 * 画像页提交在读信息、时间偏好和可选技能追问；任务编号用于结果页轮询。
 */

import { API_BASE, get, post } from './client.js';
import { store } from '../store.js';

export const MATCH_POLL_INTERVAL_MS = 2000;
export const MATCH_POLL_TIMEOUT_MS = 10 * 60 * 1000;

function asList(value) {
  if (Array.isArray(value)) return value.map((v) => String(v).trim()).filter(Boolean);
  if (typeof value === 'string') return value.trim() ? [value.trim()] : [];
  return [];
}

export function buildMatchPayload(profile = {}) {
  const p = profile || {};
  return {
    school: String(p.school || '').trim(),
    major: String(p.major || '').trim(),
    grade: String(p.grade || '').trim(),
    education_level: String(p.education_level || '').trim(),
    time_commitment: String(p.time_commitment || '').trim(),
    skills: asList(p.skills),
    goal: asList(p.goal ?? p.goals),
    interest: asList(p.interest ?? p.interests),
    ...(Object.keys(p.followups || {}).length ? { followups: p.followups } : {}),
  };
}

let guestId;
function matchOptions() {
  if (store.token && store.token !== 'demo-token') return {};
  if (!guestId) {
    try { guestId = localStorage.getItem('saifu_match_guest'); } catch {}
    if (!guestId) guestId = crypto.randomUUID();
    try { localStorage.setItem('saifu_match_guest', guestId); } catch {}
  }
  return { auth: false, headers: { 'X-Saifu-Guest': guestId } };
}

export async function submitMatch(profile) {
  const result = await post('/api/matches', buildMatchPayload(profile), matchOptions());
  if (result.ok) window.dispatchEvent(new Event('saifu-match-submitted'));
  return result;
}

export function listMatchHistory() {
  return get('/api/matches', matchOptions());
}

export function getMatchTask(taskId) {
  const legacy = /^[\da-f]{8}$/i.test(taskId);
  return get((legacy ? '/api/match/' : '/api/matches/') + encodeURIComponent(taskId), legacy ? {} : matchOptions());
}

async function* streamUpdates(taskId, signal) {
  const legacy = /^[\da-f]{8}$/i.test(taskId);
  const path = legacy ? '/api/match/' : '/api/matches/';
  const headers = { ...matchOptions().headers, Accept: 'text/event-stream' };
  if (store.token && store.token !== 'demo-token') headers.Authorization = 'Bearer ' + store.token;
  const response = await fetch(API_BASE + path + encodeURIComponent(taskId) + '/stream', { headers, signal });
  if (!response.ok || !response.body) throw new Error('进度连接暂不可用');
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = '';
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) return;
      buffer += value;
      let end;
      while ((end = buffer.indexOf('\n\n')) >= 0) {
        const frame = buffer.slice(0, end);
        buffer = buffer.slice(end + 2);
        if (frame.startsWith('data:')) yield JSON.parse(frame.slice(5));
      }
    }
  } finally { await reader.cancel().catch(() => {}); }
}

function abortError() {
  const err = new Error('请求已取消');
  err.name = 'AbortError';
  return err;
}

function wait(ms, signal) {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      signal?.removeEventListener('abort', onAbort);
      resolve();
    }, ms);
    function onAbort() {
      clearTimeout(timer);
      reject(abortError());
    }
    signal?.addEventListener('abort', onAbort, { once: true });
  });
}

/**
 * 轮询匹配任务直到 done / error / 超时；离开页面后用 AbortSignal 停止。
 * 成功返回服务端 task.result；失败抛出带中文 message 的 Error。
 */
export async function pollMatchTask(taskId, {
  onStatus,
  signal,
  intervalMs = MATCH_POLL_INTERVAL_MS,
  timeoutMs = MATCH_POLL_TIMEOUT_MS,
  getTask = getMatchTask,
} = {}) {
  const startedAt = Date.now();
  const ctrl = new AbortController();
  const cancel = () => ctrl.abort();
  signal?.addEventListener('abort', cancel, { once: true });
  const timer = setTimeout(cancel, timeoutMs);
  let stream = getTask === getMatchTask ? streamUpdates(taskId, ctrl.signal) : null;
  let delay = intervalMs;
  try {
    for (;;) {
      if (signal?.aborted) throw abortError();
      let res;
      if (stream) {
        try {
          const update = await stream.next();
          if (!update.done) res = { ok: true, data: update.value };
        } catch { /* 连接中断后通过任务详情恢复 */ }
        if (!res) stream = null;
      }
      if (signal?.aborted) throw abortError();
      if (Date.now() - startedAt >= timeoutMs) {
        const err = new Error('调研等待超时，请重试');
        err.code = 'POLL_TIMEOUT';
        throw err;
      }
      if (!res) res = await getTask(taskId);
      if (signal?.aborted) throw abortError();
      if (!res.ok && !stream && (res.status === 0 || res.status >= 500)) {
        await wait(delay, signal);
        delay = Math.min(10000, delay * 1.5);
        continue;
      }
      if (!res.ok) {
        const err = new Error(res.error || '获取调研进度失败，请重试');
        err.code = 'REQUEST_FAILED';
        throw err;
      }

      const data = res.data || {};
      if (typeof onStatus === 'function') onStatus(data);

      if (data.status === 'error' || data.status === 'interrupted') {
        const err = new Error(data.error || '调研失败，请重试');
        err.code = 'TASK_ERROR';
        throw err;
      }
      if (data.status === 'not_found') {
        const err = new Error(data.error || '任务不存在或已过期，请重新调研');
        err.code = 'TASK_NOT_FOUND';
        throw err;
      }
      if (data.status === 'done') return data.result ?? null;

      if (!stream) {
        await wait(delay, signal);
        delay = Math.min(10000, delay * 1.5);
      }
    }
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener('abort', cancel);
    cancel();
    await stream?.return();
  }
}
