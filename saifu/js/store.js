/**
 * store.js — 全局状态
 * 用户态 / 画像 / 规划列表。内存为主，localStorage 只做刷新后的镜像。
 */

const K = {
  token: 'saifu_token',
  user: 'saifu_user',
  profile: 'saifu_profile',
  plans: 'saifu_plans',
};

function read(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch (e) {
    return fallback;
  }
}

function write(key, value) {
  try {
    if (value === null || value === undefined) localStorage.removeItem(key);
    else localStorage.setItem(key, JSON.stringify(value));
  } catch (e) { /* 隐私模式下不可用，忽略 */ }
}

const listeners = new Set();

export const store = {
  token: read(K.token, '') || '',
  user: read(K.user, null),
  profile: read(K.profile, null),
  plans: read(K.plans, []),

  get isLoggedIn() {
    return !!this.token;
  },

  /** 登录成功后写入：token + 用户信息 */
  signIn(token, user) {
    const previousName = this.user?.username;
    const nextName = user?.username;
    if (previousName && previousName !== nextName) {
      write(K.plans + ':' + previousName, this.plans);
      this.plans = [];
    }
    if (nextName) {
      const archived = read(K.plans + ':' + nextName, []);
      const ids = new Set(this.plans.map(p => String(p.id)));
      this.plans = [...this.plans, ...archived.filter(p => !ids.has(String(p.id)))];
      write(K.plans, this.plans);
      write(K.plans + ':' + nextName, null);
    }
    this.token = token || '';
    this.user = user || null;
    write(K.token, this.token);
    write(K.user, this.user);
    this.emit();
  },

  /** 退出：清 token 与本地画像缓存，云端画像保留（下次登录再拉） */
  signOut() {
    if (this.user?.username && this.plans.length) {
      write(K.plans + ':' + this.user.username, this.plans);
    }
    this.token = '';
    this.user = null;
    this.profile = null;
    this.plans = [];
    write(K.token, null);
    write(K.user, null);
    write(K.profile, null);
    write(K.plans, null);
    this.emit();
  },

  setProfile(profile) {
    this.profile = profile || null;
    write(K.profile, this.profile);
    this.emit();
  },

  /** 保存 / 更新一条规划（按竞赛 id 去重，最新在前） */
  addPlan(plan) {
    const list = this.plans.filter((p) => String(p.id) !== String(plan.id));
    list.unshift(plan);
    this.plans = list;
    write(K.plans, list);
    this.emit();
  },

  removePlan(id) {
    this.plans = this.plans.filter((p) => String(p.id) !== String(id));
    write(K.plans, this.plans);
    this.emit();
  },

  getPlan(id) {
    return this.plans.find((p) => String(p.id) === String(id)) || null;
  },

  /** 有画像 = 至少填了学校或专业，用来决定首页是否显示「继续规划」 */
  get hasProfile() {
    const p = this.profile;
    if (!p) return false;
    return !!(String(p.school || '').trim() || String(p.major || '').trim());
  },

  onChange(fn) {
    listeners.add(fn);
    return () => listeners.delete(fn);
  },

  emit() {
    listeners.forEach((fn) => {
      try { fn(this); } catch (e) { console.error(e); }
    });
  },
};
