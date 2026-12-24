"""账号规划存储也要保留逐周计划，不能只保存旧的四字段。"""
from fastapi.testclient import TestClient

import main
from services import account_plans, match_history
from storage import Storage


def test_account_plan_round_trip_keeps_weekly_fields(tmp_path, monkeypatch):
    db = Storage(str(tmp_path / "plans.db"))
    monkeypatch.setattr(account_plans, "get_storage", lambda: db)
    monkeypatch.setattr(account_plans, "_redis_enabled", lambda: False)

    async def owner(request):
        return request.headers["authorization"]

    monkeypatch.setattr(match_history, "match_owner", owner)
    client = TestClient(main.app)
    payload = {
        "name": "全国大学生数学建模竞赛",
        "process": ["报名"],
        "timePlan": "按第 1 周、第 2 周安排",
        "learning": ["看 B站"],
        "experience": "多练",
        "weeklyPlan": [{
            "week": 1,
            "focus": "基础起步",
            "tasks": [{"task": "完成基础自测", "hours": 1.5, "outcome": "运行截图"}],
            "totalHours": 1.5,
        }],
        "weeklyBudget": 4,
        "weeklyBudgetNote": "你填写「少于 5 小时」，本规划按每周 4 小时安排。",
        "startDate": "2026-12-24",
        "updatedAt": "2026-12-24",
        "flow": {
            "type": "official",
            "deliverable": "参赛论文与支撑材料",
            "steps": [{"title": "报名", "action": "按要求报名", "deliverable": "报名确认"}],
        },
        "learningPath": [{"stage": "前置知识", "title": "Python 数据处理", "learn": "读 CSV",
                          "practice": "画图", "output": "脚本和图", "resources": ["搜索关键词"]}],
        "experienceTips": [{"stage": "提交前", "tip": "换一台电脑复跑代码"}],
        "timeFit": {"status": "tight", "weeklyHours": 4, "plannedHours": 16,
                    "availableHours": 12, "shortfallHours": 4},
    }
    saved = client.put("/api/plans/5", headers={"Authorization": "alice"}, json=payload)
    assert saved.is_success, saved.text
    assert saved.json()["plan"]["weeklyBudget"] == 4
    assert saved.json()["plan"]["weeklyBudgetNote"] == payload["weeklyBudgetNote"]
    assert saved.json()["plan"]["weeklyPlan"] == payload["weeklyPlan"]
    for key in ("startDate", "updatedAt", "flow", "learningPath", "experienceTips", "timeFit"):
        assert saved.json()["plan"][key] == payload[key]

    listed = client.get("/api/plans", headers={"Authorization": "alice"})
    assert listed.is_success
    item = listed.json()["items"][0]
    assert item["weeklyPlan"] == payload["weeklyPlan"]
    assert item["weeklyBudget"] == 4
    assert item["weeklyBudgetNote"] == payload["weeklyBudgetNote"]
    assert item["flow"] == payload["flow"]
    assert item["learningPath"] == payload["learningPath"]
    assert item["timeFit"] == payload["timeFit"]

    # 旧账号记录没有这些字段时仍能读取。
    old = {key: value for key, value in payload.items()
           if key not in ("weeklyPlan", "weeklyBudget", "weeklyBudgetNote")}
    old = {key: value for key, value in old.items()
           if key not in ("startDate", "updatedAt", "flow", "learningPath", "experienceTips", "timeFit")}
    saved_old = client.put("/api/plans/17", headers={"Authorization": "alice"}, json=old)
    assert saved_old.is_success
    old_items = {str(p["id"]): p for p in client.get("/api/plans", headers={"Authorization": "alice"}).json()["items"]}
    assert old_items["17"]["weeklyPlan"] == []
    assert old_items["17"]["weeklyBudget"] is None
    assert old_items["17"]["flow"] is None
    assert old_items["17"]["learningPath"] == []
    assert old_items["17"]["startDate"] == ""
