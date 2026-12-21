"""个性化规划：画像起点、每周预算、逐周任务和 AI/本地两套入口。"""
import os
import unittest
from unittest.mock import patch

from services import planning
from services.planning import PlanGenerationError, generate_plan, get_competition, weekly_budget
from services.schemas import PlanInput


PROFILE_A = {
    "school": "东华大学",
    "major": "统计学",
    "education_level": "本科",
    "grade": "大二",
    "skills": ["初学 Python"],
    "goals": ["保研加分"],
    "interests": ["学术 / 科研"],
    "time_commitment": "少于 5 小时",
}
PROFILE_B = {
    "school": "东华大学",
    "major": "计算机科学与技术",
    "education_level": "本科",
    "grade": "大三",
    "skills": ["Python 建模经验"],
    "goals": ["丰富简历"],
    "interests": ["计算机 / 技术"],
    "time_commitment": "超过 10 小时",
}


def week_sum(week):
    return round(sum(float(task["hours"]) for task in week["tasks"]), 2)


class TestDemoPlanningPersonalization(unittest.TestCase):
    def setUp(self):
        self.entry = get_competition("5")
        self.demo = patch.dict(os.environ, {"SAIFU_DEMO_MODE": "1"})
        self.demo.start()
        self.addCleanup(self.demo.stop)

    def test_beginner_low_week_one_differs_from_experienced_high(self):
        a = generate_plan(self.entry, profile=PROFILE_A)
        b = generate_plan(self.entry, profile=PROFILE_B)
        self.assertEqual(a["weeklyBudget"], 4)
        self.assertEqual(b["weeklyBudget"], 12)
        self.assertIn("基础", a["weeklyPlan"][0]["focus"])
        self.assertIn("模型比较", b["weeklyPlan"][0]["focus"])
        a_text = str(a["weeklyPlan"][0]["tasks"]).casefold()
        b_text = str(b["weeklyPlan"][0]["tasks"]).casefold()
        self.assertIn("基础", a_text)
        self.assertIn("模型", b_text)
        self.assertIn("交叉验证", b_text)
        self.assertNotEqual(a["weeklyPlan"][0]["tasks"], b["weeklyPlan"][0]["tasks"])

    def test_weekly_totals_match_declared_budget_and_are_server_summed(self):
        for profile in (PROFILE_A, PROFILE_B):
            plan = generate_plan(self.entry, profile=profile)
            self.assertTrue(plan["weeklyPlan"])
            for week in plan["weeklyPlan"]:
                self.assertEqual(week["totalHours"], week_sum(week))
                self.assertLessEqual(week["totalHours"], plan["weeklyBudget"])
                self.assertTrue(week["tasks"])
                for task in week["tasks"]:
                    self.assertTrue(task["task"])
                    self.assertGreater(task["hours"], 0)
                    self.assertTrue(task["outcome"])

    def test_range_budget_says_which_value_is_used(self):
        hours, note = weekly_budget("5–10 小时")
        self.assertEqual(hours, 5)
        self.assertIn("区间下限", note)
        self.assertIn("5 小时", note)
        profile = dict(PROFILE_A, time_commitment="5–10 小时")
        plan = generate_plan(self.entry, profile=profile)
        self.assertEqual(plan["weeklyBudget"], 5)
        self.assertIn("区间下限", plan["weeklyBudgetNote"])
        self.assertTrue(all(week["totalHours"] == 5 for week in plan["weeklyPlan"]))

    def test_pending_competition_uses_weeks_not_guessed_deadline(self):
        entry = get_competition("17")
        plan = generate_plan(entry, profile=PROFILE_A)
        self.assertTrue(all("week" in week and "date" not in week for week in plan["weeklyPlan"]))
        text = " ".join([
            plan["timePlan"], plan["weeklyBudgetNote"],
            *[week["focus"] for week in plan["weeklyPlan"]],
            *[task["task"] for week in plan["weeklyPlan"] for task in week["tasks"]],
        ])
        self.assertNotRegex(text, r"报名截止[^。；\n]{0,20}\d{4}")
        self.assertNotIn("2027", text)

    def test_missing_profile_fields_still_work_and_never_claim_ability(self):
        plan = generate_plan(self.entry, profile={"major": "数学"})
        self.assertIsNone(plan["weeklyBudget"])
        self.assertIn("不设固定周预算", plan["weeklyBudgetNote"])
        self.assertTrue(plan["weeklyPlan"])
        joined = " ".join(str(week) for week in plan["weeklyPlan"]) + plan["timePlan"]
        for phrase in ("你已掌握", "你已经会", "你有 Python 经验", "你能每周投入"):
            self.assertNotIn(phrase, joined)
        self.assertTrue(all(week["totalHours"] == week_sum(week) for week in plan["weeklyPlan"]))


class TestAiPlanning(unittest.TestCase):
    def setUp(self):
        self.entry = get_competition("5")
        self.prompt = None

    def fake_llm(self, messages, **kwargs):
        self.prompt = messages[0]["content"]
        return [{
            "process": ["报名", "刷题"],
            "timePlan": "按第 1 周、第 2 周安排，现在以官网通知为准",
            "learning": ["看 B站"],
            "experience": "多练",
            "weeklyPlan": [{
                "week": 1,
                "focus": "基础",
                "tasks": [{"task": "完成基础练习", "hours": 3.5, "outcome": "可检查的练习记录"}],
                "totalHours": 999,
            }],
        }]

    def test_ai_prompt_includes_profile_and_weekly_requirements(self):
        with patch.object(planning, "call_deepseek_json", side_effect=self.fake_llm) as mocked, \
             patch.dict(os.environ, {"SAIFU_DEMO_MODE": "0"}):
            plan = generate_plan(self.entry, profile=PROFILE_A)
        prompt = mocked.call_args.kwargs["messages"][0]["content"]
        self.assertIn("初学 Python", prompt)
        self.assertIn("保研加分", prompt)
        self.assertIn("少于 5 小时", prompt)
        self.assertIn("每周 4 小时", prompt)
        self.assertIn("weeklyPlan", prompt)
        self.assertIn("outcome", prompt)
        self.assertIn("不按日期猜排期", prompt)
        # totalHours from the model is ignored; server calculates it from task hours.
        self.assertEqual(plan["weeklyPlan"][0]["totalHours"], 3.5)
        self.assertLessEqual(plan["weeklyPlan"][0]["totalHours"], plan["weeklyBudget"])
        self.assertEqual(plan["weeklyBudget"], 4)

    def test_ai_over_budget_is_rejected(self):
        bad = self.fake_llm([{"role": "user", "content": ""}])
        bad[0]["weeklyPlan"][0]["tasks"][0]["hours"] = 9
        with patch.object(planning, "call_deepseek_json", return_value=bad), \
             patch.dict(os.environ, {"SAIFU_DEMO_MODE": "0"}):
            with self.assertRaises(PlanGenerationError) as raised:
                generate_plan(self.entry, profile=PROFILE_A)
        self.assertIn("超过每周预算", str(raised.exception))

    def test_old_four_field_model_output_gets_profile_aware_weeks(self):
        old = self.fake_llm([{"role": "user", "content": ""}])[0]
        old.pop("weeklyPlan")
        with patch.object(planning, "call_deepseek_json", return_value=[old]), \
             patch.dict(os.environ, {"SAIFU_DEMO_MODE": "0"}):
            plan = generate_plan(self.entry, profile=PROFILE_B)
        self.assertIn("weeklyPlan", plan)
        self.assertEqual(plan["weeklyBudget"], 12)
        self.assertEqual(plan["weeklyPlan"][0]["focus"], "模型比较与验证")

    def test_invalid_week_shape_raises_plan_error(self):
        invalid = self.fake_llm([{"role": "user", "content": ""}])[0]
        invalid["weeklyPlan"][0]["tasks"][0].pop("outcome")
        with patch.object(planning, "call_deepseek_json", return_value=[invalid]), \
             patch.dict(os.environ, {"SAIFU_DEMO_MODE": "0"}):
            with self.assertRaises(PlanGenerationError):
                generate_plan(self.entry, profile=PROFILE_A)


class TestPlanInput(unittest.TestCase):
    def test_profile_fields_are_accepted_from_flat_payload(self):
        data = PlanInput(
            competitionId="5", education_level="本科", time_commitment="少于 5 小时",
            major="统计学", grade="大二", skills="初学 Python",
            goal=["保研加分"], interest=["学术 / 科研"], followups={"编程开发": ["Python"]},
            customSkills=["数据分析"], past_highest_award="校级一等奖",
            representative_projects=["统计建模课程项目"], experience="参加过校赛",
        )
        self.assertEqual(data.skills, ["初学 Python"])
        self.assertEqual(data.goals, ["保研加分"])
        self.assertEqual(data.interests, ["学术 / 科研"])
        self.assertEqual(data.followups["编程开发"], ["Python"])
        self.assertEqual(data.customSkills, ["数据分析"])
        self.assertEqual(data.experience, "参加过校赛")

    def test_old_minimal_payload_still_valid(self):
        data = PlanInput(competitionId=5)
        self.assertEqual(data.major, "")
        self.assertEqual(data.skills, [])
        self.assertEqual(data.goals, [])


if __name__ == "__main__":
    unittest.main()
