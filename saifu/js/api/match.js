/**
 * api/match.js — 匹配任务提交
 * 画像页提交六个基础字段和可选技能追问；任务编号用于结果页轮询。
 */

import { get, post } from './client.js';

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
    skills: asList(p.skills),
    goal: asList(p.goal ?? p.goals),
    interest: asList(p.interest ?? p.interests),
    ...(Object.keys(p.followups || {}).length ? { followups: p.followups } : {}),
  };
}

export function submitMatch(profile) {
  return post('/api/match', buildMatchPayload(profile));
}

export function getMatchTask(taskId) {
  return get('/api/match/' + encodeURIComponent(taskId));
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
  for (;;) {
    if (signal?.aborted) throw abortError();
    const res = await getTask(taskId);
    if (signal?.aborted) throw abortError();
    if (!res.ok) {
      const err = new Error(res.error || '获取调研进度失败，请重试');
      err.code = 'REQUEST_FAILED';
      throw err;
    }

    const data = res.data || {};
    if (data.status === 'error') {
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

    if (typeof onStatus === 'function') onStatus(data);
    if (Date.now() - startedAt >= timeoutMs) {
      const err = new Error('调研等待超时，请重试');
      err.code = 'POLL_TIMEOUT';
      throw err;
    }
    await wait(intervalMs, signal);
  }
}
