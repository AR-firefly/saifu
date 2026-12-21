"""从参赛对象原文提取明确限制。未知、分组和院校性质不做一刀切过滤。"""
import re

LEVELS = ("专科", "本科", "硕士", "博士")
HOURS = {"少于 5 小时": (0, 4.99), "5–10 小时": (5, 10), "超过 10 小时": (10, None)}


def education_rule(text):
    if not isinstance(text, str):
        return "", ()
    text = re.sub(r"\s+", "", text or "")
    if not text:
        return "", ()
    if re.search(r"不限学历|学历不限|不仅限|不局限|指导(?:教师|老师).{0,6}本科及以上", text):
        return "", ()
    if re.search(r"高职(?:高专)?组|专科组|高职高专赛道", text):
        return "设高职或专科组", ()
    if re.match(r"(?:仅限)?职业院校在校生", text):
        return "职业院校在校生", ()
    if re.search(r"^全日制在校本科生、研究生均可报名|^全日制普通高校在校本科生、硕士博士研究生", text) and not re.search("专科|高职", text):
        return "本科及以上", LEVELS[1:]
    if re.search(r"本科组|研究生组|赛道.{0,10}仅限|分别面向", text):
        return "分组要求见详情", ()
    if re.search(r"专科生?(?:不得|不可|不能)参赛|不接受专科|不含专科", text):
        return "不含专科", LEVELS[1:]
    if re.search(r"专科|大专|高职|高专|本（专）科", text):
        if re.search(r"仅限(?:在校)?(?:专科生|大专生)[。，；、]?$", text):
            return "仅限专科", ("专科",)
        if re.search(r"本科/专科|本科/高职|含高职高专|专科生、本科生|在校大专生|本（专）科", text):
            return "含专科或高职", ()
        return "", ()
    if re.search(r"本科(?:生)?(?:及|或)以上|(?:仅限|面向)(?:在校)?本科生?[和及、]研究生|^(?:全国(?:普通)?高校|相关专业的)?(?:全日制)?(?:在校)?本科生[、和及]研究生|仅限本科生[、和及]研究生", text):
        return "本科及以上", LEVELS[1:]
    if "研究生不得参赛" in text:
        return "研究生不可参加", LEVELS[:2]
    if "本科生不得参赛" in text:
        return "本科生不可参加", ("专科", "硕士", "博士")
    if "本科" in text and "研究生" in text:
        return "", ()
    if re.search(r"仅限(?:在校|全日制)*本科(?:生|学生|在校生)?(?:参赛|参加|报名|[。，；]|$)|^全国高校在校本科生，|^全国普通全日制本科在校大学生|^参赛选手为.{0,24}全日制在校本科生", text):
        return "仅限本科", ("本科",)
    if re.search(r"仅限(?:在校|全日制)*研究生", text):
        return "仅限研究生", LEVELS[2:]
    if "仅限硕士" in text:
        return "仅限硕士", ("硕士",)
    if "仅限博士" in text:
        return "仅限博士", ("博士",)
    return "", ()


def eligible(text, profile):
    _, allowed = education_rule(text)
    level = profile.get("education_level")
    if level in ("专科（高职）", "高职", "大专"):
        level = "专科"
    if not allowed:
        return True
    if level in LEVELS:
        return level in allowed
    # 旧画像只根据明确的年级排除冲突，不区分同为大二的专科和本科。
    grade = str(profile.get("grade") or "")
    if grade.startswith("大"):
        return bool(set(allowed).intersection(LEVELS[:2]))
    if grade.startswith("研"):
        return bool(set(allowed).intersection(LEVELS[2:]))
    return True


def with_education(entry):
    label, _ = education_rule(entry.get("requirements"))
    return {**entry, "education_label": label} if label else entry


def workload(text, preference):
    """仅比较明确的每周最低投入，未知工时不加减分。"""
    if not isinstance(preference, str) or preference not in HOURS:
        return 0, ""
    match = re.search(r"每周(?:至少|最低|需|需要|投入|训练|备赛|花费|不低于|约|\s)*(\d{1,3})\s*(?:小时|h)", text, re.I)
    if not match:
        return 0, ""
    hours = int(match[1])
    low, high = HOURS[preference]
    if high is not None and hours > high:
        return -10, f"每周要求 {hours} 小时，超出可投入时间"
    if hours <= low:
        return 3, f"每周要求 {hours} 小时，符合时间预算"
    return 0, f"请确认每周能否投入 {hours} 小时"


if __name__ == "__main__":
    # 从同一套判断生成静态列表所用标签。修改规则或知识库后运行 python services/eligibility.py。
    import json
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    data = json.loads((root / "backend/data/84项A类竞赛知识库.json").read_text(encoding="utf8"))
    labels = {row["id"]: label for row in data if (label := education_rule(row["requirements"])[0])}
    (root / "js/data/education.js").write_text(
        "// 由 backend/services/eligibility.py 生成\nexport const EDUCATION = " +
        json.dumps(labels, ensure_ascii=False, indent=2) + ";\n", encoding="utf8")
