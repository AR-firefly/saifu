"""引用核验测试 —— difflib/子串校验（不依赖 LLM）。"""
import unittest

from services.citation import verify_claim, verify_competition_claims, normalize_text


class TestVerifyClaim(unittest.TestCase):
    def test_exact_substring(self):
        ok, score = verify_claim("2026-12-20", "报名截止日期是 2026-12-20，请勿错过")
        self.assertTrue(ok)
        self.assertEqual(score, 1.0)

    def test_fuzzy_match(self):
        ok, _ = verify_claim("12月20日", "报名截止 12月20日")
        self.assertTrue(ok)

    def test_no_match(self):
        ok, _ = verify_claim("2026-12-20", "这是一段完全无关的竞赛介绍")
        self.assertFalse(ok)

    def test_empty_inputs(self):
        self.assertFalse(verify_claim("", "来源")[0])
        self.assertFalse(verify_claim("内容", "")[0])

    def test_normalize(self):
        self.assertEqual(normalize_text(" 2026 - 12 - 20 "), "2026-12-20")


class TestVerifyCompetitionClaims(unittest.TestCase):
    def test_annotate_verified_and_unverified(self):
        comps = [
            {"name": "A赛", "registration_deadline": "2026-12-20", "fee_amount": "免费"},
            {"name": "B赛", "registration_deadline": "2030-01-01", "fee_amount": ""},
        ]
        sources = [{"title": "通知", "content": "A赛报名截止 2026-12-20"}]
        verify_competition_claims(comps, sources)

        # A 的 deadline 能在来源里查到
        self.assertTrue(comps[0]["_claim_checks"][0]["verified"])
        # B 的 deadline 查不到 -> 标 warning
        self.assertFalse(comps[1]["_claim_checks"][0]["verified"])
        self.assertIn("_claim_warning", comps[1])

    def test_skip_vague_values(self):
        comps = [{"name": "C赛", "registration_deadline": "未知", "fee_amount": "待公布"}]
        verify_competition_claims(comps, [])
        self.assertEqual(comps[0]["_claim_checks"], [])
        self.assertNotIn("_claim_warning", comps[0])


if __name__ == "__main__":
    unittest.main()
