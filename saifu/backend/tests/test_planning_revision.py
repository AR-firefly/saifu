"""PR #4 修改意见的规划契约：证据起点、预算语义、时间依据和三区结构。"""
import os
import re
import unittest
from datetime import date
from unittest.mock import patch

from services import planning
from services.planning import PlanGenerationError, generate_plan, get_competition


GOAL_ONLY = {
    "education_level": "本科",
    "grade": "大二",
    "major": "统计学",
    "skills": [],
    "goals": ["想积累建模经验"],
    "interests": ["数据分析"],
    "time_commitment": "少于 5 小时",
}

EXPERIENCED_LOW = {
    "education_level": "本科",
    "grade": "大三",
    "major": "计算机科学与技术",
    "skills": ["Python 建模经验"],
    "goals": ["丰富简历"],
    "interests": ["计算机 / 技术"],
    "time_commitment": "少于 5 小时",
}

EXPERIENCED_HIGH = dict(EXPERIENCED_LOW, time_commitment="超过 10 小时")


def _all_task_text(plan):
    chunks = []
    for week in plan["weeklyPlan"]:
        chunks.extend([week["focus"], *[task["task"] for task in week["tasks"]],
                       *[task["outcome"] for task in week["tasks"]]])
    return "\n".join(chunks)


def _first_week_text(plan):
    first = plan["weeklyPlan"][0]
    return " ".join([first["focus"], *[task["task"] for task in first["tasks"]]])


class TestStartEvidenceAndBudget(unittest.TestCase):
    def setUp(self):
        self.entry = get_competition("5")
        env = patch.dict(os.environ, {"SAIFU_DEMO_MODE": "1"})
        env.start()
        self.addCleanup(env.stop)

    def test_goal_word_experience_does_not_make_student_advanced(self):
        self.assertEqual(planning._profile_level(planning.normalize_plan_profile(GOAL_ONLY)), "unknown")
        self.assertEqual(planning._profile_level(planning.normalize_plan_profile(EXPERIENCED_LOW)), "advanced")
        self.assertNotEqual(planning._profile_level({"goals": ["想精通建模"], "major": "数学"}), "advanced")
        self.assertNotEqual(planning._profile_level({"experience": ["没有参赛经验"]}), "advanced")
        self.assertNotEqual(planning._profile_level(
            planning.normalize_plan_profile({"past_highest_award": "暂无", "representative_projects": ["暂无"]})
        ), "advanced")

    def test_unknown_level_starts_with_a_self_test_when_budget_is_low(self):
        plan = generate_plan(self.entry, profile=GOAL_ONLY, today=date(2026, 12, 24))
        self.assertEqual(plan["weeklyBudget"], 4)
        self.assertIn("自测", plan["weeklyPlan"][0]["focus"])
        self.assertIn("自测", plan["weeklyPlan"][0]["tasks"][0]["task"])
        self.assertNotIn("模型比较", _first_week_text(plan))

    def test_same_low_budget_but_explicit_experience_has_a_different_first_week(self):
        only_goal = generate_plan(self.entry, profile=GOAL_ONLY, today=date(2026, 12, 24))
        experienced = generate_plan(self.entry, profile=EXPERIENCED_LOW, today=date(2026, 12, 24))
        self.assertEqual(experienced["weeklyBudget"], 4)
        self.assertNotEqual(_first_week_text(only_goal), _first_week_text(experienced))
        self.assertIn("模型", _first_week_text(experienced))

    def test_low_budget_experienced_tasks_are_really_smaller(self):
        plan = generate_plan(self.entry, profile=EXPERIENCED_LOW, today=date(2026, 12, 24))
        self.assertEqual(plan["weeklyBudget"], 4)
        for week in plan["weeklyPlan"]:
            self.assertEqual(week["totalHours"], 4)
            self.assertEqual(week["totalHours"], round(sum(t["hours"] for t in week["tasks"]), 2))
        text = _all_task_text(plan)
        self.assertIsNone(re.search(r"12\s*(?:小时|h|hours?)", text, re.I))
        self.assertNotIn("全真模拟", text)
        self.assertNotIn("完整论文初稿", text)
        week_three = plan["weeklyPlan"][2]
        self.assertIn("子题", week_three["focus"])
        self.assertEqual(sorted(t["hours"] for t in week_three["tasks"]), [0.5, 3.5])
        self.assertIn("子题", " ".join(t["task"] for t in week_three["tasks"]))
        self.assertIn("结果", " ".join(t["outcome"] for t in week_three["tasks"]))

    def test_high_budget_changes_the_scope_not_just_the_numbers(self):
        low = generate_plan(self.entry, profile=EXPERIENCED_LOW, today=date(2026, 12, 24))
        high = generate_plan(self.entry, profile=EXPERIENCED_HIGH, today=date(2026, 12, 24))
        self.assertEqual(high["weeklyBudget"], 12)
        self.assertTrue(all(week["totalHours"] == 12 for week in high["weeklyPlan"]))
        self.assertIn("全真模拟", _all_task_text(high))
        self.assertNotIn("全真模拟", _all_task_text(low))
        self.assertNotEqual(high["weeklyPlan"][2]["focus"], low["weeklyPlan"][2]["focus"])

    def test_unknown_profile_never_claims_an_ability(self):
        plan = generate_plan(self.entry, profile={"major": "数学"}, today=date(2026, 12, 24))
        text = _all_task_text(plan) + plan.get("timePlan", "")
        for phrase in ("你已掌握", "你已经会", "你有 Python 经验", "你能每周投入"):
            self.assertNotIn(phrase, text)
        self.assertIn("自测", plan["weeklyPlan"][0]["tasks"][0]["task"])


class TestAiBudgetContract(unittest.TestCase):
    def setUp(self):
        self.entry = get_competition("5")

    def fake(self):
        return [{
            "process": ["报名", "练习", "参赛"],
            "timePlan": "按第 1 周、第 2 周安排，具体以官网为准",
            "learning": ["看官方规则", "做真题"],
            "experience": "组队后固定分工，论文从第一天开始写",
            "weeklyPlan": [{
                "week": 1,
                "focus": "基础自测：先确认基础",
                "tasks": [{
                    "task": "基础自测：完成 1 道 Python 小题",
                    "hours": 4,
                    "outcome": "1 份自测记录",
                }],
            }],
        }]

    def test_prompt_distinguishes_goals_from_evidence_and_budget_scope(self):
        with patch.object(planning, "call_deepseek_json", return_value=self.fake()) as mocked, \
             patch.dict(os.environ, {"SAIFU_DEMO_MODE": "0"}):
            plan = generate_plan(self.entry, profile=GOAL_ONLY, today=date(2026, 12, 24))
        prompt = mocked.call_args.kwargs["messages"][0]["content"]
        self.assertIn("不能作为能力证明", prompt)
        self.assertIn("目标、兴趣、专业、年级", prompt)
        self.assertIn("缩小任务或拆到多周", prompt)
        self.assertIn("12 小时全真模拟", prompt)
        self.assertIn("每周 4 小时", prompt)
        self.assertEqual(plan["weeklyBudget"], 4)
        self.assertIn("自测", plan["weeklyPlan"][0]["tasks"][0]["task"])
        self.assertTrue(plan.get("flow") and plan.get("learningPath") and plan.get("timeFit"))

    def test_ai_text_promising_more_than_budget_is_rejected(self):
        raw = self.fake()
        raw[0]["weeklyPlan"][0]["focus"] = "12 小时压缩全真模拟"
        with patch.object(planning, "call_deepseek_json", return_value=raw), \
             patch.dict(os.environ, {"SAIFU_DEMO_MODE": "0"}):
            with self.assertRaises(PlanGenerationError) as raised:
                generate_plan(self.entry, profile=GOAL_ONLY, today=date(2026, 12, 24))
        self.assertIn("预算", str(raised.exception))

    def test_compliant_high_budget_ai_plan_is_accepted(self):
        raw = self.fake()
        raw[0]["weeklyPlan"][0]["focus"] = "全真模拟"
        raw[0]["weeklyPlan"][0]["tasks"][0].update({
            "task": "按正式流程完成 1 套往年题的全真模拟",
            "hours": 12,
        })
        with patch.object(planning, "call_deepseek_json", return_value=raw), \
             patch.dict(os.environ, {"SAIFU_DEMO_MODE": "0"}):
            plan = generate_plan(self.entry, profile=EXPERIENCED_HIGH, today=date(2026, 12, 24))
        self.assertEqual(plan["weeklyBudget"], 12)
        self.assertIn("全真模拟", _all_task_text(plan))
        self.assertTrue(plan.get("flow"))

    def test_ai_unknown_start_is_corrected_to_self_test(self):
        raw = self.fake()
        raw[0]["weeklyPlan"][0]["focus"] = "模型比较与验证"
        raw[0]["weeklyPlan"][0]["tasks"][0]["task"] = "选 2 个模型做误差对比"
        with patch.object(planning, "call_deepseek_json", return_value=raw), \
             patch.dict(os.environ, {"SAIFU_DEMO_MODE": "0"}):
            plan = generate_plan(self.entry, profile=GOAL_ONLY, today=date(2026, 12, 24))
        self.assertIn("自测", plan["weeklyPlan"][0]["focus"])
        self.assertIn("自测", plan["weeklyPlan"][0]["tasks"][0]["task"])
        self.assertEqual(plan["weeklyPlan"][0]["totalHours"], 4)


class TestTimeFitAndRichPlan(unittest.TestCase):
    def setUp(self):
        self.entry = get_competition("5")
        env = patch.dict(os.environ, {"SAIFU_DEMO_MODE": "1"})
        env.start()
        self.addCleanup(env.stop)

    def test_verified_future_deadline_calculates_a_shortfall(self):
        # 2026-08-23 到 2026-09-13 为 21 天 = 3 个完整周；每周 4 小时只有 12 小时。
        plan = generate_plan(self.entry, profile=EXPERIENCED_LOW, today=date(2026, 8, 23))
        fit = plan["timeFit"]
        self.assertEqual(plan["startDate"], "2026-08-23")
        self.assertEqual(plan["updatedAt"], "2026-08-23")
        self.assertEqual(fit["status"], "tight")
        self.assertEqual(fit["completeWeeks"], 3)
        self.assertEqual(fit["availableHours"], 12)
        self.assertEqual(fit["plannedHours"], 16)
        self.assertEqual(fit["shortfallHours"], 4)
        self.assertEqual(fit["weeklyHours"], 4)
        self.assertIn("时间偏紧", fit["message"])
        self.assertIn("约差 4 小时", fit["message"])
        self.assertTrue(fit["priorityTasks"])
        self.assertIn("mcm.edu.cn", fit["deadline"]["sourceUrl"])
        self.assertTrue(fit["deadline"]["verifiedAt"])
        self.assertEqual(fit["deadline"]["kind"], "submission")

    def test_four_complete_weeks_can_cover_the_plan(self):
        plan = generate_plan(self.entry, profile=EXPERIENCED_LOW, today=date(2026, 8, 16))
        fit = plan["timeFit"]
        self.assertEqual(fit["completeWeeks"], 4)
        self.assertEqual(fit["availableHours"], 16)
        self.assertEqual(fit["plannedHours"], 16)
        self.assertEqual(fit["shortfallHours"], 0)
        self.assertEqual(fit["status"], "enough")
        self.assertIn("能覆盖", fit["message"])

    def test_expired_verified_window_does_not_claim_enough_time(self):
        plan = generate_plan(self.entry, profile=EXPERIENCED_LOW, today=date(2026, 12, 24))
        fit = plan["timeFit"]
        self.assertEqual(fit["status"], "unknown")
        self.assertIsNone(fit["availableHours"])
        self.assertIsNone(fit["shortfallHours"])
        self.assertIsNone(fit.get("deadline"))
        self.assertIn("已结束", fit["message"])

    def test_registration_only_competition_has_no_prep_judgement(self):
        entry = get_competition("17")
        plan = generate_plan(entry, profile=GOAL_ONLY, today=date(2026, 12, 24))
        fit = plan["timeFit"]
        self.assertEqual(fit["status"], "unknown")
        self.assertIsNone(fit["availableHours"])
        self.assertIn("尚无已核验", fit["message"])
        self.assertNotIn("2027", fit["message"])

    def test_no_budget_still_gets_relative_weeks_and_hours(self):
        profile = dict(GOAL_ONLY)
        profile.pop("time_commitment")
        plan = generate_plan(self.entry, profile=profile, today=date(2026, 12, 24))
        self.assertIsNone(plan["weeklyBudget"])
        self.assertEqual(plan["timeFit"]["status"], "no_budget")
        self.assertTrue(plan["weeklyPlan"])
        self.assertTrue(plan["weeklyPlan"][0]["tasks"])
        self.assertTrue(all(task["hours"] > 0 for task in plan["weeklyPlan"][0]["tasks"]))
        self.assertIsNone(plan["timeFit"]["availableHours"])

    def test_new_structured_fields_are_complete_and_sourced(self):
        plan = generate_plan(self.entry, profile=GOAL_ONLY, today=date(2026, 12, 24))
        flow = plan["flow"]
        self.assertEqual(flow["type"], "official")
        self.assertEqual(flow["deliverable"], "参赛论文（含摘要、正文、附录）与支撑材料")
        self.assertTrue(flow["sourceUrl"].startswith("https://www.mcm.edu.cn/"))
        self.assertTrue(flow["sourceTitle"] and flow["verifiedAt"])
        self.assertGreaterEqual(len(flow["steps"]), 3)
        for step in flow["steps"]:
            self.assertTrue(step["title"] and step["action"] and step["deliverable"])
        self.assertGreaterEqual(len(plan["learningPath"]), 3)
        for step in plan["learningPath"]:
            for key in ("stage", "title", "learn", "practice", "output"):
                self.assertTrue(step.get(key), (key, step))
            self.assertTrue(step.get("resources"))
        self.assertTrue(plan["experienceTips"])
        self.assertTrue(all(tip["stage"] and tip["tip"] for tip in plan["experienceTips"]))

    def test_other_competitions_are_labelled_reference_routes(self):
        plan = generate_plan(get_competition("17"), profile=GOAL_ONLY, today=date(2026, 12, 24))
        self.assertEqual(plan["flow"]["type"], "reference")
        self.assertIn("参考", plan["flow"]["note"])
        for step in plan["flow"]["steps"]:
            self.assertTrue(step["action"] and step["deliverable"])


if __name__ == "__main__":
    unittest.main()
