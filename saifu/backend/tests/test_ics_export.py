"""日历导出测试 —— .ics 生成（纯标准库）。"""
import unittest
from datetime import date

from services.ics_export import competitions_to_events, build_ics, _parse_date


class TestParseDate(unittest.TestCase):
    def test_formats(self):
        self.assertEqual(_parse_date("2026-12-20"), date(2026, 12, 20))
        self.assertEqual(_parse_date("2026/12/20"), date(2026, 12, 20))
        self.assertEqual(_parse_date("2026年12月20日"), date(2026, 12, 20))

    def test_vague_or_invalid(self):
        self.assertIsNone(_parse_date("每年5-8月"))
        self.assertIsNone(_parse_date("未知"))
        self.assertIsNone(_parse_date(""))
        self.assertIsNone(_parse_date("2026-13-40"))


class TestCompetitionsToEvents(unittest.TestCase):
    def test_only_explicit_dates(self):
        comps = [
            {"name": "蓝桥杯", "registration_deadline": "2026-12-20", "official_url": "https://x"},
            {"name": "挑战杯", "registration_deadline": "每年5-8月"},
            {"name": "数学建模", "registration_deadline": "未知"},
        ]
        ev = competitions_to_events(comps)
        self.assertEqual(len(ev), 1)
        self.assertEqual(ev[0]["name"], "蓝桥杯")


class TestBuildIcs(unittest.TestCase):
    def test_build(self):
        ev = [{"name": "蓝桥杯", "date": date(2026, 12, 20), "description": "提醒", "all_day": True}]
        ics = build_ics(ev, remind_days=7)
        self.assertIn("BEGIN:VCALENDAR", ics)
        self.assertIn("BEGIN:VEVENT", ics)
        self.assertIn("DTSTART;VALUE=DATE:20261220", ics)
        self.assertIn("TRIGGER:-P7D", ics)
        self.assertIn("END:VCALENDAR", ics)

    def test_escaping(self):
        ev = [{"name": "挑战杯;创业", "date": date(2026, 12, 20), "description": "a,b;c", "all_day": True}]
        ics = build_ics(ev, remind_days=0)
        self.assertIn("SUMMARY:", ics)
        self.assertNotIn("TRIGGER", ics)  # remind_days=0 不加提醒


if __name__ == "__main__":
    unittest.main()
