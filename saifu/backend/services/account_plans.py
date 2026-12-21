import json

from services.budget import REDIS_KEY_PREFIX, _redis_enabled, _redis_command
from storage import get_storage


def list_records(owner):
    if _redis_enabled():
        raw = _redis_command(["HVALS", f"{REDIS_KEY_PREFIX}:plans:{owner}"])
        items = [json.loads(row) for row in raw or []]
    else:
        items = get_storage().list_plans(owner)
    return sorted(items, key=lambda item: item["created_at"], reverse=True)


def save(owner, record, only_if_missing=False):
    if _redis_enabled():
        _redis_command(["HSETNX" if only_if_missing else "HSET", f"{REDIS_KEY_PREFIX}:plans:{owner}", record["id"], json.dumps(record, ensure_ascii=False)])
    else:
        get_storage().save_plan(owner, record, only_if_missing)


def delete(owner, plan_id):
    if _redis_enabled():
        _redis_command(["HDEL", f"{REDIS_KEY_PREFIX}:plans:{owner}", plan_id])
    else:
        get_storage().delete_plan(owner, plan_id)
