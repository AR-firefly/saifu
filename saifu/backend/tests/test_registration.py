from datetime import datetime
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from services import registration, search
from services.custom_competitions import Publication
from services.citation import verify_competition_claims
from services.ics_export import competitions_to_events


def test_window_boundaries_and_rollover():
    window = registration.WINDOWS["27"]
    for instant, expected in [
        ("2026-10-08T09:59", "upcoming"),
        ("2026-10-08T10:00", "open"),
        ("2026-12-18T13:59", "open"),
        ("2026-12-18T14:00", "closed"),
        ("2027-01-01T00:00", "pending"),
    ]:
        now = datetime.fromisoformat(instant).replace(tzinfo=registration.CHINA)
        assert registration.status(window, now) == expected
        assert registration.status(dict(window, verified_at=None), now) == "pending"


def test_reference_dates_are_not_deadlines():
    row = registration.annotate({"name": "示例", "timing": "2028-10-01", "registration_deadline": "2028-10-01"})
    assert row["registration_status"] == "pending"
    assert not row["registration_deadline"]
    assert not competitions_to_events([row])
    items = [{"name": "甲赛", "registration_deadline": "2028-10-01"}]
    verify_competition_claims(items, [{"title": "乙赛", "content": "报名截止2028-10-01"}])
    assert not items[0]["_claim_checks"][0]["verified"]


def test_publication_requires_complete_notice():
    fields = dict(name="测试赛", registration_start="2028-01-01T08:00",
                  registration_end="2028-02-01T08:00")
    with pytest.raises(ValidationError):
        Publication(**fields)
    fields["notice_url"] = "https://example.org/notice"
    assert Publication(**fields).registration_start.tzinfo == registration.CHINA
    with pytest.raises(ValidationError):
        Publication(**dict(fields, registration_end=fields["registration_start"]))


def test_dynamic_search_year():
    for month, adjacent in [(1, "2028"), (12, "2030")]:
        with patch.object(search, "china_now", return_value=datetime(2029, month, 1)):
            queries = search.generate_search_queries({"major": "计算机", "skills": "Python"})
            text = " ".join(queries)
            assert "2029" in text and adjacent in text
            assert "2026" not in text and "{year}" not in text


def test_inclusive_beijing_dates():
    window = registration.WINDOWS["12"]
    for instant, expected in [
        ("2026-10-31T23:59", "upcoming"),
        ("2026-11-01T00:00", "open"),
        ("2027-01-20T23:59", "open"),
        ("2027-01-21T00:00", "closed"),
    ]:
        now = datetime.fromisoformat(instant).replace(tzinfo=registration.CHINA)
        assert registration.status(window, now) == expected
        assert registration.status(registration.WINDOWS["20"], now) == "pending"


def test_verified_deadline_without_start():
    window = dict(notice_url="https://example.org/notice", verified_at="2026-12-01",
                  end="2026-12-21T14:00+08:00")
    before = datetime(2026, 12, 21, 13, 59, tzinfo=registration.CHINA)
    cutoff = before.replace(hour=14, minute=0)
    row = registration.annotate({"registration": window}, before)
    assert row["registration_status"] == "pending"
    assert row["registration_deadline"] == "2026-12-21"
    assert registration.status(window, cutoff) == "closed"
    assert registration.status(dict(window, start=None), cutoff) == "closed"
    assert registration.status(dict(window, notice_url=None), cutoff) == "pending"
    assert registration.status(dict(window, verified_at=None), cutoff) == "pending"
    day = dict(window, end="2026-12-21")
    assert registration.status(day, cutoff) == "pending"
    assert registration.status(day, cutoff.replace(day=22)) == "closed"
    assert registration.status(day, cutoff.replace(year=2027)) == "pending"


def test_publication_with_deadline_only():
    fields = dict(name="截止日测试", registration_end="2026-12-21T14:00",
                  notice_url="https://example.org/notice")
    assert Publication(**fields).registration_start is None
    with pytest.raises(ValidationError):
        Publication(**dict(fields, registration_end=None))
    with pytest.raises(ValidationError):
        Publication(**dict(fields, notice_url=None))
