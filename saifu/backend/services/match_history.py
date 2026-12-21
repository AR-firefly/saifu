"""Owned match records. Reuse the configured Upstash connection in production."""
import hashlib
import json
import os
import time
from uuid import UUID

import httpx
from fastapi import HTTPException, Request

from services.budget import _redis_enabled, _redis_pipeline, REDIS_KEY_PREFIX
from storage import get_storage


async def match_owner(request: Request) -> str:
    authorization = request.headers.get("authorization")
    if authorization:
        java = os.getenv("SAIFU_ACCOUNT_API_URL", "https://saifu-java.onrender.com").rstrip("/")
        try:
            async with httpx.AsyncClient(timeout=25, trust_env=False) as client:
                response = await client.get(f"{java}/api/profile/identity", headers={"Authorization": authorization})
            response.raise_for_status()
            identity = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise HTTPException(503, "账号服务暂时不可用，请稍后重试") from exc
        if not identity.get("success") or not isinstance(identity.get("user_id"), int):
            raise HTTPException(401, "登录已失效，请重新登录")
        return f"user:{identity['user_id']}"

    try:
        guest = UUID(request.headers.get("x-saifu-guest", ""))
        if guest.version != 4:
            raise ValueError
    except ValueError as exc:
        raise HTTPException(401, "缺少访客会话，请刷新页面后重试") from exc
    return "guest:" + hashlib.sha256(guest.bytes).hexdigest()


_run_id = os.urandom(16).hex()


def _summary(record):
    return {key: record[key] for key in ("task_id", "status", "created_at", "profile", "run_id", "count")}


def _visible(record):
    if record and record["status"] in ("queued", "processing") and record["run_id"] != _run_id:
        return {**record, "status": "interrupted", "error": "服务已重启，本次匹配中断，可以重新调研"}
    return record


def new_record(task_id, profile):
    return {"task_id": task_id, "status": "queued", "created_at": time.time(), "run_id": _run_id,
            "profile": {key: profile.get(key, "") for key in ("school", "major", "grade", "education_level", "time_commitment", "skills", "goals", "interests", "followups")},
            "progress": [], "count": 0, "result": None, "error": None}


def save(owner, record):
    if not _redis_enabled():
        get_storage().save_match_history(owner, record)
        return
    key = f"{REDIS_KEY_PREFIX}:matches:{owner}"
    _redis_pipeline([["HSET", key, record["task_id"], json.dumps(_summary(record), ensure_ascii=False)],
                     ["SET", f"{key}:{record['task_id']}", json.dumps(record, ensure_ascii=False)]])


def get(owner, task_id):
    if not _redis_enabled():
        return _visible(get_storage().get_match_history(owner, task_id))
    raw = _redis_pipeline([["GET", f"{REDIS_KEY_PREFIX}:matches:{owner}:{task_id}"]])[0]
    return _visible(json.loads(raw)) if raw else None


def list_records(owner):
    if _redis_enabled():
        raws = _redis_pipeline([["HVALS", f"{REDIS_KEY_PREFIX}:matches:{owner}"]])[0]
        records = [json.loads(raw) for raw in raws or []]
    else:
        records = [_summary(record) for record in get_storage().list_match_history(owner)]
    return sorted((_visible(record) for record in records), key=lambda record: record["created_at"], reverse=True)
