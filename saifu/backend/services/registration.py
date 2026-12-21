"""报名窗口只接受独立维护的通知数据，时间以北京时间为准。"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

CHINA = timezone(timedelta(hours=8))
BACKEND = Path(__file__).resolve().parents[1]
WINDOWS = json.loads((BACKEND / "data/registration.json").read_text(encoding="utf8"))
GROUPS = ("open", "upcoming", "pending", "closed")


def china_now():
    return datetime.now(CHINA)


def _classify(window, now):
    if not window.get("verified_at") or not str(window.get("notice_url")).lower().startswith(("https://", "http://")):
        return "pending"
    try:
        end = datetime.fromisoformat(window["end"])
        # 仅标日期的通知按北京时间覆盖截止日全天。
        if len(window["end"]) == 10:
            end = end.replace(tzinfo=CHINA) + timedelta(days=1)
        if not end.tzinfo:
            return "pending"
        # 上一年度已结束的窗口只作参考，新一届仍需核实。
        if (end - timedelta(microseconds=1)).astimezone(CHINA).year < now.astimezone(CHINA).year:
            return "pending"
        if not window.get("start"):
            return "closed" if now >= end else "deadline_only"
        start = datetime.fromisoformat(window["start"])
        if len(window["start"]) == 10:
            start = start.replace(tzinfo=CHINA)
        if not start.tzinfo or start >= end:
            return "pending"
        if now < start:
            return "upcoming"
        if now >= end:
            return "closed"
        return "open"
    except (TypeError, ValueError, KeyError):
        return "pending"


def status(window, now):
    state = _classify(window, now)
    return "pending" if state == "deadline_only" else state


def annotate(row, now=None):
    window = row.get("registration") or WINDOWS.get(str(row.get("_kb_id") or row.get("id")))
    if not window:
        window = {"source": "内置竞赛库" if row.get("_from_kb") or isinstance(row.get("id"), int)
                  else row.get("organizer") or ("联网检索" if row.get("source_url") else "赛事资料"),
                  "verified_at": None, "notice_url": None, "start": None, "end": None}
    state = _classify(window, now or china_now())
    return {**row, "registration": window, "registration_status": "pending" if state == "deadline_only" else state,
            "registration_deadline": window["end"][:10] if state != "pending" else ""}


def group_matches(items):
    now = china_now()
    groups = {key: [] for key in GROUPS}
    for item in items:
        row = annotate(item, now)
        groups[row["registration_status"]].append(row)
    for rows in groups.values():
        rows.sort(key=lambda item: item.get("match_score", 0), reverse=True)
    return groups


if __name__ == "__main__":
    # 兼容旧入口；正式维护请用 python backend/scripts/sync_competition_data.py generate。
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from services.competition_data import render_registration_js
    (BACKEND.parent / "js/data/registration.js").write_text(
        render_registration_js(WINDOWS), encoding="utf8")
