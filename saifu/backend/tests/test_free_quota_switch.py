from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from starlette.requests import Request

import main


def test_pause_and_resume_free_quota(monkeypatch):
    request = Request({"type": "http", "headers": [], "client": ("127.0.0.1", 1234)})
    count = Mock(return_value=(False, 4))
    monkeypatch.setattr(main._storage, "increment_quota", count)
    monkeypatch.setattr(main, "FREE_QUOTA_ENABLED", False)
    for _ in range(5):
        main._require_server_key_quota(request, {})
    count.assert_not_called()

    monkeypatch.setattr(main, "FREE_QUOTA_ENABLED", True)
    with pytest.raises(HTTPException) as exc:
        main._require_server_key_quota(request, {})
    assert exc.value.status_code == 429
    count.assert_called_once_with("127.0.0.1", main.FREE_LIMIT_PER_CLIENT)
