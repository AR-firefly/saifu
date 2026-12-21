"""
日历导出 —— 把匹配到的竞赛截止日期生成 .ics（纯标准库，无第三方依赖）。

原问题：赛赋的「输出」只有打印 PDF / 存 HTML，用户得自己记截止日期。
这里补一个：匹配结果一键生成 .ics，导入手机/桌面日历后提前 N 天提醒。
"""
import re
from datetime import date, datetime, timedelta, timezone

_PRODID = "-//SaiFu//Competition Reminder//CN"


def _parse_date(s: str) -> date | None:
    """把 'YYYY-MM-DD' / 'YYYY/MM/DD' / '2026年12月20日' 解析成 date，无法解析返回 None。"""
    if not s:
        return None
    m = re.search(r"(\d{4})\s*[-/年.]\s*(\d{1,2})\s*[-/月.]\s*(\d{1,2})", str(s))
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def competitions_to_events(competitions, remind_days: int = 7):
    """从匹配结果里挑出有明确截止日期的竞赛，转成事件列表。

    返回 [{"name","date","description","all_day"}, ...]，跳过「每年5-8月」这类模糊时间。
    """
    events = []
    for c in competitions or []:
        if c.get("registration_status") == "pending":
            continue
        dl = str(c.get("registration_deadline", "") or "").strip()
        if not dl or dl in ("未知", "待公布", "待查", "未找到", "", "None"):
            continue
        d = _parse_date(dl)
        if d is None:
            continue
        name = c.get("name", "竞赛")
        events.append({
            "name": name,
            "date": d,
            "description": f"【赛赋提醒】{name} 报名截止：{dl}。来源：{(c.get('registration') or {}).get('notice_url') or c.get('official_url') or c.get('source_url') or '官网'}",
            "all_day": True,
        })
    return events


def _escape(text: str) -> str:
    """转义 ICS 文本字段里的逗号/分号/换行。"""
    return (str(text or "")
            .replace("\\", "\\\\")
            .replace(";", "\\;")
            .replace(",", "\\,")
            .replace("\n", "\\n"))


def _fmt_utc(dt: datetime) -> str:
    return dt.strftime("%Y%m%dT%H%M%SZ")


def build_ics(events, remind_days: int = 7) -> str:
    """把事件列表渲染成合法的 .ics 文本。"""
    now = datetime.now(timezone.utc)
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:" + _PRODID,
        "CALSCALE:GREGORIAN",
    ]
    for i, ev in enumerate(events):
        d = ev["date"]
        dtstart = d.strftime("%Y%m%d")
        uid = f"{now.strftime('%Y%m%d%H%M%S')}-{i}@saifu"
        lines += [
            "BEGIN:VEVENT",
            "UID:" + uid,
            "DTSTAMP:" + _fmt_utc(now),
            "DTSTART;VALUE=DATE:" + dtstart,
            "SUMMARY:" + _escape(f"【赛赋】{ev['name']} 报名截止"),
            "DESCRIPTION:" + _escape(ev.get("description", "")),
        ]
        if remind_days > 0:
            lines += [
                "BEGIN:VALARM",
                "ACTION:DISPLAY",
                "DESCRIPTION:" + _escape(f"{ev['name']} 报名截止提醒"),
                f"TRIGGER:-P{remind_days}D",
                "END:VALARM",
            ]
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"
