"""检索层测试 —— bigram 打分 + 同义词展开，替代原「关键词子串包含」。"""
import unittest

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
