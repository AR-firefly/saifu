/**
 * router.js — hash 路由
 * 用 #/xxx 而不是 history 路由：静态托管（Vercel / GitHub Pages）不用配 rewrite，刷新不会 404。
 */

/** '#/competitions/12?q=数模' → { path:'/competitions/12', query:{q:'数模'} } */
export function parseHash() {
  const raw = String(location.hash || '').replace(/^#/, '') || '/';
  const cut = raw.indexOf('?');
  const path = (cut >= 0 ? raw.slice(0, cut) : raw) || '/';
  const query = {};
  if (cut >= 0) {
    new URLSearchParams(raw.slice(cut + 1)).forEach((v, k) => { query[k] = v; });
  }
  return { path, query: query, raw };
}

/** 把路径按路由表匹配成 { route, params } */
export function matchRoute(routes, path) {
  const segs = path.split('/').filter(Boolean);
  for (const route of routes) {
    const rsegs = route.path.split('/').filter(Boolean);
    if (rsegs.length !== segs.length) continue;
    const params = {};
    let ok = true;
    for (let i = 0; i < rsegs.length; i++) {
      if (rsegs[i][0] === ':') {
        params[rsegs[i].slice(1)] = decodeURIComponent(segs[i]);
      } else if (rsegs[i] !== segs[i]) {
        ok = false;
        break;
      }
    }
    if (ok) return { route, params };
  }
  return null;
}

/** 生成带 query 的 hash */
export function buildHash(path, query) {
  const qs = new URLSearchParams(query || {}).toString();
  return '#' + path + (qs ? '?' + qs : '');
}

export function go(path, query) {
  const h = buildHash(path, query);
  if (location.hash === h) {
    // 同一个 hash 不会触发 hashchange，手动通知一次
    window.dispatchEvent(new HashChangeEvent('hashchange'));
  } else {
    location.hash = h;
  }
}
