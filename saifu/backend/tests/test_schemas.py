"""生成层校验测试 —— Pydantic 对 LLM 输出的字段级验收。"""
import unittest

from services.schemas import validate_competitions, validate_personal_summary


class TestValidateCompetitions(unittest.TestCase):
    def test_drop_empty_name(self):
        raw = [
            {"name": "蓝桥杯", "match_score": 90},
            {"name": "", "match_score": 80},
            {"match_score": 70},
        ]
        out = validate_competitions(raw)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["name"], "蓝桥杯")

    def test_coerce_score(self):
        self.assertEqual(validate_competitions([{"name": "A", "match_score": "85"}])[0]["match_score"], 85)
        self.assertEqual(validate_competitions([{"name": "A", "match_score": 200}])[0]["match_score"], 100)
        self.assertEqual(validate_competitions([{"name": "A", "match_score": -5}])[0]["match_score"], 0)
        self.assertEqual(validate_competitions([{"name": "A", "match_score": "abc"}])[0]["match_score"], 0)

    def test_preserve_extra_fields(self):
        out = validate_competitions([{"name": "A", "custom_flag": "yes"}])
        self.assertEqual(out[0]["custom_flag"], "yes")

    def test_non_list_input(self):
        self.assertEqual(validate_competitions("not a list"), [])
        self.assertEqual(validate_competitions(None), [])


class TestValidatePersonalSummary(unittest.TestCase):
    def test_defaults_when_empty(self):
        r = validate_personal_summary({})
        self.assertIn("advice", r)
        self.assertIn("time_plan", r["advice"])
        self.assertEqual(r["risks"], [])
        self.assertEqual(r["summary"], "")

    def test_risks_cleaned(self):
        r = validate_personal_summary({
            "risks": [{"type": "时间冲突", "detail": "d", "solution": "s"}, "bad", None],
            "summary": "一句话",
        })
        self.assertEqual(len(r["risks"]), 1)
        self.assertEqual(r["risks"][0]["type"], "时间冲突")


if __name__ == "__main__":
    unittest.main()
