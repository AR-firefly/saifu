/**
 * api/client.js — 统一的请求出口
 * 只做三件事：拼 base、带 token、把错误统一成 { ok, data, error }。
 * 页面层永远不用自己判断 HTTP 状态码。
 */

const IS_LOCAL = ['localhost', '127.0.0.1', '::1'].includes(location.hostname);

/** 后端地址：本地默认 8010（本机 8000 常被其他程序占用），线上走 Render */
export const API_BASE = IS_LOCAL
  ? (localStorage.getItem('saifu_api_base') || 'http://127.0.0.1:8010')
  : 'https://saifu-backend-pk86.onrender.com';

/** Java 后端（登录/注册/画像云存储）。线上走 Render 的 Java 服务 */
export const JAVA_API_BASE = IS_LOCAL
  ? (localStorage.getItem('saifu_java_api_base') || 'http://127.0.0.1:8080')
  : 'https://saifu-java.onrender.com';

/** 按路径分流：登录/注册/画像走 Java，其余走 Python */
function baseFor(path) {
  return isAccountPath(path) ? JAVA_API_BASE : API_BASE;
}

function isAccountPath(path) {
  return path.startsWith('/api/auth/') || path.startsWith('/api/profile');
}

const TIMEOUT = 60000;
const ACCOUNT_TIMEOUT = 100000;

/**
 * @param {string} path 以 / 开头，如 '/api/competitions'
 * @param {object} opts { method, body, auth }
 */
export async function request(path, opts = {}) {
  const accountRequest = isAccountPath(path);
  const { method = 'GET', body, auth = true, timeout = accountRequest && !IS_LOCAL ? ACCOUNT_TIMEOUT : TIMEOUT } = opts;

  const headers = { Accept: 'application/json', ...opts.headers };
  if (body !== undefined) headers['Content-Type'] = 'application/json';

  if (auth) {
    const token = JSON.parse(localStorage.getItem('saifu_token') || '""');
    if (token) headers.Authorization = 'Bearer ' + token;
  }

  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeout);

  try {
    const resp = await fetch(baseFor(path) + path, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: ctrl.signal,
    });

    const text = await resp.text();
    let data = null;
    try { data = text ? JSON.parse(text) : null; } catch (e) { data = { raw: text }; }

    if (!resp.ok) {
      const gatewayError = accountRequest && [502, 503, 504].includes(resp.status);
      const msg = gatewayError
        ? '账号服务暂不可用（HTTP ' + resp.status + '），请稍后重试'
        : (data && (data.detail || data.error || data.message)) || ('请求失败（' + resp.status + '）');
      return { ok: false, status: resp.status, data: null, error: typeof msg === 'string' ? msg : '请求失败' };
    }

    // 业务层失败：后端习惯用 success:false 表达
    if (data && data.success === false) {
      return { ok: false, status: resp.status, data: null, error: data.error || data.detail || '操作失败' };
    }

    if (accountRequest && data?.success !== true) {
      return { ok: false, status: resp.status, data: null, error: '账号服务返回异常，请稍后重试' };
    }

    return { ok: true, status: resp.status, data, error: '' };
  } catch (e) {
    const aborted = e && e.name === 'AbortError';
    let message = aborted ? '请求超时，服务可能正在冷启动，稍后重试' : '网络不通，检查后端是否已启动';
    if (accountRequest) {
      if (aborted) {
        message = IS_LOCAL ? '本地账号服务响应超时，请稍后重试' : '账号服务响应超时，可能正在启动，请稍后重试';
      } else {
        message = IS_LOCAL ? '无法连接本地账号服务，请检查 Java 服务地址和端口' : '无法连接账号服务，请检查网络后重试';
      }
    }
    return {
      ok: false,
      status: 0,
      data: null,
      error: message,
    };
  } finally {
    clearTimeout(timer);
  }
}

export const get = (path, opts) => request(path, { ...opts, method: 'GET' });
export const post = (path, body, opts) => request(path, { ...opts, method: 'POST', body });
export const put = (path, body, opts) => request(path, { ...opts, method: 'PUT', body });
export const del = (path, opts) => request(path, { ...opts, method: 'DELETE' });
