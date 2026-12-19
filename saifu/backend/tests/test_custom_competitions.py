from fastapi.testclient import TestClient

import main
from services import custom_competitions
from storage import Storage


def test_private_competitions_and_submissions_are_separate(tmp_path, monkeypatch):
    storage = Storage(str(tmp_path / "competitions.sqlite"))
    monkeypatch.setattr(custom_competitions, "get_storage", lambda: storage)
    monkeypatch.setattr(custom_competitions, "_redis_enabled", lambda: False)
    monkeypatch.setenv("SAIFU_DEMO_MODE", "1")

    async def owner(request):
        return request.headers["authorization"]

    monkeypatch.setattr(main.match_history, "match_owner", owner)
    monkeypatch.setattr(main, "_is_admin_request", lambda request: request.headers.get("authorization") == "admin")
    client = TestClient(main.app)
    api = "/api/custom-competitions"
    alice, bob = {"authorization": "user:1"}, {"authorization": "user:2"}
    private = client.post(api, headers=alice, json={"name": " 院系内部设计赛 ", "destination": "private"})
    assert private.status_code == 200, private.text
    item = private.json()["item"]
    assert item["name"] == "院系内部设计赛"
    assert client.get(api, headers=bob).json()["items"] == []
    assert client.get(api).status_code == 401
    assert client.post("/api/plan", headers=bob, json={"competitionId": item["id"]}).status_code == 404
    plan = client.post("/api/plan", headers=alice, json={"competitionId": item["id"]})
    assert plan.status_code == 200, plan.text
    assert plan.json()["plan"]["name"] == item["name"]

    submission = {"name": "公开设计赛", "destination": "review"}
    assert client.post(api, headers=alice, json=submission).status_code == 422
    result = client.post(api, headers=alice, json={**submission, "organizer": "设计协会"})
    assert result.status_code == 200, result.text
    assert result.json()["item"]["status"] == "pending"
    assert [record["id"] for record in client.get(api, headers=alice).json()["items"]] == [item["id"]]
    inbox = "/api/admin/competition-submissions"
    assert client.get(inbox, headers=alice).status_code == 401
    assert [record["name"] for record in client.get(inbox, headers={"authorization": "admin"}).json()["items"]] == ["公开设计赛"]
