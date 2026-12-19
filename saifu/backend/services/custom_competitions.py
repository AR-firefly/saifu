"""Store private competitions and administrator submissions in separate collections."""
import json
import time
from typing import Annotated
from uuid import uuid4

from pydantic import AnyHttpUrl, BaseModel, Field, StringConstraints

from services.budget import REDIS_KEY_PREFIX, _redis_enabled, _redis_command
from storage import get_storage


ShortText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)]


class CompetitionInput(BaseModel):
    name: Annotated[ShortText, Field(min_length=1)]
    organizer: ShortText = ""
    timing: ShortText = ""
    fee: ShortText = ""
    form: ShortText = ""
    url: AnyHttpUrl | None = None
    requirements: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1500)] = ""
    destination: Annotated[str, Field(pattern="^(private|review)$")]


def _key(collection):
    return f"{REDIS_KEY_PREFIX}:custom-competitions:{collection}"


def save(owner, body):
    record = body.model_dump(mode="json", exclude={"destination"})
    record.update(id=f"custom-{uuid4()}", created_at=time.time())
    collection = owner if body.destination == "private" else "pending"
    if collection == "pending":
        record.update(submitted_by=owner, status="pending")
    if _redis_enabled():
        _redis_command(["HSET", _key(collection), record["id"], json.dumps(record, ensure_ascii=False)])
    else:
        get_storage().save_custom_competition(collection, record)
    return record


def list_records(collection):
    if _redis_enabled():
        records = [json.loads(item) for item in _redis_command(["HVALS", _key(collection)]) or []]
    else:
        records = get_storage().list_custom_competitions(collection)
    return sorted(records, key=lambda item: item["created_at"], reverse=True)


def get(owner, competition_id):
    if not _redis_enabled():
        return get_storage().get_custom_competition(owner, competition_id)
    record = _redis_command(["HGET", _key(owner), competition_id])
    return json.loads(record) if record else None
