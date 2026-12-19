from uuid import uuid4

from services import match_history
from services.schemas import ProfileInput
from storage import Storage


def test_history_keeps_distinct_private_records_after_reopen(tmp_path, monkeypatch):
    path = tmp_path / "history.sqlite"
    storage = Storage(str(path))
    monkeypatch.setattr(match_history, "get_storage", lambda: storage)
    monkeypatch.setattr(match_history, "_redis_enabled", lambda: False)
    first = match_history.new_record(str(uuid4()), ProfileInput(school="测试大学").model_dump())
    second = match_history.new_record(str(uuid4()), ProfileInput(school="另一所学校").model_dump())
    first.update(status="done", count=1, result={"open": [{"name": "蓝桥杯"}]})
    match_history.save("user:1", first)
    match_history.save("user:1", second)

    storage = Storage(str(path))
    assert match_history.get("user:2", first["task_id"]) is None
    assert match_history.get("user:1", first["task_id"])["result"] == first["result"]
    assert [r["task_id"] for r in match_history.list_records("user:1")] == [second["task_id"], first["task_id"]]
    assert match_history.list_records("user:2") == []
    monkeypatch.setattr(match_history, "_run_id", "after-restart")
    assert match_history.get("user:1", second["task_id"])["status"] == "interrupted"
    assert match_history.get("user:1", first["task_id"])["status"] == "done"
