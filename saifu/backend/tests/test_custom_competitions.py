from fastapi.testclient import TestClient

import main
from match import engine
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
    assert client.get(f"{api}?summary=true", headers=alice).json()["items"] == [{"id": item["id"], "name": item["name"]}]
    assert client.get(f"{api}?summary=true", headers=bob).json()["items"] == []
    detail = f"{api}/{item['id']}"
    assert client.get(detail, headers=alice).json()["item"]["id"] == item["id"]
    assert client.get(detail, headers=bob).status_code == 404
    assert client.put(detail, headers=bob, json={"name": "他人修改"}).status_code == 404
    assert client.put(detail, headers=alice, json={"name": "院系内部设计赛", "timing": "每年六月"}).json()["item"]["timing"] == "每年六月"
    assert client.get(api, headers=bob).json()["items"] == []
    assert client.get(api).status_code == 401
    assert client.post("/api/plan", headers=bob, json={"competitionId": item["id"]}).status_code == 404
    plan = client.post("/api/plan", headers=alice, json={"competitionId": item["id"]})
    assert plan.status_code == 200, plan.text
    assert plan.json()["plan"]["name"] == item["name"]

    submission = {"name": "公开设计赛", "destination": "review"}
    assert client.post(api, headers=alice, json=submission).status_code == 422
    assert client.post(api, headers=alice, json={**submission, "organizer": "设计协会"}).status_code == 422
    result = client.post(api, headers=alice, json={**submission, "url": "https://example.org/review"})
    assert result.status_code == 200, result.text
    submitted_private = result.json()["item"]
    assert submitted_private["status"] == "pending"
    assert client.get("/api/messages", headers=alice).json()["items"] == []
    assert [record["id"] for record in client.get(api, headers=alice).json()["items"]] == [submitted_private["id"], item["id"]]
    assert client.get("/api/public-custom-competitions").json()["items"] == []
    inbox = "/api/admin/competition-submissions"
    assert client.get(inbox, headers=alice).status_code == 401
    admin = {"authorization": "admin"}
    pending = client.get(inbox, headers=admin).json()["items"]
    assert [record["name"] for record in pending] == ["公开设计赛"]
    publish = f"{inbox}/{pending[0]['id']}/publish"
    edited = {"name": "全国公开设计赛", "organizer": "设计协会", "format": "初赛和决赛", "requirements": "要求提交设计报告", "url": "https://www.example.org/design/"}
    assert client.post(publish, headers=alice, json=edited).status_code == 401
    published = client.post(publish, headers=admin, json=edited)
    assert published.status_code == 200, published.text
    public_item = published.json()["item"]
    assert client.get(inbox, headers=admin).json()["items"] == []
    assert client.get("/api/public-custom-competitions").json()["items"] == [public_item]
    duplicates = '/api/admin/competition-duplicates'
    assert client.post(duplicates, headers=alice, json={'name': edited['name']}).status_code == 401
    assert client.post(duplicates, headers=admin, json={'name': '院系内部设计赛'}).json()['items'] == []
    matches = client.post(duplicates, headers=admin, json={'name': '其他名字', 'url': 'http://example.org/design'}).json()['items']
    assert matches[0]['id'] == public_item['id'] and '公开链接一致' in matches[0]['reasons']
    assert any(row['source'] == 'knowledge' for row in client.post(duplicates, headers=admin, json={'name': '蓝桥杯'}).json()['items'])
    monkeypatch.delenv('SAIFU_DEMO_MODE')
    monkeypatch.setattr(engine, 'search_competitions', lambda queries: [])
    match = engine.match_competitions({'major': '设计', 'skills': '设计报告'})
    assert any(result['_kb_id'] == public_item['id'] for result in match['pending'])
    assert not any(result['_kb_id'] in {item['id'], submitted_private['id']} for result in match['pending'])
    assert client.post(publish, headers=admin, json=edited).status_code == 409
    original = client.get(api, headers=alice).json()["items"][0]
    assert original["name"] == "公开设计赛" and original["public_id"] == public_item["id"]
    assert client.get("/api/messages", headers=alice).json()["items"][0]["competition_id"] == public_item["id"]
    assert [entry["kind"] for entry in client.get("/api/messages", headers=bob).json()["items"]] == ["publication"]
    announcement = {"title": "服务公告", "body": "周六进行例行维护"}
    assert client.post("/api/admin/announcements", headers=alice, json=announcement).status_code == 401
    created = client.post("/api/admin/announcements", headers=admin, json=announcement)
    assert created.status_code == 200
    assert [entry["kind"] for entry in client.get("/api/messages").json()["items"]] == ["announcement", "publication"]
    assert [entry["kind"] for entry in client.get("/api/messages", headers=bob).json()["items"]] == ["announcement", "publication"]
    assert [entry["kind"] for entry in client.get("/api/messages", headers=alice).json()["items"]] == ["announcement", "competition"]
    update = f"{api}/{original['id']}/apply-public"
    assert client.post(update, headers=bob).status_code == 404
    updated = client.post(update, headers=alice).json()["item"]
    assert updated["id"] == original["id"] and updated["updated_from_public"]
    assert updated["name"] == "全国公开设计赛" and updated["format"] == "初赛和决赛"
    assert client.get(api, headers=bob).json()["items"] == []

    waiting = client.post(api, headers=alice, json={"name": "另一个待审核赛", "destination": "review", "url": "https://example.org/waiting"}).json()["item"]
    assert client.put(f"{api}/{waiting['id']}", headers=alice, json={"name": "私有版改名"}).json()["item"]["status"] == "pending"
    assert client.get(inbox, headers=admin).json()["items"][0]["name"] == "另一个待审核赛"
    rejection = f"{inbox}/{waiting['submission_id']}/reject"
    assert client.post(rejection, headers=admin, json={"reason": " "}).status_code == 422
    assert client.post(rejection, headers=bob, json={"reason": "不公开"}).status_code == 401
    assert client.post(rejection, headers=admin, json={"reason": "缺少公开赛规"}).status_code == 200
    rejected = next(record for record in client.get(api, headers=alice).json()["items"] if record["id"] == waiting["id"])
    assert rejected["status"] == "rejected" and rejected["rejection_reason"] == "缺少公开赛规"
    assert any(entry["body"] == "缺少公开赛规" for entry in client.get("/api/messages", headers=alice).json()["items"])
    assert not any(entry["body"] == "缺少公开赛规" for entry in client.get("/api/messages", headers=bob).json()["items"])
    assert client.delete(f"{api}/{waiting['id']}", headers=bob).status_code == 404
    assert client.delete(f"{api}/{waiting['id']}", headers=alice).status_code == 200
    assert client.delete(f"{api}/{original['id']}", headers=alice).status_code == 200
    assert client.get(f"/api/public-custom-competitions/{public_item['id']}").status_code == 200

    withdrawn = client.post(api, headers=alice, json={"name": "撤回赛", "destination": "review", "url": "https://example.org/withdraw"}).json()["item"]
    assert client.delete(f"{api}/{withdrawn['id']}", headers=alice).status_code == 200
    assert client.get(inbox, headers=admin).json()["items"] == []
