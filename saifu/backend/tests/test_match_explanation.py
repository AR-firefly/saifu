"""推荐理由展开所需的结构化解释：只用当次画像和真实赛事字段。"""
import unittest
from unittest.mock import patch

from match import engine
from services.knowledge_base import (
    _dimensions_from_reason,
    build_match_explanation,
    local_match_from_kb,
)


MATH_PROFILE_A = {
    "major": "统计学",
    "skills": ["数据分析"],
    "interests": ["学术 / 科研"],
    "goals": ["保研加分"],
    "education_level": "本科",
    "time_commitment": "少于 5 小时",
}
MATH_PROFILE_B = {
    "major": "计算机科学与技术",
    "skills": ["编程开发", "数据分析"],
    "interests": ["计算机 / 技术"],
    "goals": ["丰富简历"],
    "education_level": "本科",
    "time_commitment": "超过 10 小时",
}


def math_row(profile):
    return next(row for row in local_match_from_kb(profile) if row.get("_kb_id") == 5)


class TestLocalMatchExplanation(unittest.TestCase):
    def test_two_profiles_reference_their_own_values(self):
        a = math_row(MATH_PROFILE_A)["match_explanation"]
        b = math_row(MATH_PROFILE_B)["match_explanation"]
        self.assertTrue(a["strengths"])
        self.assertTrue(b["strengths"])
        a_values = {value for item in a["strengths"] for value in item["profile_value"].split("、")}
        b_values = {value for item in b["strengths"] for value in item["profile_value"].split("、")}
        self.assertIn("统计学", a_values)
        self.assertIn("数据分析", a_values)
        self.assertIn("计算机科学与技术", b_values)
        self.assertIn("数据分析", b_values)
        self.assertNotEqual(a_values, b_values)
        for item in a["strengths"] + b["strengths"]:
            self.assertIn(item["field"], {"名称", "别名", "全称", "作品类别", "赛道", "参赛要求", "赛制"})
            self.assertTrue(item["term"])
            self.assertTrue(item["excerpt"])
            self.assertIn(item["term"].casefold(), item["excerpt"].casefold())

    def test_two_skill_strengths_point_to_different_contest_evidence(self):
        profile = {"major": "计算机科学与技术", "education_level": "本科"}
        a = next(row for row in local_match_from_kb(dict(profile, skills=["编程开发"]))
                 if row.get("_kb_id") == 26)
        b = next(row for row in local_match_from_kb(dict(profile, skills=["算法竞赛"]))
                 if row.get("_kb_id") == 26)
        sa = next(item for item in a["match_explanation"]["strengths"] if item["kind"] == "skill")
        sb = next(item for item in b["match_explanation"]["strengths"] if item["kind"] == "skill")
        self.assertEqual(sa["profile_value"], "编程开发")
        self.assertEqual(sb["profile_value"], "算法竞赛")
        self.assertNotEqual(sa["term"], sb["term"])
        self.assertIn(sa["term"], sa["excerpt"])
        self.assertIn(sb["term"], sb["excerpt"])

    def test_evidence_values_come_from_profile_and_competition(self):
        row = math_row(MATH_PROFILE_A)
        explanation = row["match_explanation"]
        # The profile value is exactly one of the values sent in the snapshot.
        accepted = {"统计学", "数据分析", "学术 / 科研", "保研加分"}
        for item in explanation["strengths"]:
            for value in item["profile_value"].split("、"):
                self.assertIn(value, accepted)
            self.assertIn(item["term"].casefold(), row["match_reason"].casefold())

    def test_pending_education_requirement_is_explicit(self):
        row = math_row(MATH_PROFILE_A)
        self.assertEqual(row["education_label"], "设高职或专科组")
        eligibility = row["match_explanation"]["eligibility"]
        self.assertEqual(eligibility["status"], "pending")
        self.assertEqual(eligibility["value"], "设高职或专科组")
        self.assertIn("本届", eligibility["detail"])
        self.assertIn("组别", eligibility["detail"])

    def test_clear_requirement_only_claims_filtered_by_filled_level(self):
        explanation = build_match_explanation(
            {"education_level": "本科"},
            {"education_label": "仅限本科", "match_reason": "专业匹配，名称含「测试」"},
        )
        self.assertEqual(explanation["eligibility"]["status"], "clear")
        self.assertIn("本科", explanation["eligibility"]["detail"])
        missing_level = build_match_explanation(
            {"education_level": ""}, {"education_label": "本科及以上"}
        )
        self.assertEqual(missing_level["eligibility"]["status"], "pending")

    def test_dimensions_are_engine_values_not_derived_percentages(self):
        explanation = math_row(MATH_PROFILE_A)["match_explanation"]
        dims = explanation["dimensions"]
        self.assertTrue(dims)
        self.assertTrue(all(d["key"] in {"major", "skill", "interest", "goal"} for d in dims))
        self.assertTrue(all(isinstance(d["score"], int) for d in dims))

        no_scores = build_match_explanation(
            {"education_level": "本科", "skills": ["Python"]},
            {"education_label": "本科及以上", "match_reason": "专业匹配，名称含「测试」"},
        )
        self.assertEqual(no_scores["dimensions"], [])
        self.assertFalse(any("%" in item for item in no_scores["gaps"]))


class TestModelExplanation(unittest.TestCase):
    def test_reason_sub_scores_are_read_only_when_actually_present(self):
        dims = _dimensions_from_reason(
            "专业匹配度:85;年级/时间合适度:70；兴趣/目标契合度：65"
        )
        self.assertEqual(
            [(item["key"], item["score"]) for item in dims],
            [("major", 85), ("schedule", 70), ("interest", 65)],
        )
        self.assertEqual(_dimensions_from_reason("专业匹配，名称含「数学」"), [])

    def test_engine_attaches_model_explanation_for_new_result(self):
        profile = {"major": "计算机", "skills": ["Python"], "education_level": "本科",
                   "goals": ["能力锻炼"]}
        model = {
            "type": "competition", "name": "神秘数据分析挑战赛", "match_score": 88,
            "match_reason": "专业匹配度:82;年级/时间合适度:70;兴趣/目标契合度:65",
            "requirements": "仅限本科", "official_url": "https://example.org/x",
        }
        search = [{
            "title": "神秘数据分析挑战赛", "url": "https://example.org/x",
            "content": "神秘数据分析挑战赛 仅限本科",
        }]
        with patch.object(engine.custom_competitions, "list_records", return_value=[]), \
             patch.object(engine, "search_competitions", return_value=search), \
             patch.object(engine, "call_deepseek_json", return_value=[model]), \
             patch.object(engine, "self_review_results", side_effect=lambda items, *_: items):
            result = engine.match_competitions(profile)
        row = next(item for group in ("open", "upcoming", "pending", "closed")
                   for item in result[group] if item["name"] == model["name"])
        explanation = row["match_explanation"]
        self.assertEqual(explanation["eligibility"]["status"], "clear")
        self.assertEqual(explanation["eligibility"]["value"], "仅限本科")
        self.assertEqual(
            [(item["label"], item["score"]) for item in explanation["dimensions"]],
            [("专业匹配", 82), ("年级/时间合适度", 70), ("兴趣/目标契合度", 65)],
        )
        # LLM text is not upgraded into invented skill evidence.
        self.assertEqual(explanation["strengths"], [])


if __name__ == "__main__":
    unittest.main()
