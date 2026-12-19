"""Store private competitions and administrator submissions in separate collections."""
import json
import time
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import AnyHttpUrl, BaseModel, Field, StringConstraints

from services.budget import REDIS_KEY_PREFIX, _redis_enabled, _redis_command
from storage import get_storage


ShortText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)]


class CompetitionDetails(BaseModel):
    name: Annotated[ShortText, Field(min_length=1)]
    organizer: ShortText = ""
    timing: ShortText = ""
    fee: ShortText = ""
    form: ShortText = ""
    format: ShortText = ""
    work_type: ShortText = ""
    side_events: ShortText = ""
    url: AnyHttpUrl | None = None
    requirements: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1500)] = ""


class CompetitionInput(CompetitionDetails):
    destination: Literal["private", "review"]


def _key(collection):
    return f"{REDIS_KEY_PREFIX}:custom-competitions:{collection}"


def _write(entries, expected=None):
    if not _redis_enabled():
        return get_storage().save_custom_competitions(entries, expected)
    writes = [[_key(collection), record['id'], json.dumps(record, ensure_ascii=False)] for collection, record in entries]
    check = [_key(expected[0]), expected[1]['id'], json.dumps(expected[1], ensure_ascii=False)] if expected else []
    script = """
    local check = cjson.decode(ARGV[1])
    if #check > 0 and redis.call('HGET', check[1], check[2]) ~= check[3] then return 0 end
    for _, row in ipairs(cjson.decode(ARGV[2])) do redis.call('HSET', row[1], row[2], row[3]) end
    return 1
    """
    return bool(_redis_command(["EVAL", script, 0, json.dumps(check), json.dumps(writes)]))


def save(owner, body):
    record = body.model_dump(mode="json", exclude={"destination"})
    record.update(id=f"custom-{uuid4()}", created_at=time.time())
    if body.destination == 'review':
        record['status'] = 'pending'
        submission = {**record, 'id': record['id'].replace('custom-', 'submission-', 1),
                      'private_id': record['id'], 'submitted_by': owner}
        _write([(owner, record), ('pending', submission)])
    else:
        _write([(owner, record)])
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


def publish(submission_id, body):
    submission = get('pending', submission_id)
    if not submission or submission.get('status') != 'pending':
        return None
    owner = submission['submitted_by']
    private_id = submission.get('private_id') or f"custom-{uuid4()}"
    private = get(owner, private_id)
    if private is None:
        original = {key: submission.get(key) for key in CompetitionDetails.model_fields}
        private = {**original, 'id': private_id, 'created_at': submission['created_at']}
    public_id = 'public-' + private_id.removeprefix('custom-')
    public = {**body.model_dump(mode='json'), 'id': public_id, 'created_at': time.time()}
    approved = {**submission, 'status': 'approved', 'public_id': public_id}
    linked_private = {**private, 'status': 'approved', 'public_id': public_id,
                      'published_at': public['created_at'], 'published_name': public['name']}
    if not _write([('public', public), (owner, linked_private), ('pending', approved)], ('pending', submission)):
        return None
    return public


def apply_public_details(owner, private_id):
    record = get(owner, private_id)
    if not record or not record.get('public_id'):
        return None
    public = get('public', record['public_id'])
    if not public:
        return None
    updated = {**record, **{key: public[key] for key in CompetitionDetails.model_fields}, 'updated_from_public': True}
    return updated if _write([(owner, updated)], (owner, record)) else None
