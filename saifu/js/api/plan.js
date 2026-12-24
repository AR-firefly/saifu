/**
 * api/plan.js — 竞赛规划生成接口
 */

import { store } from '../store.js';
import { post } from './client.js';

export const PLAN_REQUEST_TIMEOUT_MS = 130000;

function asList(value) {
  if (Array.isArray(value)) return value.map((item) => String(item).trim()).filter(Boolean);
  if (typeof value === 'string' && value.trim()) return [value.trim()];
  return [];
}

/** 只发送规划会用到的画像字段；旧画像缺字段时仍能生成通用规划。 */
export function buildPlanProfile(profile = {}) {
  const p = profile || {};
  const followups = p.followups && typeof p.followups === 'object' && !Array.isArray(p.followups)
    ? p.followups : {};
  return {
    education_level: String(p.education_level || '').trim(),
    time_commitment: String(p.time_commitment || p.weekly_hours || '').trim(),
    major: String(p.major || '').trim(),
    grade: String(p.grade || '').trim(),
    skills: asList(p.skills),
    goals: asList(p.goals ?? p.goal),
    interests: asList(p.interests ?? p.interest),
    followups,
    customSkills: asList(p.customSkills),
    past_highest_award: String(p.past_highest_award || '').trim(),
    representative_projects: asList(p.representative_projects),
    experience: String(p.experience || '').trim(),
    competition_experience: String(p.competition_experience || '').trim(),
    weekly_hours: String(p.weekly_hours || '').trim(),
  };
}

export function generatePlan(competitionId, profile = store.profile || {}) {
  return post(
    '/api/plan',
    { competitionId: String(competitionId), ...buildPlanProfile(profile || {}) },
    { timeout: PLAN_REQUEST_TIMEOUT_MS },
  );
}
