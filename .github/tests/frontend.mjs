import assert from 'node:assert/strict';
import { test } from 'node:test';

globalThis.location = {hostname: 'localhost'};
globalThis.localStorage = {
  values: new Map(),
  getItem(k) { return this.values.get(k) ?? null; },
  setItem(k, v) { this.values.set(k, v); },
  removeItem(k) { this.values.delete(k); },
};
const {store} = await import('../../saifu/js/store.js');
const plans = await import('../../saifu/js/api/savedPlans.js');
const {pollMatchTask} = await import('../../saifu/js/api/match.js');

test('cloud plans reload across sessions and keep failed local imports retryable', async () => {
  const plan = {id:'5', name:'数模', source:'api'};
  store.signIn('alice', {username:'alice'});
  store.addPlan(plan);
  globalThis.fetch = async () => Response.json({}, {status:503});
  await assert.rejects(plans.importLocalPlans([plan]));
  assert.equal(store.getPlan('5').name, plan.name);
  store.signOut();
  store.signIn('bob', {username:'bob'});
  assert.equal(store.getPlan('5'), null);
  store.signOut();
  store.signIn('alice', {username:'alice'});
  assert.equal(store.getPlan('5').name, plan.name);
  globalThis.fetch = async (url, init) => {
    assert.equal(init.headers.Authorization, 'Bearer alice');
    if (init.method === 'PUT') assert.match(url, /only_if_missing=true/);
    return Response.json({items:[plan]});
  };
  await plans.importLocalPlans([plan]);
  assert.equal(store.getPlan('5'), null);
  await plans.loadAccountPlans();
  assert.deepEqual(plans.accountItems(), [plan]);
  store.signOut();
  store.signIn('bob', {username:'bob'});
  assert.deepEqual(plans.accountItems(), []);
  assert.equal(plans.needsLoad(), true);
});

test('match stream uses account headers and falls back on interruption', async () => {
  const states = [];
  globalThis.fetch = async (url, init) => {
    assert.equal(init.headers.Authorization, 'Bearer bob');
    if (url.endsWith('/stream')) return new Response('data: {"status":"processing"}\n\n');
    return Response.json({status:'done', result:{count:2}});
  };
  const result = await pollMatchTask('account-task', {onStatus:s => states.push(s.status)});
  assert.deepEqual(states, ['processing', 'done']);
  assert.equal(result.count, 2);
});

test('集创赛在列表和规划中使用相同的截止日状态', async (t) => {
  globalThis.window = new EventTarget();
  const {default: planPage} = await import('../../saifu/js/pages/plan.js');
  const {competitionCard} = await import('../../saifu/js/components/competitionCard.js');
  const {byId} = await import('../../saifu/js/api/competitions.js');
  const entry = byId(31);
  store.signIn('demo-token', {username:'测试'});
  store.addPlan({id:31, name:entry.name, source:'api', flow:{steps:[]},
    timeFit:{status:'unknown'}, learningPath:[{}], weeklyPlan:[]});
  const clock = t.mock.method(Date, 'now');
  for (const [instant, label] of [
    ['2027-03-05T23:59:59+08:00', '🟡 开放时间待确认'],
    ['2027-03-06T00:00:00+08:00', '⚪ 已截止'],
  ]) {
    clock.mock.mockImplementation(() => Date.parse(instant));
    const html = planPage({params:{id:'31'}}).html;
    assert.ok(competitionCard(entry).includes(label));
    assert.ok(html.includes('报名：' + label));
    assert.ok(html.includes('2027-03-05'));
    assert.ok(!html.includes('可报名至'));
  }
});
