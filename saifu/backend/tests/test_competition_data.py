"""竞赛数据统一生成 / 只读校验，以及固定北京时间的前后端口径。"""
import copy
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from services import registration
from services.competition_data import (
    BASE_NAME,
    COMPETITIONS_JS,
    EDUCATION_JS,
    REGISTRATION_JS,
    REGISTRATION_NAME,
    generate_all,
    validate_all,
)
from services.eligibility import with_education

APP_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = APP_ROOT / "backend" / "scripts" / "sync_competition_data.py"


def copy_artifacts(tmp: Path):
    (tmp / "backend" / "data").mkdir(parents=True)
    (tmp / "js" / "data").mkdir(parents=True)
    for name in (BASE_NAME, REGISTRATION_NAME):
        shutil.copy2(APP_ROOT / "backend" / "data" / name, tmp / "backend" / "data" / name)
    for name in (COMPETITIONS_JS, REGISTRATION_JS, EDUCATION_JS):
        shutil.copy2(APP_ROOT / "js" / "data" / name, tmp / "js" / "data" / name)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def snapshot(root: Path):
    return {name: (root / "js" / "data" / name).read_bytes()
            for name in (COMPETITIONS_JS, REGISTRATION_JS, EDUCATION_JS)}


def run_cli(root=APP_ROOT, action="validate"):
    args = [sys.executable, str(SCRIPT), action]
    if root != APP_ROOT:
        args += ["--root", str(root)]
    return subprocess.run(args, cwd=APP_ROOT, capture_output=True, text=True, encoding="utf-8")


def frontend_snapshots(cases):
    """Run the real frontend modules in Node and return their fixed-time facts."""
    if not shutil.which("node"):
        raise unittest.SkipTest("node is not installed")
    front = APP_ROOT / "js"
    imports = {
        "reg": (front / "components" / "registration.js").as_uri(),
        "data": (front / "data" / "registration.js").as_uri(),
        "edu": (front / "data" / "education.js").as_uri(),
        "comps": (front / "data" / "competitions.js").as_uri(),
    }
    code = (
        "const reg=await import(" + json.dumps(imports["reg"]) + ");"
        "const data=await import(" + json.dumps(imports["data"]) + ");"
        "const edu=await import(" + json.dumps(imports["edu"]) + ");"
        "const comps=await import(" + json.dumps(imports["comps"]) + ");"
        "const cases=" + json.dumps(cases) + ";"
        "const out=[];"
        "for (const item of cases) {"
        " const c=comps.COMPETITIONS.find(x=>String(x.id)===String(item.id));"
        " const ts=Date.parse(item.now);"
        " const original=Date.now; Date.now=()=>ts;"
        " const label=reg.registrationLabel(c);"
        " const info=reg.registrationInfo(c,s=>String(s));"
        " Date.now=original;"
        " out.push({id:String(item.id),now:item.now,status:reg.registrationStatus(c,ts),"
        " label,info,name:c.name,edu:edu.EDUCATION[String(c.id)]||'',"
        " window:data.WINDOWS[String(c.id)]||{},scope:data.WINDOWS[String(c.id)]?.scope||null});"
        "}"
        "console.log(JSON.stringify(out));"
    )
    done = subprocess.run(
        ["node", "--input-type=module", "-e", code],
        capture_output=True, text=True, encoding="utf-8",
    )
    if done.returncode:
        raise AssertionError(done.stderr[-2000:])
    return json.loads(done.stdout)


class TestCompetitionDataCommands(unittest.TestCase):
    def test_current_data_is_consistent_and_cli_validate_is_read_only(self):
        before = snapshot(APP_ROOT)
        self.assertEqual(validate_all(APP_ROOT), [])
        run = run_cli()
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("校验通过", run.stdout)
        self.assertEqual(before, snapshot(APP_ROOT))

    def test_changed_deadline_and_scope_fail_then_generate_restores(self):
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            copy_artifacts(tmp)
            reg_path = tmp / "backend" / "data" / REGISTRATION_NAME
            windows = read_json(reg_path)
            windows["8"]["end"] = "2026-12-31"
            windows["8"]["scope"] = "机器人创意赛道"
            write_json(reg_path, windows)

            errors = validate_all(tmp)
            message = "\n".join(errors)
            self.assertIn("js/data/registration.js", message)
            self.assertIn("赛事 ID 8", message)
            self.assertIn("end", message)
            self.assertIn("scope", message)

            run = run_cli(tmp, "validate")
            self.assertEqual(run.returncode, 1)
            self.assertIn("赛事 ID 8", run.stderr)
            generated = run_cli(tmp, "generate")
            self.assertEqual(generated.returncode, 0, generated.stderr)
            self.assertEqual(validate_all(tmp), [])
            after = snapshot(tmp)
            again = run_cli(tmp, "generate")
            self.assertEqual(again.returncode, 0, again.stderr)
            self.assertEqual(after, snapshot(tmp))
            self.assertEqual(windows, read_json(reg_path))

    def test_duplicate_id_is_reported_with_file_and_id(self):
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            copy_artifacts(tmp)
            path = tmp / "backend" / "data" / BASE_NAME
            records = read_json(path)
            records[1]["id"] = records[0]["id"]
            write_json(path, records)
            message = "\n".join(validate_all(tmp))
            self.assertIn("84项A类竞赛知识库.json", message)
            self.assertIn("赛事 ID 重复", message)
            self.assertIn("1", message)

    def test_orphan_registration_reference_is_reported(self):
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            copy_artifacts(tmp)
            path = tmp / "backend" / "data" / REGISTRATION_NAME
            windows = read_json(path)
            windows["999999"] = copy.deepcopy(windows["1"])
            write_json(path, windows)
            message = "\n".join(validate_all(tmp))
            self.assertIn("registration.json", message)
            self.assertIn("报名记录 ID 999999", message)
            self.assertIn("找不到对应赛事", message)

    def test_restored_data_passes_again(self):
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            copy_artifacts(tmp)
            path = tmp / "backend" / "data" / BASE_NAME
            original = path.read_bytes()
            records = read_json(path)
            records.append(copy.deepcopy(records[0]))
            write_json(path, records)
            self.assertTrue(validate_all(tmp))
            path.write_bytes(original)
            self.assertEqual(validate_all(tmp), [])


class TestFixedTimeFrontendBackendParity(unittest.TestCase):
    def test_deadline_only_and_date_only_window_match_at_fixed_beijing_times(self):
        records = read_json(APP_ROOT / "backend" / "data" / BASE_NAME)
        windows = read_json(APP_ROOT / "backend" / "data" / REGISTRATION_NAME)
        by_id = {str(item["id"]): item for item in records}
        cases = [
            ("31", "2026-12-21T12:00:00+08:00"),
            ("8", "2026-12-21T12:00:00+08:00"),
            ("8", "2026-12-30T23:59:59+08:00"),
            ("8", "2026-12-31T00:00:00+08:00"),
        ]
        front = frontend_snapshots([{"id": cid, "now": now} for cid, now in cases])
        self.assertEqual(len(front), len(cases))
        for (cid, iso), js in zip(cases, front):
            with self.subTest(cid=cid, now=iso):
                now = datetime.fromisoformat(iso)
                row = registration.annotate(
                    with_education(dict(by_id[cid], registration=windows[cid])), now
                )
                self.assertEqual(row["name"], js["name"])
                self.assertEqual(row.get("education_label") or "", js["edu"])
                self.assertEqual(row["registration_status"], js["status"])
                self.assertEqual(row["registration"].get("scope"), js["scope"])
                self.assertEqual(row["registration"].get("notice_url"), js["window"].get("notice_url"))
                if row["registration_deadline"]:
                    self.assertEqual(js["window"]["end"][:10], row["registration_deadline"])
                    self.assertIn(row["registration_deadline"], js["info"])
                if js["scope"]:
                    self.assertIn(js["scope"], js["label"])
        self.assertEqual([item["status"] for item in front[:2]], ["pending", "open"])
        self.assertEqual(front[2]["status"], "open")
        self.assertEqual(front[3]["status"], "closed")

    def test_education_labels_and_source_links_match_static_files(self):
        records = read_json(APP_ROOT / "backend" / "data" / BASE_NAME)
        windows = read_json(APP_ROOT / "backend" / "data" / REGISTRATION_NAME)
        by_id = {str(item["id"]): item for item in records}
        for cid in ("8", "31"):
            row = with_education(by_id[cid])
            front = frontend_snapshots([{"id": cid, "now": "2026-12-21T12:00:00+08:00"}])[0]
            self.assertEqual(row.get("education_label") or "", front["edu"])
            self.assertEqual(windows[cid].get("notice_url"), front["window"].get("notice_url"))
            self.assertEqual(windows[cid].get("scope"), front["scope"])


if __name__ == "__main__":
    unittest.main()
