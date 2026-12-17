"""规划生成服务测试 —— 竞赛查找、专项素材、结构化校验、演示/LLM 两条分支。"""
import os
import unittest
from unittest.mock import patch

from services import planning
from services.planning import PlanGenerationError, build_demo_plan, generate_plan, get_competition, validate_plan


class TestPlanMaterials(unittest.TestCase):
    def test_three_focus_competitions_have_full_materials(self):
        for cid in ("5", "17", "27"):
            with self.subTest(cid=cid):
                entry = get_competition(cid)
                self.assertIsNotNone(entry)
                plan = build_demo_plan(entry)
                self.assertEqual(set(plan), {"process", "timePlan", "learning", "experience"})
                self.assertGreaterEqual(len(plan["process"]), 4)
                self.assertGreaterEqual(len(plan["learning"]), 3)
                self.assertIn("今天是 ", plan["timePlan"])
                learning_text = "\n".join(plan["learning"])
                self.assertIn("📚", learning_text)
                self.assertIn("B站", learning_text)

    def test_unknown_competition_and_generic_fallback(self):
        self.assertIsNone(get_competition("999"))
        entry = {"id": 999, "name": "虚构测试竞赛", "timing": "每年9月", "form": "个人", "work_type": "测试"}
        plan = build_demo_plan(entry)
        self.assertEqual(len(plan["process"]), 4)
        self.assertIn("虚构测试竞赛", plan["process"][0])
        self.assertIn("每年9月", plan["timePlan"])


class TestPlanValidation(unittest.TestCase):
    def test_valid_dict_and_list_wrapper(self):
        raw = {"process": ["a"], "timePlan": "b", "learning": ["c"], "experience": "d"}
        self.assertEqual(validate_plan(raw), raw)
        self.assertEqual(validate_plan([raw]), raw)

    def test_missing_fields_raise(self):
        for raw in (None, [], {}, {"process": ["a"], "timePlan": "b", "learning": []}):
            with self.subTest(raw=raw):
                with self.assertRaises(PlanGenerationError):
                    validate_plan(raw)

    def test_demo_mode_does_not_call_llm(self):
        entry = get_competition("5")
        with patch.object(planning, "call_deepseek_json", side_effect=AssertionError("不应调用 LLM")), \
             patch.dict(os.environ, {"SAIFU_DEMO_MODE": "1"}):
            plan = generate_plan(entry)
        self.assertIn("建模", "\n".join(plan["process"]))

    def test_llm_mode_parses_and_validates_json(self):
        entry = get_competition("27")
        fake = [{"process": ["报名", "刷题"], "timePlan": "现在适合准备", "learning": ["看B站"], "experience": "多练"}]
        with patch.object(planning, "call_deepseek_json", return_value=fake) as mocked, \
             patch.dict(os.environ, {"SAIFU_DEMO_MODE": "0"}):
            plan = generate_plan(entry)
        self.assertEqual(plan["timePlan"], "现在适合准备")
        self.assertEqual(mocked.call_count, 1)
        prompt = mocked.call_args.kwargs["messages"][0]["content"]
        self.assertIn("蓝桥杯", prompt)
        self.assertIn("算法竞赛入门经典", prompt)

    def test_invalid_llm_output_raises(self):
        entry = get_competition("5")
        with patch.object(planning, "call_deepseek_json", return_value=[]), \
             patch.dict(os.environ, {"SAIFU_DEMO_MODE": "0"}):
            with self.assertRaises(PlanGenerationError):
                generate_plan(entry)


if __name__ == "__main__":
    unittest.main()
