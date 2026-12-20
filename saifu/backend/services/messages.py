"""Build the inbox from public notices and the account's private review outcomes."""
import time
from typing import Annotated
from uuid import uuid4

from pydantic import BaseModel, StringConstraints

from services import custom_competitions


class AnnouncementInput(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


def publish_announcement(body: AnnouncementInput):
    item = {**body.model_dump(), 'id': f'announcement-{uuid4()}', 'created_at': time.time(), 'kind': 'announcement'}
    custom_competitions._write([('announcements', item)])
    return item


def inbox(owner):
    items = custom_competitions.list_records('announcements')
    published = {record['id']: record for record in custom_competitions.list_records('public')}
    personal = set()
    if owner:
        for record in custom_competitions.list_records(owner):
            if record.get('status') == 'rejected':
                items.append({'id': f"review-{record['id']}", 'kind': 'competition',
                              'title': f"「{record['name']}」未通过审核", 'body': record['rejection_reason'],
                              'created_at': record['reviewed_at']})
                continue
            public_id = record.get('public_id')
            if record.get('status') != 'approved' or not public_id:
                continue
            name = record.get('published_name')
            published_at = record.get('published_at')
            if not name or not published_at:
                public = published.get(public_id)
                if not public:
                    continue
                name, published_at = public['name'], public['created_at']
            personal.add(public_id)
            items.append({
                'id': f"review-{record['id']}", 'kind': 'competition',
                'title': f"「{name}」已通过审核",
                'body': '管理员已发布公开版。你可以直接查看公开资料，或在竞赛面板选择是否更新私有副本。',
                'created_at': published_at,
                'competition_id': public_id,
            })
    items.extend({
        'id': f'publication-{public_id}', 'kind': 'publication', 'title': f"新增公开竞赛「{record['name']}」",
        'body': '管理员已核验并发布，可查看竞赛详情。', 'created_at': record['created_at'],
        'competition_id': public_id,
    } for public_id, record in published.items() if public_id not in personal)
    return sorted(items, key=lambda item: item['created_at'], reverse=True)
