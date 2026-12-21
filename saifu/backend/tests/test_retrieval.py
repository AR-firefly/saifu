"""用固定画像和小型候选集检查召回、排序、证据与参赛学段。"""
import unittest
from services.schemas import ProfileInput

from services.knowledge_base import (
    local_match_from_kb,
    _expand_terms,
    _char_bigrams,
    _overlap,
)


class TestBigram(unittest.TestCase):
    def test_char_bigrams_single(self):
        self.assertEqual(_char_bigrams("数媒"), {"数媒"})

    def test_char_bigrams_multi(self):
        bg = _char_bigrams("数字媒体")
        self.assertIn("数字", bg)
        self.assertIn("媒体", bg)

    def test_overlap(self):
        self.assertEqual(_overlap({"a", "b"}, {"a", "b"}), 1.0)
        self.assertEqual(_overlap(set(), {"a"}), 0.0)


class TestSynonymExpansion(unittest.TestCase):
    def test_shumei(self):
        terms = _expand_terms({"数媒"})
        self.assertIn("数字媒体", terms)
        self.assertIn("数字艺术", terms)

    def test_shichuan(self):
        terms = _expand_terms({"视传"})
        self.assertIn("视觉传达设计", terms)
        self.assertIn("广告艺术", terms)


class TestLocalMatch(unittest.TestCase):
    def test_accounting_does_not_match_design_fragment(self):
        profile = ProfileInput(major="会计学", grade="大二", skills=["Excel"], goal=["保研加分"])
        results = local_match_from_kb(profile.model_dump())
        self.assertIn("财会", results[0]["name"])
        self.assertFalse(any("米兰设计周" in row["name"] for row in results))
        self.assertIn("财会", results[0]["match_reason"])
        self.assertNotIn("计学", results[0]["match_reason"])

    def test_digital_media_outweighs_generic_design(self):
        results = local_match_from_kb({"major": "数字媒体技术", "skills": ["设计"]})
        self.assertTrue(any(word in results[0]["name"] for word in ("数字艺术", "数字媒体")))
        self.assertFalse(any("物流设计" in row["name"] for row in results))

    def test_profession_beats_generic_tool(self):
        for major, expected in [("临床医学", "医学"), ("金融学", "金融")]:
            with self.subTest(major=major):
                rows = local_match_from_kb({"major": major, "skills": "数据分析"})
                self.assertIn(expected, rows[0]["name"])

    def test_scores_do_not_saturate(self):
        rows = local_match_from_kb({"major": "计算机", "skills": ["Python"]})
        scores = [row["match_score"] for row in rows]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertGreaterEqual(len(set(scores)), 4)
        self.assertLess(scores.count(scores[0]), 4)

    def test_followup_and_goal_evidence(self):
        entries = [
            {"id": "public-a", "name": "软件创意赛", "work_type": "Java"},
            {"id": "public-b", "name": "软件创意赛", "work_type": "Python", "format": "提供实习"},
            {"id": "public-c", "name": "实习招聘会"},
        ]
        profile = {"major": "软件工程", "skills": ["编程开发"],
                   "followups": {"编程开发": ["Python"]}, "goals": ["企业实习"]}
        rows = local_match_from_kb(profile, entries=entries)
        self.assertEqual([row["_kb_id"] for row in rows], ["public-b", "public-a"])
        self.assertIn("python", rows[0]["match_reason"])
        self.assertIn("实习", rows[0]["match_reason"])
        profile["followups"]["编程开发"] = ["Java"]
        self.assertEqual(local_match_from_kb(profile, entries=entries)[0]["_kb_id"], "public-a")

    def test_no_padding_or_duplicate_credit(self):
        entries = [{"id": 1, "name": "计算机大赛"}] * 2
        plain = local_match_from_kb({"major": "计算机"}, entries=entries)
        repeated = local_match_from_kb({"major": "计算机", "interest": ["计算机 / 技术"]}, entries=entries)
        self.assertEqual(len(plain), 1)
        # 新增的 match_explanation 可以把重复命中列为另一条画像依据；总分和推荐理由仍不能重复计分。
        self.assertEqual(plain[0]["match_score"], repeated[0]["match_score"])
        self.assertEqual(plain[0]["match_reason"], repeated[0]["match_reason"])
        self.assertEqual(plain[0]["match_explanation"]["dimensions"],
                         [{"key": "major", "label": "专业匹配", "score": plain[0]["match_explanation"]["strengths"][0]["strength"]}])
        self.assertIn("interest", [item["key"] for item in repeated[0]["match_explanation"]["dimensions"]])
        self.assertEqual(local_match_from_kb({"goals": ["拿奖金"]}, entries=entries), [])
        self.assertEqual(local_match_from_kb({"skills": "AI"}, entries=[{"name": "RAICOM"}]), [])

    def test_explicit_education_limits(self):
        entries = [{"id": i, "name": "数学建模", "requirements": req} for i, req in enumerate(
            ["仅限全日制本科生", "仅限研究生", "仅限本科生和研究生", ""], start=1)]
        for grade, allowed in [("研一", {2, 3, 4}), ("大三", {1, 3, 4}), ("", {1, 2, 3, 4})]:
            with self.subTest(grade=grade):
                rows = local_match_from_kb({"major": "数学", "grade": grade}, entries=entries)
                self.assertEqual({row["_kb_id"] for row in rows}, allowed)

    def test_shumei_recall(self):
        """「数媒」这个简称原版子串匹配不到任何竞赛；现在应命中数字艺术设计大赛。"""
        r = local_match_from_kb({"major": "数媒"}, top_n=10)
        names = [m["name"] for m in r]
        self.assertTrue(r, "「数媒」应能召回结果")
        self.assertIn("未来设计师·全国高校数字艺术设计大赛", names)

    def test_shichuan_recall(self):
        """「视传」应命中广告艺术大赛（原版会漏）。"""
        r = local_match_from_kb({"major": "视传"}, top_n=10)
        names = [m["name"] for m in r]
        self.assertIn("全国大学生广告艺术大赛", names)

    def test_computer_recall(self):
        r = local_match_from_kb({"major": "计算机", "interests": "算法"}, top_n=10)
        names = [m["name"] for m in r]
        self.assertIn("中国大学生计算机设计大赛", names)

    def test_scores_are_valid(self):
        r = local_match_from_kb({"major": "人工智能"}, top_n=10)
        for m in r:
            self.assertTrue(0 <= int(m["match_score"]) <= 100)

    def test_empty_profile(self):
        self.assertEqual(local_match_from_kb({}, top_n=5), [])


if __name__ == "__main__":
    unittest.main()
