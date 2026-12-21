import { get, put, del } from './client.js';
import { store } from '../store.js';

let session, items = [], loaded = false, loading;
export const cloudEnabled = () => Boolean(store.token && store.token !== 'demo-token');

function checkSession() {
  if (session !== store.token) {
    session = store.token;
    items = [];
    loaded = false;
    loading = null;
  }
}
export function accountItems() { checkSession(); return items; }
export function needsLoad() { checkSession(); return cloudEnabled() && !loaded; }
export function refreshOnEntry() { loaded = false; }

export async function loadAccountPlans() {
  checkSession();
  if (loading) return loading;
  const token = session;
  const promise = get('/api/plans').then(res => {
    if (store.token !== token) return;
    if (!res.ok) throw new Error(res.error);
    items = res.data.items;
    loaded = true;
  });
  loading = promise;
  try { await promise; } finally { if (loading === promise) loading = null; }
}

export async function savePlan(plan) {
  if (!cloudEnabled()) { store.addPlan(plan); return; }
  checkSession();
  const token = session;
  const res = await put('/api/plans/' + encodeURIComponent(plan.id), plan);
  if (store.token !== token) throw new Error('账号已切换');
  if (!res.ok) throw new Error(res.error);
  items = [res.data.plan, ...items.filter(p => String(p.id) !== String(plan.id))];
  store.emit();
}

export async function removeSavedPlan(id) {
  if (!cloudEnabled()) { store.removePlan(id); return; }
  const token = store.token;
  const res = await del('/api/plans/' + encodeURIComponent(id));
  if (store.token !== token) throw new Error('账号已切换');
  if (!res.ok) throw new Error(res.error);
  items = items.filter(p => String(p.id) !== String(id));
}

let importingToken;
export async function importLocalPlans(plans) {
  if (importingToken === store.token) return;
  const token = store.token;
  importingToken = token;
  try {
    await importForAccount(plans, token);
  } finally {
    if (importingToken === token) importingToken = undefined;
  }
}

async function importForAccount(plans, token) {
  for (const plan of plans) {
    if (store.token !== token) return;
    const url = '/api/plans/' + encodeURIComponent(plan.id) + '?only_if_missing=true';
    const res = await put(url, plan);
    if (store.token !== token) return;
    if (!res.ok) {
      refreshOnEntry();
      store.emit();
      throw new Error(res.error);
    }
    store.removePlan(plan.id);
  }
  refreshOnEntry();
  store.emit();
}
