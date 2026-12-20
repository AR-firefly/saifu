"""匹配引擎离线测试 —— mock 掉搜索与 LLM，验证主流程与 KB 兜底。"""
import unittest
from unittest.mock import patch

from match import engine


class TestMatchFlow(unittest.TestCase):
    def test_full_flow_with_mocked_llm(self):
        profile = {"major": "计算机", "grade": "大二", "skills": "Python", "goals": ["保研加分"]}
        fake_search = [{"title": "蓝桥杯报名", "url": "https://x", "content": "蓝桥杯报名截止2026-12-20"}]
        events = []

        def fake_search_batch(queries, on_batch):
            on_batch("Bing", 1, len(queries), fake_search)
            return fake_search

        def fake_llm(messages, **kwargs):
            # 无论 open/closed/review 都返回同一条
            return [{
                "type": "competition", "name": "蓝桥杯", "match_score": 88,
                "match_reason": "专业匹配度:高;年级/时间合适度:合适;兴趣/目标契合度:契合",
                "registration_deadline": "2026-12-20", "fee_amount": "免费",
                "official_url": "https://dasai.lanqiao.cn",
            }]

        with patch.object(engine, "search_competitions", side_effect=fake_search_batch), \
             patch.object(engine, "call_deepseek_json", side_effect=fake_llm):
            result = engine.match_competitions(profile, on_progress=lambda *event: events.append(event))

        self.assertTrue(result["success"])
        self.assertGreater(len(result["open"]), 0)
        self.assertIn("kb_matches_count", result)
        self.assertEqual([event[0] for event in events], ["search", "search_batch", "score", "upcoming", "candidates", "verify"])
        self.assertEqual(events[1][2], [{"title": "蓝桥杯报名", "url": "https://x"}])
        # 每条结果都有 match_score（schema 校验已把字符串/越界值规范化）
        for m in result["open"]:
            self.assertTrue(0 <= int(m.get("match_score", 0)) <= 100)

    def test_search_failure_fallback_to_kb(self):
        """联网搜索失败但有本地知识库结果时，应返回 KB 兜底而不是报错。"""
        profile = {"major": "数媒"}
        with patch.object(engine, "search_competitions", return_value=[]):
            result = engine.match_competitions(profile)

        self.assertTrue(result["success"])
        self.assertIn("note", result)
        self.assertGreater(len(result["open"]), 0)

    def test_published_candidate_keeps_its_id_when_model_finds_the_same_event(self):
        approved = {"id": "public-test", "name": "交互设计挑战赛", "requirements": "交互设计与界面设计",
                    "url": "https://example.org/contest"}
        model_item = {"name": approved["name"], "type": "competition", "match_score": 90,
                      "official_url": approved["url"]}
        profile = {"major": "交互设计", "skills": "界面设计"}
        with patch.object(engine.custom_competitions, "list_records", return_value=[approved]) as source, \
             patch.object(engine, "search_competitions", return_value=[{"title": approved["name"], "url": approved["url"], "content": "交互设计"}]), \
             patch.object(engine, "call_deepseek_json", return_value=[model_item]) as model:
            result = engine.match_competitions(profile)
        source.assert_called_once_with("public")
        matching = [item for item in result["open"] if item["name"] == approved["name"]]
        self.assertEqual([item.get("_kb_id") for item in matching], [approved["id"]])
        self.assertIn("管理员核验的公开候选", model.call_args_list[0].kwargs["messages"][0]["content"])


if __name__ == "__main__":
    unittest.main()
