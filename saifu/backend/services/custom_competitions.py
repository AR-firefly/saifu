"""Store private competitions and administrator submissions in separate collections."""
import json
from datetime import datetime
from services.registration import CHINA, china_now
from pydantic import model_validator
import time
import unicodedata
import re
from difflib import SequenceMatcher
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import uuid4

from pydantic import AnyHttpUrl, BaseModel, Field, StringConstraints

from services.budget import REDIS_KEY_PREFIX, _redis_enabled, _redis_command
from services.knowledge_base import COMPETITION_FACTS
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


class Publication(CompetitionDetails):
    registration_start: datetime | None = None
    registration_end: datetime | None = None
    notice_url: AnyHttpUrl | None = None

    @model_validator(mode="after")
    def check_window(self):
        fields = (self.registration_start, self.registration_end, self.notice_url)
        if any(fields):
            if not self.registration_end or not self.notice_url:
                raise ValueError("请填写报名截止时间与官方通知，开始时间可选")
            for field in ("registration_start", "registration_end"):
                value = getattr(self, field)
                if value is None:
                    continue
                setattr(self, field, value.astimezone(CHINA) if value.tzinfo else value.replace(tzinfo=CHINA))
            if self.registration_start and self.registration_start >= self.registration_end:
                raise ValueError("截止时间必须晚于开始时间")
        return self


class CompetitionInput(CompetitionDetails):
    destination: Literal["private", "review"]


class DuplicateQuery(BaseModel):
    name: ShortText = ''
    organizer: ShortText = ''
    url: Annotated[str, StringConstraints(max_length=500)] = ''


class RejectionInput(BaseModel):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


def normalize_label(value):
    return ''.join(char for char in unicodedata.normalize('NFKC', value or '').casefold() if char.isalnum())


def normalize_url(value):
    try:
        url = urlsplit((value or '').strip())
        if url.scheme not in {'https', 'http'} or not url.hostname:
            return ''
        # Ignore scheme, trailing slash, and fragments, but keep query strings that may identify an event.
        port = f':{url.port}' if url.port not in (None, 80, 443) else ''
        query = '?' + url.query if url.query else ''
        return url.hostname.removeprefix('www.') + port + url.path.rstrip('/') + query
    except ValueError:
        return ''


def find_duplicates(query):
    name, organizer, url = normalize_label(query.name), normalize_label(query.organizer), normalize_url(query.url)
    if not name and not url:
        return []
    baseline = {entry['id']: entry for entry in COMPETITION_FACTS.values()}
    candidates = []
    for source, records in [('knowledge', baseline.values()), ('published', list_records('public'))]:
        for entry in records:
            names = [entry['name'], entry.get('full_name'), *re.split(r'[;；、,，/|]', entry.get('alt_name') or '')]
            labels = [normalize_label(value) for value in names if value]
            same_name = bool(name and name in labels)
            same_url = bool(url and url == normalize_url(entry.get('url')))
            same_organizer = bool(organizer and organizer == normalize_label(entry.get('organizer')))
            similarity = max((SequenceMatcher(None, name, other).ratio() for other in labels if min(len(name), len(other)) >= 4), default=0)
            contains_name = any(min(len(name), len(other)) >= 3 and (name in other or other in name) for other in labels)
            similar = not same_name and (contains_name or similarity >= (0.70 if same_organizer else 0.82))
            if not (same_name or same_url or similar):
                continue
            reasons = [label for matches, label in [(same_name, '名称或别名一致'), (same_url, '公开链接一致'),
                       (similar, '赛事名称相似'), (same_organizer, '主办单位一致')] if matches]
            score = 100 * same_url + 80 * same_name + 20 * same_organizer + (10 * similarity if similar else 0)
            candidates.append((score, {'id': entry['id'], 'name': entry['name'], 'source': source,
                                       'organizer': entry.get('organizer') or '', 'reasons': reasons}))
    return [item for _, item in sorted(candidates, key=lambda candidate: candidate[0], reverse=True)[:8]]


def _key(collection):
    return f"{REDIS_KEY_PREFIX}:custom-competitions:{collection}"


def _write(entries, expected=None, deletes=()):
    if not _redis_enabled():
        return get_storage().save_custom_competitions(entries, expected, deletes)
    writes = [[_key(collection), record['id'], json.dumps(record, ensure_ascii=False)] for collection, record in entries]
    check = [_key(expected[0]), expected[1]['id'], json.dumps(expected[1], ensure_ascii=False)] if expected else []
    script = """
    local check = cjson.decode(ARGV[1])
    if #check > 0 and redis.call('HGET', check[1], check[2]) ~= check[3] then return 0 end
    for _, row in ipairs(cjson.decode(ARGV[2])) do redis.call('HSET', row[1], row[2], row[3]) end
    for _, row in ipairs(cjson.decode(ARGV[3])) do redis.call('HDEL', row[1], row[2]) end
    return 1
    """
    removals = [[_key(collection), item_id] for collection, item_id in deletes]
    return bool(_redis_command(["EVAL", script, 0, json.dumps(check), json.dumps(writes), json.dumps(removals)]))


def save(owner, body):
    record = body.model_dump(mode="json", exclude={"destination"})
    record.update(id=f"custom-{uuid4()}", created_at=time.time())
    if body.destination == 'review':
        record['status'] = 'pending'
        record['submission_id'] = record['id'].replace('custom-', 'submission-', 1)
        submission = {**record, 'id': record['submission_id'],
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
    public = body.model_dump(mode="json", include=set(CompetitionDetails.model_fields))
    public.update(id=public_id, created_at=time.time())
    if isinstance(body, Publication) and body.notice_url:
        public["registration"] = {
            "source": body.organizer or "管理员核验的公开通知",
            "notice_url": str(body.notice_url),
            "start": body.registration_start.isoformat(timespec="minutes") if body.registration_start else None,
            "end": body.registration_end.isoformat(timespec="minutes"),
            "verified_at": china_now().isoformat(timespec="minutes"),
        }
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
    updated = {**record, **{key: public[key] for key in CompetitionDetails.model_fields}, 'updated_from_public': True, 'registration': public.get('registration')}
    return updated if _write([(owner, updated)], (owner, record)) else None


def delete_private(owner, private_id):
    private = get(owner, private_id)
    if private is None:
        return None
    deletes = [(owner, private_id)]
    if private.get('status') == 'pending':
        submission_id = private.get('submission_id') or private_id.replace('custom-', 'submission-', 1)
        pending = get('pending', submission_id)
        if pending and pending.get('status') == 'pending' and pending.get('submitted_by') == owner and pending.get('private_id') == private_id:
            return _write([], ('pending', pending), [*deletes, ('pending', submission_id)])
    return _write([], (owner, private), deletes)


def update_private(owner, private_id, body):
    private = get(owner, private_id)
    if private is None:
        return None
    updated = {**private, **body.model_dump(mode='json'), 'updated_at': time.time()}
    if any(private.get(key) != updated.get(key) for key in ("name", "url", "timing", "organizer")):
        updated.pop("registration", None)
    if not _write([(owner, updated)], (owner, private)):
        return False
    return updated


def reject(submission_id, reason):
    submission = get('pending', submission_id)
    if not submission or submission.get('status') != 'pending':
        return False
    owner = submission['submitted_by']
    private_id = submission.get('private_id') or f'custom-{uuid4()}'
    private = get(owner, private_id) or {**{key: submission.get(key) for key in CompetitionDetails.model_fields},
                                        'id': private_id, 'created_at': submission['created_at']}
    outcome = {'status': 'rejected', 'rejection_reason': reason, 'reviewed_at': time.time()}
    return _write([(owner, {**private, **outcome}), ('pending', {**submission, **outcome})], ('pending', submission))
