"""现有调研接口的简化画像字段兼容测试（定向调研 + 导入调研）。"""
import unittest

from services.schemas import ImportResearchInput, TargetResearchInput, normalize_profile_fields
from services.research import _build_research_prompt


class TestNormalizeProfileFields(unittest.TestCase):
    def test_canonical_fields_map_to_internal_names(self):
        raw = {
            "school": "华中科技大学", "major": "软件工程", "grade": "大二",
            "skills": ["编程开发", " 算法竞赛 ", ""],
            "goal": ["保研加分", "能力锻炼"],
            "interest": ["计算机 / 技术", "设计 / 艺术"],
        }
        out = normalize_profile_fields(raw)
        self.assertEqual(out["skills"], "编程开发、算法竞赛")
        self.assertEqual(out["goals"], ["保研加分", "能力锻炼"])
        self.assertEqual(out["interests"], "计算机 / 技术、设计 / 艺术")
        self.assertEqual(raw["skills"], ["编程开发", " 算法竞赛 ", ""])  # 不修改原字典

    def test_legacy_fields_and_canonical_priority(self):
        out = normalize_profile_fields({
            "skills": "Python", "interests": "算法", "goals": ["求职直通"],
        })
        self.assertEqual(out["skills"], "Python")
        self.assertEqual(out["interests"], "算法")
        self.assertEqual(out["goals"], ["求职直通"])
        both = normalize_profile_fields({
            "goal": ["能力锻炼"], "goals": ["保研加分"],
            "interest": "设计 / 艺术", "interests": "计算机 / 技术",
        })
        self.assertEqual(both["goals"], ["能力锻炼"])
        self.assertEqual(both["interests"], "设计 / 艺术")


class TestTargetResearchInput(unittest.TestCase):
    def test_canonical_six_fields_with_competition_name(self):
        m = TargetResearchInput.model_validate({
            "school": "华中科技大学", "major": "软件工程", "grade": "大二",
            "skills": ["编程开发"], "goal": ["保研加分"], "interest": ["计算机 / 技术"],
            "competition_name": "全国大学生数学建模竞赛", "alias": "小杨",
        })
        self.assertEqual(m.skills, "编程开发")
        self.assertEqual(m.goals, ["保研加分"])
        self.assertEqual(m.interests, "计算机 / 技术")
        self.assertEqual(m.competition_name, "全国大学生数学建模竞赛")

    def test_legacy_target_payload_still_works(self):
        m = TargetResearchInput.model_validate({
            "school": "测试大学", "major": "计算机", "grade": "大三",
            "skills": "Python", "goals": ["求职直通"], "interests": "人工智能",
            "competition_name": "蓝桥杯",
        })
        self.assertEqual(m.goals, ["求职直通"])
        self.assertEqual(m.interests, "人工智能")
        self.assertEqual(m.skills, "Python")

    def test_request_schema_shows_simplified_names(self):
        props = TargetResearchInput.model_json_schema()["properties"]
        self.assertIn("goal", props)
        self.assertIn("interest", props)


class TestImportResearchInput(unittest.TestCase):
    def test_user_data_accepts_canonical_six_fields(self):
        raw = {
            "name": "张同学", "school": "华中科技大学", "major": "软件工程", "grade": "大二",
            "skills": ["编程开发"], "goal": ["保研加分"], "interest": ["计算机 / 技术"],
            "user_api_key": "sk-test", "custom_note": "keep-me",
        }
        m = ImportResearchInput.model_validate({"user_data": raw})
        self.assertEqual(m.user_data["skills"], "编程开发")
        self.assertEqual(m.user_data["goals"], ["保研加分"])
        self.assertEqual(m.user_data["interests"], "计算机 / 技术")
        self.assertEqual(m.user_data["user_api_key"], "sk-test")
        self.assertEqual(m.user_data["custom_note"], "keep-me")

    def test_research_prompt_formats_canonical_goals(self):
        normalized = normalize_profile_fields({
            "school": "华中科技大学", "major": "软件工程", "grade": "大二",
            "skills": ["编程开发"], "goal": ["保研加分", "能力锻炼"], "interest": ["计算机 / 技术"],
        })
        prompt = _build_research_prompt(normalized)
        self.assertIn("保研加分、能力锻炼", prompt)
        self.assertIn("编程开发", prompt)
        self.assertIn("计算机 / 技术", prompt)


if __name__ == "__main__":
    unittest.main()
