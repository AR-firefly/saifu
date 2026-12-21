"""在读层次、每周时间及无新字段画像的回归测试。"""
from unittest.mock import patch

from match import engine
from services.eligibility import eligible, workload
from services.knowledge_base import local_match_from_kb
from services.match_history import new_record
from services.planning import generate_plan
from services.schemas import ProfileInput


def test_same_grade_different_levels_and_legacy():
    entry = {"name": "编程开发挑战赛", "requirements": "仅限本科及以上学历参加"}
    profile = {"grade": "大二", "skills": "编程开发"}
    assert local_match_from_kb(profile, entries=[entry])
    assert local_match_from_kb(dict(profile, education_level="本科"), entries=[entry])
    junior = dict(profile, education_level="专科（高职）")
    assert not local_match_from_kb(junior, entries=[entry])
    for text in ("高职组、本科组分别报名", "职业院校在校生", "指导教师须本科及以上", "在校大学生", ""):
        assert eligible(text, junior)
    assert not eligible("仅限本科生", {"education_level": "硕士"})


def test_filtered_public_match_cannot_return_through_model():
    public = {"id": "public-1", "name": "软件开发公开赛", "requirements": "仅限本科生"}
    evidence = [{"title": public["name"], "content": public["requirements"], "url": "https://example.org"}]
    model = {"name": public["name"], "match_score": 92}
    with patch.object(engine.custom_competitions, "list_records", return_value=[public]), \
         patch.object(engine, "search_competitions", return_value=evidence), \
         patch.object(engine, "call_deepseek_json", side_effect=[[model], [model]]):
        result = engine.match_competitions({"education_level": "专科", "major": "软件工程"})
    assert all(row["name"] != public["name"] for row in result["open"] + result["upcoming"] + result["pending"] + result["closed"])


def test_time_budget_only_changes_explicit_weekly_load():
    options = [{"name": "编程开发甲", "requirements": "每周至少投入 12 小时"},
               {"name": "编程开发乙", "requirements": "总决赛 12 小时"}]
    profile = {"skills": "编程开发", "time_commitment": "少于 5 小时"}
    rows = local_match_from_kb(profile, entries=options)
    assert rows[0]["name"] == "编程开发乙"
    assert "超出" in rows[1]["match_reason"]
    assert workload("每周至少投入 12 小时", "暂不确定") == (0, "")


def test_profile_history_prompt_and_plan(monkeypatch):
    data = ProfileInput(education_level="本科", time_commitment="少于 5 小时").model_dump()
    snapshot = new_record("demo", data)["profile"]
    prompt = engine._build_profile_text(snapshot)
    assert "本科" in prompt and "少于 5 小时" in prompt and "报名费预算" not in prompt
    monkeypatch.setenv("SAIFU_DEMO_MODE", "1")
    plan = generate_plan({"name": "测试赛"}, snapshot["education_level"], snapshot["time_commitment"])
    assert "本科" in plan["process"][0] and "每周" in plan["timePlan"]
