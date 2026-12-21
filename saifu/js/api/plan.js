/**
 * api/plan.js — 竞赛规划生成接口
 */

import { store } from '../store.js';
import { post } from './client.js';

export const PLAN_REQUEST_TIMEOUT_MS = 130000;

export function generatePlan(competitionId) {
  const { education_level, time_commitment } = store.profile || {};
  return post(
    '/api/plan',
    { competitionId: String(competitionId), education_level, time_commitment },
    { timeout: PLAN_REQUEST_TIMEOUT_MS },
  );
}
