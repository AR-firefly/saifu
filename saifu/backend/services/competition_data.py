"""竞赛源数据 → 前端静态文件：统一生成与只读校验。

从 app 根目录（与 backend/、js/ 同级）运行:
    python backend/scripts/sync_competition_data.py generate
    python backend/scripts/sync_competition_data.py validate
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from services.eligibility import education_rule

APP_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path("backend") / "data"
JS_DATA_DIR = Path("js") / "data"
BASE_NAME = "84项A类竞赛知识库.json"
REGISTRATION_NAME = "registration.json"
COMPETITIONS_JS = "competitions.js"
REGISTRATION_JS = "registration.js"
EDUCATION_JS = "education.js"
GENERATE_COMMAND = "python backend/scripts/sync_competition_data.py generate"


class CompetitionDataError(Exception):
    """数据生成前的源数据校验失败。"""


def _path(root: Path) -> Path:
    return Path(root).resolve()


def _display(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def _newlines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def load_sources(root: Path = APP_ROOT):
    root = _path(root)
    records = _read_json(root / DATA_DIR / BASE_NAME)
    windows = _read_json(root / DATA_DIR / REGISTRATION_NAME)
    return records, windows


def education_labels(records: list[dict]) -> dict[str, str]:
    labels = {}
    for record in records:
        label, _ = education_rule(record.get("requirements"))
        if label:
            labels[str(record["id"])] = label
    return labels


def render_competitions_js(records: list[dict]) -> str:
    header = (
        "// 竞赛知识库（由 backend/data/84项A类竞赛知识库.json 生成，勿手改）\n"
        f"// 生成命令（在 saifu 目录运行）：{GENERATE_COMMAND}\n"
    )
    payload = json.dumps(records, ensure_ascii=False, separators=(",", ":"))
    return header + f"export const COMPETITIONS = {payload};\nexport const COMPETITION_COUNT = {len(records)};\n"


def render_registration_js(windows: dict) -> str:
    header = "// 由 backend/data/registration.json 生成，勿手改\n"
    payload = json.dumps(windows, ensure_ascii=False, indent=2)
    return header + f"export const WINDOWS = {payload};\n"


def render_education_js(labels: dict[str, str]) -> str:
    header = "// 由 backend/services/eligibility.py 的 education_rule 生成，勿手改\n"
    ordered = {key: labels[key] for key in sorted(labels, key=lambda value: (not value.isdigit(), int(value) if value.isdigit() else value))}
    payload = json.dumps(ordered, ensure_ascii=False, indent=2)
    return header + f"export const EDUCATION = {payload};\n"


def _source_errors(records: Any, windows: Any, root: Path) -> list[str]:
    base_path = _display(root / DATA_DIR / BASE_NAME, root)
    reg_path = _display(root / DATA_DIR / REGISTRATION_NAME, root)
    errors: list[str] = []
    if not isinstance(records, list):
        return [f"{base_path}: 顶层应为赛事数组"]
    if not isinstance(windows, dict):
        return [f"{reg_path}: 顶层应为按赛事 ID 索引的报名记录对象"]

    seen: dict[str, int] = {}
    for index, record in enumerate(records, 1):
        if not isinstance(record, dict):
            errors.append(f"{base_path}: 第 {index} 条赛事不是对象")
            continue
        raw_id = record.get("id")
        if raw_id is None or str(raw_id).strip() == "":
            errors.append(f"{base_path}: 第 {index} 条赛事缺少 id")
            continue
        key = str(raw_id)
        if key in seen:
            errors.append(f"{base_path}: 赛事 ID 重复：{key}（第 {seen[key]} 条与第 {index} 条）")
        else:
            seen[key] = index
        if not str(record.get("name") or "").strip():
            errors.append(f"{base_path}: 赛事 ID {key} 缺少名称")

    ids = set(seen)
    for key, window in windows.items():
        if str(key) not in ids:
            errors.append(f"{reg_path}: 报名记录 ID {key} 找不到对应赛事（基础竞赛库中不存在该 ID）")
        if not isinstance(window, dict):
            errors.append(f"{reg_path}: 赛事 ID {key} 的报名记录不是对象")
    return errors


def _parse_export(text: str, name: str):
    marker = f"export const {name}"
    start = text.find(marker)
    if start < 0:
        raise ValueError(f"找不到导出 {name}")
    equals = text.find("=", start + len(marker))
    if equals < 0:
        raise ValueError(f"导出 {name} 格式不正确")
    index = equals + 1
    while index < len(text) and text[index].isspace():
        index += 1
    value, end = json.JSONDecoder().raw_decode(text, index)
    return value


def _duplicate_ids(items, path_label):
    errors = []
    seen = set()
    for item in items:
        key = str(item.get("id")) if isinstance(item, dict) else None
        if key in seen:
            errors.append(f"{path_label}: 生成数组中赛事 ID 重复：{key}")
        seen.add(key)
    return errors


def _compare_competitions(expected, actual) -> list[str]:
    label = f"js/data/{COMPETITIONS_JS}"
    errors: list[str] = []
    if not isinstance(actual, list):
        return [f"{label}: 顶层应为数组"]
    errors.extend(_duplicate_ids(actual, label))
    actual_by_id = {}
    for item in actual:
        if isinstance(item, dict):
            actual_by_id[str(item.get("id"))] = item
    expected_by_id = {str(item.get("id")): item for item in expected}
    for key, item in expected_by_id.items():
        if key not in actual_by_id:
            errors.append(f"{label}: 缺少赛事 ID {key}（{item.get('name', '')}）")
            continue
        for field in sorted(set(item) | set(actual_by_id[key])):
            if item.get(field) != actual_by_id[key].get(field):
                errors.append(f"{label}: 赛事 ID {key} 的字段 {field} 与源数据生成结果不一致")
    for key in sorted(set(actual_by_id) - set(expected_by_id)):
        errors.append(f"{label}: 多出源数据中没有的赛事 ID {key}")
    return errors


def _compare_windows(expected, actual) -> list[str]:
    label = f"js/data/{REGISTRATION_JS}"
    errors: list[str] = []
    if not isinstance(actual, dict):
        return [f"{label}: 顶层应为报名记录对象"]
    for key, item in expected.items():
        if key not in actual:
            errors.append(f"{label}: 缺少赛事 ID {key} 的报名记录")
            continue
        if item != actual[key]:
            fields = sorted(set(item) | set(actual[key] if isinstance(actual[key], dict) else {}))
            changed = [field for field in fields if item.get(field) != (actual[key] if isinstance(actual[key], dict) else {}).get(field)]
            errors.append(
                f"{label}: 赛事 ID {key} 的报名记录与源数据不一致（字段：{', '.join(changed) or '整体'}）"
            )
    for key in sorted(set(actual) - set(expected)):
        errors.append(f"{label}: 多出源数据中没有的报名记录 ID {key}")
    return errors


def _compare_education(expected, actual) -> list[str]:
    label = f"js/data/{EDUCATION_JS}"
    errors: list[str] = []
    if not isinstance(actual, dict):
        return [f"{label}: 顶层应为学历标签对象"]
    for key in sorted(set(expected) | set(actual)):
        if expected.get(key) == actual.get(key):
            continue
        if key not in expected:
            errors.append(f"{label}: 多出赛事 ID {key} 的学历标签")
        elif key not in actual:
            errors.append(f"{label}: 缺少赛事 ID {key} 的学历标签")
        else:
            errors.append(
                f"{label}: 赛事 ID {key} 的学历标签不一致（应为「{expected[key]}」，当前为「{actual[key]}」）"
            )
    return errors


def validate_all(root: Path = APP_ROOT) -> list[str]:
    """只读校验；返回所有问题，空列表表示通过。"""
    root = _path(root)
    try:
        records, windows = load_sources(root)
    except (OSError, ValueError) as exc:
        return [f"backend/data/: 源数据无法读取或不是合法 JSON：{exc}"]
    errors = _source_errors(records, windows, root)
    if errors:
        return errors

    expected_comp = render_competitions_js(records)
    expected_reg = render_registration_js(windows)
    expected_edu = render_education_js(education_labels(records))
    specs = (
        (root / JS_DATA_DIR / COMPETITIONS_JS, expected_comp, "COMPETITIONS"),
        (root / JS_DATA_DIR / REGISTRATION_JS, expected_reg, "WINDOWS"),
        (root / JS_DATA_DIR / EDUCATION_JS, expected_edu, "EDUCATION"),
    )
    for path, expected_text, export_name in specs:
        label = _display(path, root)
        before = len(errors)
        if not path.exists():
            errors.append(f"{label}: 文件不存在（请运行 {GENERATE_COMMAND}）")
            continue
        actual_text = _newlines(path.read_text(encoding="utf-8-sig"))
        try:
            actual = _parse_export(actual_text, export_name)
        except ValueError as exc:
            errors.append(f"{label}: 无法解析生成文件：{exc}")
            continue
        if export_name == "COMPETITIONS":
            errors.extend(_compare_competitions(records, actual))
        elif export_name == "WINDOWS":
            errors.extend(_compare_windows(windows, actual))
        else:
            errors.extend(_compare_education(education_labels(records), actual))
        if actual_text != _newlines(expected_text) and len(errors) == before:
            errors.append(f"{label}: 文本与源数据生成结果不一致（请重新运行 {GENERATE_COMMAND}）")
    return errors


def generate_all(root: Path = APP_ROOT) -> list[str]:
    """按源数据重写三份前端静态文件；源数据不自洽时不写文件。"""
    root = _path(root)
    records, windows = load_sources(root)
    errors = _source_errors(records, windows, root)
    if errors:
        raise CompetitionDataError("\n".join(errors))
    outputs = {
        root / JS_DATA_DIR / COMPETITIONS_JS: render_competitions_js(records),
        root / JS_DATA_DIR / REGISTRATION_JS: render_registration_js(windows),
        root / JS_DATA_DIR / EDUCATION_JS: render_education_js(education_labels(records)),
    }
    changed = []
    for path, text in outputs.items():
        current = _newlines(path.read_text(encoding="utf-8-sig")) if path.exists() else None
        if current != _newlines(text):
            path.write_text(text, encoding="utf-8")
            changed.append(_display(path, root))
    return changed


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    parser = argparse.ArgumentParser(description="赛赋竞赛源数据 → 前端静态文件")
    parser.add_argument("action", choices=("generate", "validate"), help="generate 写入静态文件；validate 只读校验")
    parser.add_argument("--root", default=str(APP_ROOT), help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    root = _path(args.root)
    if args.action == "validate":
        problems = validate_all(root)
        if problems:
            print("竞赛数据校验失败（%d 项）：" % len(problems), file=sys.stderr)
            for issue in problems:
                print(" - " + issue, file=sys.stderr)
            return 1
        print("竞赛数据校验通过：赛事 ID、报名关联和三份 js/data 静态文件一致。")
        return 0
    try:
        changed = generate_all(root)
    except (CompetitionDataError, OSError, ValueError) as exc:
        print("生成失败：源数据有误，未写入静态文件。", file=sys.stderr)
        print(str(exc), file=sys.stderr)
        return 1
    if changed:
        print("已生成并更新：" + "、".join(changed))
    else:
        print("无需改动：三份 js/data 静态文件已与源数据一致。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
