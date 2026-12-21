from uuid import uuid4

from fastapi.testclient import TestClient

import main
from services import account_plans, match_history
from storage import Storage


def test_plan_account_isolation_and_retry(tmp_path, monkeypatch):
    db = Storage(str(tmp_path / "plans.db"))
    monkeypatch.setattr(account_plans, "get_storage", lambda: db)
    monkeypatch.setattr(account_plans, "_redis_enabled", lambda: False)

    async def owner(request):
        return request.headers["authorization"]

    monkeypatch.setattr(match_history, "match_owner", owner)
    client = TestClient(main.app)
    path = "/api/plans"
    assert client.get(path).status_code == 401
    for user in ("alice", "bob", "alice"):
        plan = dict(name=user, process=[], learning=[], experience="", timePlan="4h")
        assert client.put(path + "/5", headers={"Authorization": user}, json=plan).is_success
    plan["name"] = "older"
    assert client.put(path + "/5?only_if_missing=true", headers={"Authorization": "alice"}, json=plan).is_success
    for user in ("alice", "bob"):
        headers = {"Authorization": user}
        assert [p["name"] for p in client.get(path, headers=headers).json()["items"]] == [user]
        assert client.delete(path + "/5", headers=headers).is_success
        assert not client.get(path, headers=headers).json()["items"]


def test_saved_stream_checks_owner(monkeypatch):
    async def owner(request):
        return request.headers["authorization"]

    monkeypatch.setattr(match_history, "match_owner", owner)
    monkeypatch.setattr(match_history, "get", lambda user, key: {"status": "done"} if user == "alice" else None)
    client = TestClient(main.app)
    url = f"/api/matches/{uuid4()}/stream"
    assert '"done"' in client.get(url, headers={"Authorization": "alice"}).text
    assert '"not_found"' in client.get(url, headers={"Authorization": "bob"}).text
