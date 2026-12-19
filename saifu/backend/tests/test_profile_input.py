"""画像入参契约测试 —— 六字段规范名 + 旧字段兼容 + 多选数组归一化。"""
import unittest

from pydantic import ValidationError

from match.engine import _build_profile_text
from services.schemas import ProfileInput


class TestProfileInput(unittest.TestCase):
    def test_canonical_six_fields_with_arrays(self):
        profile = ProfileInput.model_validate({
            "school": "华中科技大学",
            "major": "软件工程",
            "grade": "大二",
            "skills": ["编程开发", "算法竞赛"],
            "goal": ["保研加分", "能力锻炼"],
            "interest": ["计算机 / 技术", "设计 / 艺术"],
        })

        self.assertEqual(profile.school, "华中科技大学")
        self.assertEqual(profile.major, "软件工程")
        self.assertEqual(profile.grade, "大二")
        self.assertEqual(profile.skills, "编程开发、算法竞赛")
        self.assertEqual(profile.goals, ["保研加分", "能力锻炼"])
        self.assertEqual(profile.interests, "计算机 / 技术、设计 / 艺术")

        dumped = profile.model_dump()
        self.assertEqual(dumped["skills"], "编程开发、算法竞赛")
        self.assertEqual(dumped["goals"], ["保研加分", "能力锻炼"])
        self.assertEqual(dumped["interests"], "计算机 / 技术、设计 / 艺术")

    def test_current_form_payload_with_extra_fields(self):
        profile = ProfileInput.model_validate({
            "school": "测试大学",
            "major": "软件工程",
            "grade": "大二",
            "skills": ["编程开发"],
            "goals": ["保研加分"],
            "interests": ["计算机 / 技术"],
            "customSkills": ["摄影"],
            "followups": {"编程开发": ["Python", "Kotlin"]},
        })

        self.assertEqual(profile.skills, "编程开发")
        self.assertEqual(profile.goals, ["保研加分"])
        self.assertEqual(profile.interests, "计算机 / 技术")
        self.assertIn("技能追问: 编程开发：Python、Kotlin", _build_profile_text(profile.model_dump()))

    def test_legacy_string_values(self):
        profile = ProfileInput.model_validate({
            "skills": "Python",
            "interests": "算法",
            "goals": ["求职直通"],
        })

        self.assertEqual(profile.skills, "Python")
        self.assertEqual(profile.goals, ["求职直通"])
        self.assertEqual(profile.interests, "算法")
        self.assertNotIn("技能追问", _build_profile_text(profile.model_dump()))

    def test_single_string_alias(self):
        profile = ProfileInput.model_validate({
            "goal": "保研加分",
            "interest": "计算机 / 技术",
        })

        self.assertEqual(profile.goals, ["保研加分"])
        self.assertEqual(profile.interests, "计算机 / 技术")

    def test_canonical_wins_when_legacy_also_present(self):
        profile = ProfileInput.model_validate({
            "goal": ["能力锻炼"],
            "goals": ["保研加分"],
            "interest": ["设计 / 艺术"],
            "interests": "计算机 / 技术",
        })

        self.assertEqual(profile.goals, ["能力锻炼"])
        self.assertEqual(profile.interests, "设计 / 艺术")

    def test_empty_and_whitespace_values_are_normalized(self):
        profile = ProfileInput.model_validate({
            "skills": [" ", "", None, " 编程开发 "],
            "goal": [" ", None, " 保研加分 "],
            "interest": None,
        })

        self.assertEqual(profile.skills, "编程开发")
        self.assertEqual(profile.goals, ["保研加分"])
        self.assertEqual(profile.interests, "")

    def test_invalid_types_are_rejected(self):
        for field in ("skills", "goal", "interest"):
            with self.subTest(field=field):
                with self.assertRaises(ValidationError):
                    ProfileInput.model_validate({field: {"bad": "type"}})

    def test_public_schema_uses_canonical_alias_names(self):
        properties = ProfileInput.model_json_schema()["properties"]
        self.assertIn("goal", properties)
        self.assertIn("interest", properties)


if __name__ == "__main__":
    unittest.main()
