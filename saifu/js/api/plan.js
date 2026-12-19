/**
 * api/plan.js — 竞赛规划生成接口
 */

import { post } from './client.js';

export const PLAN_REQUEST_TIMEOUT_MS = 130000;

export function generatePlan(competitionId) {
  return post(
    '/api/plan',
    { competitionId: String(competitionId) },
    { timeout: PLAN_REQUEST_TIMEOUT_MS },
  );
}
