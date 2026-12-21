/**
 * api/competitions.js — 竞赛知识库（前端本地）
 *
 * 为什么走本地而不是 GET /api/competitions：
 *   1. 需求表 F29 备注本身就是建议「前端本地过滤，84 项小」；
 *   2. 后端接口只返回 9 个字段，详情页要的 full_name / work_type / side_events
 *      它根本不吐，走本地就不用等后端改接口；
 *   3. 搜索变成 0 请求、0 延迟。
 * 数据来源：backend/data/84项A类竞赛知识库.json → js/data/competitions.js
 */

import { COMPETITIONS as records } from '../data/competitions.js';
import { EDUCATION } from '../data/education.js';

const COMPETITIONS = records.map(c => ({ ...c, education_label: EDUCATION[c.id] }));

/** 别名/简称里的分隔符，统一切开当独立关键词 */
const SEP = /[;；、,，/|]/;

const INDEX = COMPETITIONS.map((c) => {
  const aliases = String(c.alt_name || '')
    .split(SEP)
    .map((s) => s.trim())
    .filter(Boolean);
  return {
    c,
    aliases,
    hay: [c.name, c.full_name, ...aliases].join(' ').toLowerCase(),
  };
});

export function all() {
  return COMPETITIONS;
}

export function count() {
  return COMPETITIONS.length;
}

export function byId(id) {
  const n = Number(id);
  return COMPETITIONS.find((c) => Number(c.id) === n) || null;
}

/**
 * 关键词模糊过滤：按名称 / 全称 / 简称 / 别名。
 * 空格分隔的多个词是「都要命中」，任一命中即返回。
 */
export function search(keyword) {
  const kw = String(keyword || '').trim().toLowerCase();
  if (!kw) return COMPETITIONS;

  const words = kw.split(/\s+/).filter(Boolean);
  return INDEX
    .filter((row) => words.every((w) => row.hay.includes(w)))
    .map((row) => row.c);
}

/** 数据完整度统计 — 用来在页面上如实提示「哪些字段还没补」 */
export function coverage() {
  const total = COMPETITIONS.length || 1;
  const filled = (k) => COMPETITIONS.filter((c) => String(c[k] || '').trim()).length;
  return {
    total: COMPETITIONS.length,
    fee: filled('fee'),
    form: filled('form'),
    alt_name: filled('alt_name'),
    full_name: filled('full_name'),
    feePct: Math.round((filled('fee') / total) * 100),
    formPct: Math.round((filled('form') / total) * 100),
  };
}

/** 卡片上要显示的标签：有就显示，没有就不占位 */
export function tagsOf(c) {
  const tags = [];
  if (c.fee) tags.push({ text: c.fee, kind: c.fee.includes('免费') ? 'chip-ok' : '' });
  if (c.form) tags.push({ text: c.form, kind: '' });
  return tags;
}
