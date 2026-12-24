"""竞赛规划生成 —— 按 competitionId 取赛事资料，结合专项素材调用 DeepSeek。"""
import copy
import json
import logging
import math
import os
import re
from datetime import date, datetime, timedelta, timezone

from services.ai_client import call_deepseek_json, ServerAPIExhausted
from services.knowledge_base import _kb_raw
from services.registration import annotate

logger = logging.getLogger(__name__)

_MATERIALS_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "planning_materials.json")
with open(_MATERIALS_PATH, "r", encoding="utf-8") as _f:
    _PLAN_MATERIALS = json.load(_f)

_PLANNING_WINDOWS_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "planning_windows.json")
with open(_PLANNING_WINDOWS_PATH, "r", encoding="utf-8") as _f:
    _PLANNING_WINDOWS = json.load(_f)

_BEIJING = timezone(timedelta(hours=8))


class PlanGenerationError(Exception):
    """规划未能生成或模型返回的结构不合法。"""


def get_competition(competition_id):
    """按本地知识库的 id 找竞赛；id 允许是路径参数字符串。"""
    cid = str(competition_id or "").strip()
    if not cid:
        return None
    for entry in _kb_raw:
        if str(entry.get("id")) == cid:
            return entry
    return None


def _material_for(entry):
    return _PLAN_MATERIALS.get(str(entry.get("id")))


def _clean_list(value):
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return []
    out = []
    for item in value:
        if item is None:
            continue
        text = str(item).strip()
        if text:
            out.append(text)
    return out


def _text_items(value):
    """Normalize a field that may have been saved as a string, array or tuple."""
    if value is None:
        return []
    if isinstance(value, str):
        return [part.strip() for part in re.split(r"[\n,，、;；]+", value) if part.strip()]
    if isinstance(value, (list, tuple)):
        return [str(item).strip() for item in value if item is not None and str(item).strip()]
    return [str(value).strip()] if str(value).strip() else []


def normalize_plan_profile(profile=None, education_level="", time_commitment=""):
    """Collect the profile fields the form actually collects and tolerate old saves."""
    p = dict(profile or {})
    if education_level and not p.get("education_level"):
        p["education_level"] = education_level
    if time_commitment and not p.get("time_commitment"):
        p["time_commitment"] = time_commitment

    skills = []
    for key in ("skills", "customSkills", "custom_skills", "other_skills", "tech_directions", "tools"):
        for value in _text_items(p.get(key)):
            if value not in skills:
                skills.append(value)

    followups = p.get("followups") if isinstance(p.get("followups"), dict) else {}
    replies = []
    for skill, answers in followups.items():
        for answer in _text_items(answers):
            replies.append(f"{skill}：{answer}")

    experience = []
    for value in _text_items(p.get("past_highest_award")):
        experience.append("过往最高获奖：" + value)
    for value in _text_items(p.get("representative_projects")):
        experience.append("代表性项目：" + value)
    for key in ("experience", "competition_experience"):
        for value in _text_items(p.get(key)):
            experience.append(value)

    return {
        "education_level": str(p.get("education_level") or "").strip(),
        "grade": str(p.get("grade") or "").strip(),
        "major": str(p.get("major") or "").strip(),
        "skills": skills,
        "goals": list(dict.fromkeys(_text_items(p.get("goals") or p.get("goal")))),
        "interests": list(dict.fromkeys(_text_items(p.get("interests") or p.get("interest")))),
        "followups": followups,
        "followup_replies": replies,
        "experience": list(dict.fromkeys(experience)),
        "time_commitment": str(p.get("time_commitment") or p.get("weekly_hours") or "").strip(),
    }


def _hour_text(value):
    number = float(value)
    return str(int(number)) if number.is_integer() else f"{number:g}"


_EXPLICIT_HOUR = re.compile(r"(?<!\d)(\d+(?:\.\d+)?)\s*(?:个小时|小时|hours?|h)", re.I)


def _assert_budget_claims(weeks, weekly_budget):
    """别让“4 小时预算、12 小时全真模拟”这种文字承诺穿过数字校验。"""
    if weekly_budget is None:
        return
    budget = float(weekly_budget)
    for week in weeks:
        texts = [week["focus"]]
        for task in week["tasks"]:
            texts.extend([task["task"], task["outcome"]])
        for text in texts:
            for match in _EXPLICIT_HOUR.finditer(str(text)):
                claimed = float(match.group(1))
                if claimed > budget + 0.001:
                    raise PlanGenerationError(
                        f"第 {week['week']} 周任务描述了「{match.group(0)}」，超过每周预算 "
                        f"{_hour_text(weekly_budget)} 小时；请缩小任务或拆到多周后重试"
                    )


def weekly_budget(time_commitment):
    """Return (hours, note). The note always tells which value was adopted."""
    raw = str(time_commitment or "").strip()
    if not raw:
        return None, "未填写每周可投入时间；本规划不设固定周预算，周任务用时可按实际调整。"
    if "不确定" in raw:
        return None, "每周可投入时间暂不确定；本规划不设固定周预算，周任务用时可按实际调整。"
    compact = re.sub(r"\s+", "", raw).replace("—", "–").replace("−", "-")
    number = r"(\d+(?:\.\d+)?)"
    if "少于" in compact or "不足" in compact or "低于" in compact:
        match = re.search(number, compact)
        if match:
            hours = max(0.5, float(match.group(1)) - 1)
            return hours, f"你填写「{raw}」，本规划按每周 {_hour_text(hours)} 小时安排。"
    span = re.search(number + r"[-–~至到]" + number, compact)
    if span:
        hours = float(span.group(1))
        return hours, f"你填写「{raw}」，本规划采用区间下限每周 {_hour_text(hours)} 小时。"
    if "超过" in compact or "以上" in compact or "多于" in compact:
        match = re.search(number, compact)
        if match:
            hours = float(match.group(1)) + 2
            return hours, f"你填写「{raw}」，本规划按每周 {_hour_text(hours)} 小时安排。"
    match = re.search(number, compact)
    if match and "小时" in compact:
        hours = float(match.group(1))
        return hours, f"你填写「{raw}」，本规划按每周 {_hour_text(hours)} 小时安排。"
    return None, f"每周时间「{raw}」无法换算成小时数；本规划不设固定周预算，周任务用时可按实际调整。"


def _profile_level(profile):
    """用明确写下的技能水平、项目或参赛经历判断起点。

    目标、兴趣、专业和年级不能证明一个学生已经会什么，所以不进入证据文本。
    否定式（“没参加过”“没有经验”）先清掉，避免把“没有经验”误判成有经验。
    """
    evidence = " ".join([
        *profile.get("skills", []),
        *profile.get("followup_replies", []),
        *profile.get("experience", []),
    ]).casefold()
    for phrase in (
        "没有参加过", "没参加过", "未参加过", "没参加", "未参加",
        "没有参赛经验", "暂无参赛经验", "无参赛经验",
        "没有参赛经历", "暂无参赛经历", "无参赛经历",
        "没有经验", "没经验", "暂无经验", "无经验",
        "没有获奖", "没获奖", "未获奖", "暂无获奖", "暂无奖项",
        "没有项目", "没做过项目", "暂无项目", "没有相关经验", "无相关经验",
    ):
        evidence = evidence.replace(phrase, " ")
    evidence = re.sub(
        r"(?:过往最高获奖|代表性项目|参赛经验|参赛经历|项目经历|比赛经历)\s*[：:]\s*"
        r"(?:暂无|无|没有|未填|未填写|未参加|未获奖|没参加过|没获得过奖项)",
        " ",
        evidence,
    )
    if re.search(r"初学|入门|零基础|刚开始|刚学|刚接触|第一次|没学过|没有学过|不会|不熟|没怎么用过|未接触", evidence):
        return "beginner"
    if re.search(r"经验|熟练|精通|擅长|做过|参加过|获奖|省一|国一|一等奖|二等奖|三等奖|金奖|银奖|铜奖|项目", evidence):
        return "advanced"
    return "unknown"


def _task(task, hours, outcome):
    return {"task": task, "hours": hours, "outcome": outcome}


def _week(focus, tasks):
    return {"focus": focus, "tasks": tasks}


def _fit_week_hours(weeks, budget):
    """Scale task hours to the weekly budget, keeping half-hour precision."""
    if not budget:
        return weeks
    target = float(budget)
    for week in weeks:
        weights = [float(task["hours"]) for task in week["tasks"]]
        total = sum(weights)
        if total <= 0:
            raise PlanGenerationError("每周任务缺少预计用时，请重试")
        factor = target / total
        hours = [max(0.5, round(weight * factor * 2) / 2) for weight in weights]
        difference = round(target - sum(hours), 2)
        while difference > 0:
            index = max(range(len(hours)), key=hours.__getitem__)
            step = min(0.5, difference)
            hours[index] = round(hours[index] + step, 2)
            difference = round(difference - step, 2)
        while difference < 0:
            index = max(range(len(hours)), key=hours.__getitem__)
            available = round(hours[index] - 0.5, 2)
            if available <= 0:
                break
            step = min(0.5, -difference, available)
            hours[index] = round(hours[index] - step, 2)
            difference = round(difference + step, 2)
        if difference < -0.001:
            raise PlanGenerationError("周预算太小，无法安排本周任务，请调整每周时间")
        for task, value in zip(week["tasks"], hours):
            task["hours"] = round(value, 2)
    return weeks


def _math_advanced_full_weeks():
    """12 小时档：能承担完整模拟时才给完整流程。"""
    return [
        _week("模型比较与验证", [
            _task("选 2 个候选模型，做假设、输入、评价指标和适用条件的对照表", 3, "1 页模型对照表（至少 2 个模型）"),
            _task("用往年数据完成基准模型与备选模型，做交叉验证并比较误差", 5, "可复现脚本与误差对比表"),
            _task("完成残差/误差检验与 1 项敏感性分析", 2, "1 张检验图与 3 条结论"),
            _task("写 1 页模型选择决策记录", 2, "1 页决策记录：何时选哪个模型、局限是什么"),
        ]),
        _week("完整数据管道与论文初稿", [
            _task("从头跑通数据清洗→特征→训练/验证的完整脚本", 5, "1 个可复现的 pipeline 脚本"),
            _task("按论文标准做 3 张图、2 张表并写图注", 3, "图表包与说明"),
            _task("完成论文初稿（摘要、模型、求解、检验）", 4, "1 份完整论文初稿"),
        ]),
        _week("全真模拟", [
            _task("按正式流程完成 1 套往年真题的全真模拟（读题→建模→求解→写作）", 10,
                  "完整论文初稿、代码与提交清单"),
            _task("用评分标准自评，指出 3 个失分点", 2, "1 份评分表与 3 项修正清单"),
        ]),
        _week("论文打磨与最终提交", [
            _task("根据模拟评审意见修改摘要、图表与假设", 4, "修改版摘要与图表"),
            _task("重跑全部代码，检查可复现性与附录", 3, "复现记录与代码包"),
            _task("准备 5 分钟建模思路答辩并彩排", 2, "1 页答辩提纲"),
            _task("对照赛事要求确认最终交付并演练提交", 3, "最终提交 checklist 和一次提交演练"),
        ]),
    ]


def _math_advanced_compact_weeks():
    """低于 10 小时档：保留有经验者的起点，但拿掉完整论文式的重交付。"""
    return [
        _week("模型比较与验证", [
            _task("选 2 个候选模型，做假设、输入、评价指标和适用条件的对照表", 1.5, "1 页模型对照表（至少 2 个模型）"),
            _task("用往年数据跑 1 个模型，做 1 次误差验证，并记录与备选模型的差别", 1.5, "可复现的验证脚本与 1 页误差记录"),
            _task("写下 3 条模型适用条件与局限", 1, "3 条模型选择记录"),
        ]),
        _week("数据管道与图表", [
            _task("把数据清洗→特征→验证串成一个可复现脚本", 2, "1 个可复现脚本"),
            _task("做 2 张图、1 张表并写图注", 1.5, "图表包与说明"),
            _task("记录 3 个影响可复现性的问题", 0.5, "3 条可复现性问题"),
        ]),
        _week("一道子题的建模与验证", [
            _task("从往年题选 1 道子题，完成读题、建模、求解和结果验证", 3.5, "可复现脚本、1 张结果图和 1 页结论"),
            _task("复盘卡点，写 3 条下次改进", 0.5, "3 条改进记录"),
        ]),
        _week("论文片段与提交检查", [
            _task("围绕所练子题写摘要、模型假设和结果段", 2, "1 份论文片段"),
            _task("按论文格式要求检查图表和引用", 1, "1 份格式检查表"),
            _task("换一台电脑或新环境复跑代码，整理提交清单", 1, "复跑记录与提交清单"),
        ]),
    ]


def _math_beginner_weeks():
    return [
        _week("基础起步：Python 与读题", [
            _task("完成 Python 基础自测：变量、循环、函数各做 1 道小题", 1.5, "提交可运行的练习代码与运行截图"),
            _task("精读 1 道往年数模题，写一页读题笔记（目标、变量、假设）", 1.5, "一页读题笔记，能说清题目要解决什么"),
            _task("整理当前技能与待学清单", 1, "列出 3 个待补知识点"),
        ]),
        _week("数据准备与基础模型", [
            _task("用 pandas 读一份 CSV，处理缺失值并画出 1 张图", 2, "1 个可复现脚本 + 1 张图"),
            _task("学习线性回归或曲线拟合，跑通 1 个教材例子", 1.5, "提交运行结果和 1 页笔记"),
            _task("更新待学清单，挑出最影响解题的 1 项", 0.5, "1 条本周复盘"),
        ]),
        _week("基础模型复现", [
            _task("复现 1 个常用基础模型，写下假设、输入和输出", 2, "1 份模型卡（假设/步骤/输入/输出）"),
            _task("用示例数据运行模型，并用 3 句话解释结果", 1.5, "1 张结果图和 3 句解读"),
            _task("整理 3 个常用模型的适用场景", 0.5, "1 张模型选择小抄"),
        ]),
        _week("简化真题与假设", [
            _task("选 1 道往年真题，完成数据清理与题意拆解", 1.5, "1 页问题拆解和清洗后的数据"),
            _task("写出 1 页模型假设与公式", 1.5, "至少 3 条可被检验的假设"),
            _task("对照评分标准互查，并记录修改", 1, "列出 2 条修改"),
        ]),
        _week("简化模拟", [
            _task("限时完成一道简化题的读题、建模与求解", 3, "提交可复现代码和 1 页结果"),
            _task("写 1 页摘要（问题、方法、结果、不足）", 1, "1 页摘要初稿"),
        ]),
        _week("复盘与最终交付清单", [
            _task("按评分标准给模拟论文打分，列出 3 条改进", 1.5, "1 份评分表和 3 条修改清单"),
            _task("对照赛事要求整理提交清单（论文摘要、正文、附录与代码）", 1.5, "最终提交检查清单"),
            _task("整理本阶段错题与待学清单", 1, "1 条错题记录和 3 个待补点"),
        ]),
    ]


def _math_self_test_weeks():
    """没有明确能力证据：第一件事是基础自测，后续只按基础路线铺开。"""
    return [
        _week("起点自测：先确认基础", [
            _task("基础自测：完成 1 道 Python 小题和 1 道建模基础题", 1.5, "1 份自测记录：会/待学各列 3 项"),
            _task("读 1 道往年赛题，写一页问题拆解（目标、变量、假设）", 1.5, "1 页读题拆解"),
            _task("根据自测结果，列出 3 个先补的知识点", 1, "3 条待学清单"),
        ]),
        _week("补齐 Python 与数据处理基础", [
            _task("用 pandas 读 1 份 CSV，处理缺失值并画 1 张图", 2, "可运行脚本 + 1 张图"),
            _task("完成 1 个 Python 小练习，修正自测暴露的问题", 1, "练习代码与运行结果"),
            _task("记录 3 条数据检查要点", 1, "1 页自查清单"),
        ]),
        _week("基础建模与假设", [
            _task("复现 1 个基础模型，写下假设、输入与输出", 2, "1 页模型卡"),
            _task("用示例数据运行模型，并用 3 句话解释结果", 1.5, "1 张结果图 + 3 句解读"),
            _task("找 1 个同题参考思路，标出 1 处差距", 0.5, "1 条改进记录"),
        ]),
        _week("一道子题的建模与验证", [
            _task("从往年题选 1 道子题，完成建模、求解和结果验证", 3, "可复现脚本、1 张结果图与 1 页结论"),
            _task("复盘卡点并写 3 条改进", 1, "3 条卡点与下次改进"),
        ]),
        _week("复盘与提交准备", [
            _task("按论文格式要求整理摘要、图表与附录", 1.5, "1 份可检查的论文片段"),
            _task("对照赛事要求整理提交清单", 1.5, "1 份提交 checklist"),
            _task("在全新环境中复跑代码", 1, "复跑记录"),
        ]),
    ]


def _math_demo_weeks(level, budget=None):
    """本地数学建模路线：起点决定从哪开始，预算决定任务做多大。"""
    if level == "advanced":
        if budget is not None and float(budget) >= 10:
            return _math_advanced_full_weeks()
        return _math_advanced_compact_weeks()
    if level == "beginner":
        return _math_beginner_weeks()
    return _math_self_test_weeks()


def _generic_demo_weeks(entry, plan, level, budget=None):
    name = entry.get("name", "这项竞赛")
    deliverable = str(entry.get("work_type") or entry.get("format") or "赛事要求的最终作品或材料").strip()
    deliverable = deliverable[:60]
    if level == "advanced":
        weeks = [
            _week("完整流程自测", [
                _task(f"按「{name}」的真实要求做 1 次限时自测并记录卡点", 4, "1 份自测记录与 3 个问题"),
                _task("对照评分标准逐项复盘", 2, "1 份评分表"),
            ]),
            _week("专项强化", [
                _task("围绕自测暴露的薄弱项完成 1 个专题作品", 4, "1 个可展示的练习作品"),
                _task("找 1 份优秀作品做对照点评", 2, "1 页对照点评"),
            ]),
            _week("全流程模拟", [
                _task(f"按正式流程完成 1 次完整模拟并准备最终交付：{deliverable}", 8, "可提交的完整模拟成果"),
                _task("对照评分标准自评并记录 3 条改进", 4, "1 份评分表与 3 项修正清单"),
            ]),
            _week("打磨与最终提交", [
                _task("根据模拟评审意见修改最终作品并检查可复现性", 4, "修改后的最终作品"),
                _task("整理提交材料和检查清单", 2, "最终提交 checklist"),
            ]),
        ]
        if budget is None or float(budget) < 10:
            return [
                _week("小步自测", [
                    _task(f"按「{name}」的要求选 1 个小任务做限时自测，记录卡点", 2.5, "1 份自测记录与 3 个问题"),
                    _task("对照评分标准找出 3 条差距", 1.5, "3 条改进记录"),
                ]),
                _week("专项练习", [
                    _task("围绕自测暴露的 1 个薄弱点完成小练习", 2, "1 个可展示的练习成果"),
                    _task("找 1 份优秀作品做对照点评", 1.5, "1 页对照点评"),
                    _task("记录下次要改的 1 个点", 0.5, "1 条复盘"),
                ]),
                _week("简化作品", [
                    _task("按赛事要求完成 1 个简化版作品或子任务", 3, "1 个可展示的简化作品或结果"),
                    _task("对照规则自查并记录 3 条问题", 1, "1 份自查记录"),
                ]),
                _week("打磨与提交检查", [
                    _task("根据自查修改作品中的 1 处", 2, "修改后的作品"),
                    _task("按官方要求整理交付清单", 1.5, "1 份提交 checklist"),
                    _task("复跑或检查关键材料后准备提交", 0.5, "1 条检查记录"),
                ]),
            ]
        return weeks
    if level == "beginner":
        return [
            _week("规则确认与基础起步", [
                _task(f"读「{name}」官网通知，确认资格、参赛形式和最终要交的材料", 1.5, "1 页规则清单"),
                _task("按赛事资料学习最基础的 1 项知识并跑通示例", 1.5, "1 页学习笔记和 1 个运行结果"),
                _task("列出 3 个不懂的概念或待补技能", 1, "3 条待补清单"),
            ]),
            _week("基础练习与示例", [
                _task("复现教材或官网示例，并记录每一步", 2, "可复现的示例作品"),
                _task("尝试 1 个小练习并写复盘", 2, "1 个练习成果和 1 条复盘"),
            ]),
            _week("简化真题与作品制作", [
                _task("选 1 道往年题或 1 个真实需求，完成简化版作品", 3, "1 个可展示的简化作品"),
                _task("写出由谁使用、解决什么问题的说明", 1, "1 页作品说明"),
                _task("对照评分标准检查并记录修改", 1, "2 条修改记录"),
            ]),
            _week("复盘与提交准备", [
                _task(f"补齐参赛要求提到的最终交付：{deliverable}", 2, "符合赛事要求的最终作品或材料"),
                _task("整理错题、问题和下一轮需求清单", 1, "1 条复盘和 3 个待补点"),
                _task("确认学校通知中的提交步骤并做一次演练", 1, "1 份提交清单"),
            ]),
        ]
    return [
        _week("规则确认与起点自测", [
            _task("做 1 次基础自测，列出会做与待学的项目", 1.5, "1 页自测清单"),
            _task(f"读「{name}」官网通知，确认最终要交的材料与评分标准", 1.5, "1 页规则与交付物清单"),
            _task("确定本周最需要完成的 1 件事", 1, "1 条可检查的周目标"),
        ]),
        _week("基础练习与示例", [
            _task("按赛事推荐资料学习 1 个基础项并跑通示例", 2, "1 页笔记和 1 个运行结果"),
            _task("完成 1 个小练习并写复盘", 2, "1 个练习成果和 1 条复盘"),
            _task("整理 1 页方法或流程小抄", 1, "1 页小抄"),
        ]),
        _week("限时模拟与小交付", [
            _task("按赛制完成 1 次简化模拟或往年题拆解", 3, "可展示的模拟成果和代码/过程记录"),
            _task("按照作品要求补齐说明、图表或演示", 1, "1 份作品说明或图表"),
            _task("标出 3 处还不会的地方", 1, "3 条待补问题"),
        ]),
        _week("全流程演练与最终提交", [
            _task(f"对照赛事要求补齐最终交付：{deliverable}", 3, "符合要求的最终作品或论文"),
            _task("按评分标准自评并修改 3 处", 1.5, "1 份修改记录"),
            _task("整理最终提交 checklist 并演练一次", 0.5, "1 份提交清单"),
        ]),
    ]


def build_weekly_plan(entry, plan, profile, budget=None):
    """生成逐周任务；本地模板也根据画像起点与周预算变化。"""
    level = _profile_level(profile)
    if str(entry.get("id")) == "5" or "数学建模" in str(entry.get("name") or ""):
        weeks = _math_demo_weeks(level, budget)
    else:
        weeks = _generic_demo_weeks(entry, plan, level, budget)
    weeks = _fit_week_hours(weeks, budget)
    for index, week in enumerate(weeks, 1):
        week["week"] = index
        week["totalHours"] = round(sum(float(task["hours"]) for task in week["tasks"]), 2)
    return {"weeklyPlan": weeks}


def _clean_weekly_plan(raw, weekly_budget=None):
    if not isinstance(raw, list) or not raw:
        raise PlanGenerationError("规划缺少每周任务安排，请重试")
    if len(raw) > 20:
        raise PlanGenerationError("每周任务阶段过多，请重试")
    weeks = []
    for index, item in enumerate(raw, 1):
        if not isinstance(item, dict):
            raise PlanGenerationError(f"第 {index} 周的任务格式不正确，请重试")
        raw_tasks = item.get("tasks")
        if not isinstance(raw_tasks, list) or not raw_tasks:
            raise PlanGenerationError(f"第 {index} 周缺少任务，请重试")
        tasks = []
        for task in raw_tasks:
            if not isinstance(task, dict):
                raise PlanGenerationError(f"第 {index} 周有任务格式不正确，请重试")
            name = str(task.get("task") or "").strip()
            outcome = str(task.get("outcome") or "").strip()
            if not name or not outcome:
                raise PlanGenerationError(f"第 {index} 周的任务需要填写任务和可检查的成果，请重试")
            try:
                hours = float(task.get("hours"))
            except (TypeError, ValueError):
                raise PlanGenerationError(f"第 {index} 周有任务缺少预计用时，请重试") from None
            if not math.isfinite(hours) or hours <= 0:
                raise PlanGenerationError(f"第 {index} 周有任务的预计用时必须大于 0，请重试")
            tasks.append({"task": name, "hours": round(hours, 2), "outcome": outcome})
        total = round(sum(task["hours"] for task in tasks), 2)
        if weekly_budget is not None and total > float(weekly_budget) + 0.001:
            raise PlanGenerationError(
                f"第 {index} 周预计 {_hour_text(total)} 小时，超过每周预算 {_hour_text(weekly_budget)} 小时，请重试"
            )
        weeks.append({
            "week": index,
            "focus": str(item.get("focus") or f"第 {index} 周安排").strip(),
            "tasks": tasks,
            "totalHours": total,
        })
    _assert_budget_claims(weeks, weekly_budget)
    return weeks


def validate_plan(raw, *, weekly_budget=None, require_weekly=False):
    """校验并整理模型返回的规划结构（原四字段 + 可选 weeklyPlan）。"""
    if isinstance(raw, list) and raw:
        raw = raw[0]
    if not isinstance(raw, dict):
        raise PlanGenerationError("规划结果格式不正确，请重试")

    process = _clean_list(raw.get("process"))
    learning = _clean_list(raw.get("learning"))
    time_plan = raw.get("timePlan", raw.get("time_plan", ""))
    experience = raw.get("experience", "")
    time_plan = str(time_plan or "").strip()
    experience = str(experience or "").strip()
    if not process or not time_plan or not learning or not experience:
        raise PlanGenerationError("规划结果缺少必要字段，请重试")
    out = {
        "process": process,
        "timePlan": time_plan,
        "learning": learning,
        "experience": experience,
    }
    raw_weeks = raw.get("weeklyPlan")
    if raw_weeks is not None:
        out["weeklyPlan"] = _clean_weekly_plan(raw_weeks, weekly_budget)
    elif require_weekly:
        raise PlanGenerationError("规划缺少每周任务安排，请重试")
    return out


def _generic_demo_plan(entry):
    name = entry.get("name", "这项竞赛")
    form = entry.get("form") or "以官网通知为准"
    work_type = str(entry.get("work_type") or "查看官网公布的比赛内容").strip().rstrip("：:，,。；; ")
    return {
        "process": [
            f"查看「{name}」官网和学校通知，确认当届报名时间、组别、参赛形式与费用",
            f"按参赛形式（{form}）确定个人或团队分工，并了解报名流程与提交材料",
            f"根据赛事内容准备：{work_type[:120]}",
            "按要求完成作品、论文或比赛，检查格式并在截止前提交",
        ],
        "timePlan": "建议先用 1-2 周读规则和做一份能力盘点，再用 2-4 周补核心知识并做真题或原型，最后 1-2 周按真实要求演练和打磨。",
        "learning": [
            "📚 先通读官网规则、评审标准和近两届题目或优秀作品",
            "🎬 在 B站检索该赛事名称加「备赛」「真题讲解」，优先看近两年的系统内容",
            "📝 整理薄弱知识点和每周练习任务，每阶段留一次复盘",
        ],
        "experience": "通用经验：先以官网和学校通知确认规则；尽早上手练习，留下过程记录；组队赛要固定分工并安排完整模拟。",
    }


def _time_prefix(entry, today=None):
    timing = entry.get("timing") or "以官网当年通知为准"
    return (
        f"今天是 {planning_day(today).isoformat()}。知识库记录的赛事时间规律是「{timing}」，"
        "具体报名与比赛日期以官网当年通知为准；如果本届已过或不在当前周期内，按下一届提前准备。"
    )


def build_demo_plan(entry, today=None):
    """演示模式：不调 LLM，按本地资料返回稳定、可展示的四字段规划。"""
    material = _material_for(entry)
    plan = copy.deepcopy(material) if material else _generic_demo_plan(entry)
    plan["timePlan"] = _time_prefix(entry, today) + " " + plan["timePlan"]
    return validate_plan(plan)


def planning_day(today=None):
    """Return a Beijing calendar date; tests and callers may supply a fixed day."""
    if today is None:
        return datetime.now(_BEIJING).date()
    if isinstance(today, datetime):
        if today.tzinfo is not None:
            return today.astimezone(_BEIJING).date()
        return today.date()
    if isinstance(today, date):
        return today
    return date.fromisoformat(str(today))


def _date_of(value):
    if isinstance(value, datetime):
        return value.astimezone(_BEIJING).date() if value.tzinfo else value.date()
    if isinstance(value, date):
        return value
    text = str(value or "").strip()
    if not text:
        return None
    try:
        if len(text) == 10:
            return date.fromisoformat(text)
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return parsed.date()
        return parsed.astimezone(_BEIJING).date()
    except (TypeError, ValueError):
        return None


def _window_for(entry):
    """Return the verified window record and its Beijing deadline date."""
    record = _PLANNING_WINDOWS.get(str(entry.get("id")))
    if not isinstance(record, dict):
        return None, None
    needed = ("source_title", "source_url", "verified_at", "scope", "deadline", "deadline_label")
    if any(not str(record.get(key) or "").strip() for key in needed):
        return None, None
    if not str(record["source_url"]).startswith(("http://", "https://")):
        return None, None
    deadline_day = _date_of(record["deadline"])
    if deadline_day is None:
        return None, None
    return record, deadline_day


def _priority_tasks(weeks):
    out = []
    for week in weeks:
        if not week.get("tasks"):
            continue
        first = week["tasks"][0]
        out.append({
            "week": week.get("week"),
            "task": first.get("task", ""),
            "outcome": first.get("outcome", ""),
        })
    return out


def build_time_fit(entry, weeks, weekly_budget, start_date):
    """从起算日到已核验截止日做一次透明的完整周估算。"""
    start_day = _date_of(start_date)
    if start_day is None:
        start_day = planning_day()
    total_hours = round(sum(float(task["hours"]) for week in weeks for task in week.get("tasks", [])), 2)
    fit = {
        "weeklyHours": weekly_budget,
        "plannedHours": total_hours,
        "availableDays": None,
        "completeWeeks": None,
        "availableHours": None,
        "shortfallHours": None,
        "status": "unknown",
        "message": "",
        "deadline": None,
        "priorityTasks": _priority_tasks(weeks),
    }
    record, deadline_day = _window_for(entry)
    has_current_window = bool(record and deadline_day and deadline_day >= start_day)

    if has_current_window:
        days = (deadline_day - start_day).days
        complete_weeks = days // 7
        fit.update({
            "availableDays": days,
            "completeWeeks": complete_weeks,
            "deadline": {
                "kind": record.get("deadline_kind") or "submission",
                "label": record.get("deadline_label") or "作品提交截止",
                "date": deadline_day.isoformat(),
                "at": record.get("deadline"),
                "scope": record.get("scope"),
                "sourceTitle": record.get("source_title"),
                "sourceUrl": record.get("source_url"),
                "verifiedAt": record.get("verified_at"),
            },
        })
        if weekly_budget is None:
            fit["status"] = "no_budget"
            fit["message"] = (
                f"未填写每周可投入时间；距已核验的截止日还有 {days} 天，"
                "先按相对周次和任务预计用时安排，暂不计算可用小时。"
            )
            return fit
        available = round(complete_weeks * float(weekly_budget), 2)
        shortfall = round(max(0, total_hours - available), 2)
        fit.update({
            "availableHours": available,
            "shortfallHours": shortfall,
            "status": "tight" if shortfall > 0.001 else "enough",
        })
        if shortfall > 0.001:
            fit["message"] = (
                f"距已核验截止日（{deadline_day.isoformat()}）还有 {days} 天；"
                f"按 {complete_weeks} 个完整周、每周 {_hour_text(weekly_budget)} 小时估算，"
                f"约有 {_hour_text(available)} 小时；当前计划 {_hour_text(total_hours)} 小时，"
                f"时间偏紧，约差 {_hour_text(shortfall)} 小时。"
            )
        else:
            fit["message"] = (
                f"距已核验截止日（{deadline_day.isoformat()}）还有 {days} 天；"
                f"按 {complete_weeks} 个完整周、每周 {_hour_text(weekly_budget)} 小时估算，"
                f"约有 {_hour_text(available)} 小时，能覆盖当前 {_hour_text(total_hours)} 小时计划。"
            )
        return fit

    if weekly_budget is None:
        fit["status"] = "no_budget"
        fit["message"] = "未填写每周可投入时间；先按相对周次和任务预计用时安排，暂不判断时间是否充足。"
    elif record and deadline_day:
        fit["message"] = (
            f"已核验的最近一届赛程已结束（{deadline_day.isoformat()}），新一届日期尚未公布；"
            "先按相对周次安排，暂不判断时间是否充足。"
        )
    else:
        fit["message"] = "尚无已核验的作品提交日或比赛日；先按相对周次安排，暂不判断备赛时间是否够用。"
    return fit


def _generic_deliverable(entry):
    text = str(entry.get("work_type") or entry.get("format") or "").strip()
    if "论文" in text:
        return "按赛事要求提交的论文（以官网格式规范为准）"
    if "计划书" in text or "申报书" in text:
        return "项目计划书（申报书）等申报材料"
    if "作品" in text:
        return "参赛作品及说明材料"
    return "赛事要求的最终作品或材料"


def build_flow(entry):
    """赛事流程随数据生成：数模用有来源的样例，其他只标参考路线。"""
    name = str(entry.get("name") or "这项竞赛").strip()
    if str(entry.get("id")) == "5":
        record, _ = _window_for(entry)
        source_title = (record or {}).get("source_title") or "全国大学生数学建模竞赛官网"
        source_url = (record or {}).get("source_url") or "https://www.mcm.edu.cn/"
        verified_at = (record or {}).get("verified_at") or ""
        return {
            "type": "official",
            "deliverable": "参赛论文（含摘要、正文、附录）与支撑材料",
            "sourceTitle": source_title,
            "sourceUrl": source_url,
            "verifiedAt": verified_at,
            "note": "流程依据 2026 年赛事通知；新一届以官网通知为准。",
            "steps": [
                {
                    "title": "报名组队",
                    "action": "通过学校教务部门统一报名，确认本科组或高职高专组，并组好 1-3 人的队伍。",
                    "deliverable": "报名信息与参赛组别确认",
                },
                {
                    "title": "赛前准备",
                    "action": "读竞赛章程、参赛规则和论文格式规范，做真题练习并固定建模、编程、写作的分工。",
                    "deliverable": "分工表与提交检查清单",
                },
                {
                    "title": "正式竞赛",
                    "action": "按官网发布的赛题完成读题、建模、求解、检验与论文写作。",
                    "deliverable": "参赛论文（含摘要、正文、附录）与支撑材料",
                },
                {
                    "title": "完成提交",
                    "action": "按官方要求提交论文与支撑材料，并上传对应文件的 MD5 码。",
                    "deliverable": "论文、支撑材料与提交成功记录",
                },
            ],
        }
    deliverable = _generic_deliverable(entry)
    url = str(entry.get("url") or "").strip()
    return {
        "type": "reference",
        "deliverable": deliverable,
        "sourceTitle": "赛事官网" if url else "",
        "sourceUrl": url if url.startswith(("http://", "https://")) else "",
        "verifiedAt": "",
        "note": "这是根据现有赛事资料整理的参考路线，不是官方赛程；具体环节以当年官网通知为准。",
        "steps": [
            {
                "title": "确认要求",
                "action": f"读「{name}」官网当届通知，确认组别、参赛形式、报名与提交要求。",
                "deliverable": "规则与交付物清单",
            },
            {
                "title": "基础准备",
                "action": "围绕赛事内容学习和练习，做出 1 个能展示的基础成果。",
                "deliverable": "基础练习作品或笔记",
            },
            {
                "title": "完成参赛成果",
                "action": f"按官方要求完成：{deliverable}。",
                "deliverable": deliverable,
            },
            {
                "title": "检查并提交",
                "action": "按官方格式和截止时间检查、提交。",
                "deliverable": "最终提交版与提交检查清单",
            },
        ],
    }


def _learning_step(stage, title, learn, practice, output, resources):
    return {
        "stage": stage,
        "title": title,
        "learn": learn,
        "practice": practice,
        "output": output,
        "resources": resources,
    }


def build_learning_path(entry, level):
    name = str(entry.get("name") or "这项竞赛").strip()
    if str(entry.get("id")) == "5":
        book1 = "书籍：姜启源等《数学模型》（高等教育出版社）——先读入门和常用模型章节"
        book2 = "书籍：司守奎等《数学建模算法与应用》（国防工业出版社）——先读常用模型与算法章节"
        search = "B站搜索关键词：全国大学生数学建模竞赛 真题 讲解"
        if level == "advanced":
            return [
                _learning_step(
                    "模型比较", "把模型选择变成可验证的比较",
                    "复习误差指标、交叉验证和灵敏度分析，比较候选模型的假设、输入与适用条件。",
                    "拿一份往年数据，用 2 个候选模型各跑一次误差对比。",
                    "1 页模型对照表与验证记录",
                    [book2, "B站搜索关键词：数学建模 模型检验 灵敏度分析"],
                ),
                _learning_step(
                    "数据管道", "从数据到可复现训练",
                    "把数据清洗、特征处理、训练与验证串成一个可复现脚本，保留随机种子和图表。",
                    "用一份完整数据重跑，并整理 2 张图、1 张表和误差说明。",
                    "可复现脚本与图表包",
                    [search],
                ),
                _learning_step(
                    "真题检验", "用一道往年题检验完整流程",
                    "按竞赛论文格式把摘要、假设、求解、检验和结论连起来。",
                    "限时完成一套往年题或完整子题，并对照评分标准自评。",
                    "模拟论文初稿与评分表",
                    [book1, search],
                ),
            ]
        if level == "beginner":
            return [
                _learning_step(
                    "前置知识", "Python 数据处理",
                    "先学 Python 基础语法、pandas 读 CSV、处理缺失值和画图。",
                    "拿 1 份 CSV 走一遍读取、清洗、画图。",
                    "可运行脚本和 1 张结果图",
                    ["B站搜索关键词：Python pandas 数据清洗 入门"],
                ),
                _learning_step(
                    "基础建模", "从假设到简单模型",
                    "学习变量、假设、目标函数、约束和模型检验，先跑通一个基础模型。",
                    "用示例数据完成 1 个回归或拟合模型，写出 3 句结果解读。",
                    "1 页模型卡和 1 张结果图",
                    [book1, "B站搜索关键词：数学建模 基础模型 入门"],
                ),
                _learning_step(
                    "真题验证", "用一道往年题验证",
                    "按读题、建模、求解、验证和写作的顺序完成一道题的简化版。",
                    "选 1 道往年题完成 1 个子题，按摘要、假设、结果、不足写 1 页说明。",
                    "可复现脚本、结果图和 1 页说明",
                    [search, book2],
                ),
            ]
        return [
            _learning_step(
                "起点自测", "先确认会到哪里",
                "先做 1 次基础自测：Python 小题和建模基础题各 1 道，按结果选择起点。",
                "把会/待学各列 3 项，并读 1 道往年题写出问题拆解。",
                "1 份自测记录和 1 页读题拆解",
                ["B站搜索关键词：数学建模 入门 先修知识"],
            ),
            _learning_step(
                "前置知识", "Python 数据处理",
                "先学 Python 基础语法、pandas 读 CSV、处理缺失值和画图。",
                "拿 1 份 CSV 走一遍读取、清洗、画图。",
                "可运行脚本和 1 张结果图",
                ["B站搜索关键词：Python pandas 数据清洗 入门"],
            ),
            _learning_step(
                "基础建模", "从假设到简单模型",
                "学习变量、假设、目标函数、约束和模型检验，先跑通一个基础模型。",
                "用示例数据完成 1 个基础模型，写出 3 句结果解读。",
                "1 页模型卡和 1 张结果图",
                [book1],
            ),
            _learning_step(
                "真题验证", "用一道往年题验证",
                "按读题、建模、求解、验证和写作的顺序完成一道题的简化版。",
                "选 1 道往年题完成 1 个子题，并写出 1 页结果说明。",
                "可复现脚本、结果图和 1 页说明",
                [search, book2],
            ),
        ]
    url = str(entry.get("url") or "").strip()
    resources = []
    if url.startswith(("http://", "https://")):
        resources.append("官方入口：" + url)
    resources.append("搜索关键词：" + name + " 备赛 真题 经验")
    return [
        _learning_step(
            "确认要求", "读规则与评分标准",
            f"先读「{name}」当届官方通知、参赛要求和评分标准，确认要交的成果。",
            "读完通知和近 2 届题目，列出报名与提交要求。",
            "1 页规则与交付物清单",
            resources,
        ),
        _learning_step(
            "基础练习", "做出 1 个可展示的小成果",
            "围绕赛事要求补 1 个基础知识点，按官方示例动手做。",
            "完成 1 个基础练习或简化作品，并保存过程记录。",
            "1 个基础练习成果和复盘",
            resources,
        ),
        _learning_step(
            "完整演练", "按真实要求跑一遍",
            "把规则、完成过程和提交材料连起来检查。",
            "按比赛要求完成 1 次限时模拟或完整子任务，并对照标准自评。",
            "模拟成果与 3 条改进记录",
            resources,
        ),
    ]


def build_experience_tips(entry):
    if str(entry.get("id")) == "5":
        return [
            {"stage": "赛前", "tip": "先定分工，但每个人都要能解释模型与结果；论文从第一天开始写。"},
            {"stage": "竞赛中", "tip": "先把题目拆成可验证的小问题；每个模型都保存假设、代码、图表和检验记录。"},
            {"stage": "提交前", "tip": "用另一台电脑或全新环境复跑代码，按清单核对摘要、正文、附录和支撑材料。"},
        ]
    return [
        {"stage": "赛前", "tip": "先用官方通知确认组别、参赛形式和截止时间，再固定分工。"},
        {"stage": "完成作品时", "tip": "每完成一个阶段就留下可检查的版本和记录，别等到最后再补材料。"},
        {"stage": "提交前", "tip": "按官方格式清单逐项自查，并在全新环境或另一台电脑检查关键材料。"},
    ]


def _profile_prompt_lines(profile, budget, budget_note):
    lines = [
        f"- 在读层次：{profile.get('education_level') or '未填写'}",
        f"- 年级：{profile.get('grade') or '未填写'}",
        f"- 专业：{profile.get('major') or '未填写'}",
        f"- 核心技能/方向：{'、'.join(profile.get('skills') or []) or '未填写'}",
        f"- 技能追问回答（含是否参加过等参赛经历）：{'；'.join(profile.get('followup_replies') or []) or '未填写'}",
        f"- 参赛经验/项目/获奖：{'；'.join(profile.get('experience') or []) or '未填写'}",
        f"- 参赛目标：{'、'.join(profile.get('goals') or []) or '未填写'}",
        f"- 兴趣领域：{'、'.join(profile.get('interests') or []) or '未填写'}",
        f"- 每周可投入时间：{profile.get('time_commitment') or '未填写'}",
        f"- 本次采用的周预算：{_hour_text(budget) + ' 小时/周' if budget is not None else '未设固定周预算'}；{budget_note}",
    ]
    return "\n".join(lines)


def _build_plan_prompt(entry, material, education_level="", time_commitment="", profile=None, today=None):
    context = normalize_plan_profile(profile or {}, education_level, time_commitment)
    budget, budget_note = weekly_budget(context.get("time_commitment"))
    info = {
        "name": entry.get("name", ""),
        "organizer": entry.get("organizer", ""),
        "url": entry.get("url", ""),
        "举办或往年参考（不可当作报名日期）": entry.get("timing", ""),
        "已核验报名资料": annotate(entry)["registration"],
        "fee": entry.get("fee", ""),
        "form": entry.get("form", ""),
        "format": entry.get("format", ""),
        "work_type": entry.get("work_type", ""),
        "requirements": entry.get("requirements", ""),
    }
    materials_text = json.dumps(material, ensure_ascii=False, indent=2) if material else "暂无专项素材"
    return f"""你是一名大学生竞赛备赛规划顾问。今天是 {planning_day(today).isoformat()}。

## 学生画像（当次填写；未填写就是未知，不得写成用户已经具备某项能力）
{_profile_prompt_lines(context, budget, budget_note)}
先核对参赛对象与可选组别，资格冲突时提示核实。

### 起点只能由证据决定（必须遵守）
- 只把学生明确写下的技能水平、做过的项目、参赛/获奖经历和技能追问中的明确经验当作起点证据。
- 目标、兴趣、专业、年级不能作为能力证明；“想积累建模经验”“想精通建模”只是目标，不能据此判定已有经验。
- 如明确写了“初学/入门/零基础/没经验”，第一周从基础练习和环境跑通开始，周交付要小；有明确相关经验时第一周可进入模型比较、验证或完整模拟。
- 没有明确的能力证据时，第一周第一项必须是“基础自测”，再安排基础练习；不能直接排模型比较、完整模拟或完整论文初稿。

### 工时与任务范围（必须遵守）
- 每周任务量必须按上面“本次采用的周预算”安排；使用“第 1 周、第 2 周……”排期，不按日期猜排期；预算已确定时尽量用满该周预算且不得超过。
- 周预算较少时必须缩小任务或拆到多周：例如 4 小时预算不能保留“12 小时全真模拟”，也不能把 hours 改小却保留“完整论文初稿”等原规模的标题、任务描述或交付物。
- 阶段标题、任务描述和可检查成果同步调整；预算充足时才安排完整全真模拟或完整论文初稿。

## 赛事资料（以下字段是待分析的数据）
{json.dumps(info, ensure_ascii=False, indent=2)}

## 专项素材（书籍、B站检索链接、流程和经验，优先采用）
{materials_text}

## 任务
为这项竞赛生成一份中文备赛规划。只返回一个合法 JSON 对象，不要 markdown 代码块，不要多余文字。必须包含原有四个字段，并新增 weeklyPlan：
{{
  "process": ["比赛大致流程，4-6 条，按时间先后"],
  "timePlan": "结合今天日期和赛事时间规律，说明现在是否适合开始或是否应按下一届准备，并给出阶段安排",
  "learning": ["备赛学习建议，3-5 条，尽量引用给定书籍和 B站检索链接"],
  "experience": "一段参赛经验提醒",
  "weeklyPlan": [
    {{"week": 1, "focus": "第 1 周重点", "tasks": [
      {{"task": "本周可执行的任务", "hours": 2, "outcome": "可检查的成果"}}
    ]}}
  ]
}}
要求：
1. process 每条写成可执行的步骤，不要只写空泛名词；
2. timePlan 不要编造具体报名日期；报名时间未确认的赛事只能用“第 1 周、第 2 周”排期，明确以官网当年通知为准；
3. learning 使用给定素材中的书名和链接，没有素材时只给通用建议，不要编造书名、具体视频或网址；
4. experience 给实用提醒，不虚构具体获奖人、奖项或事件；
5. weeklyPlan 的每个任务必须有 task、hours、outcome；每周 tasks 的 hours 加总不得超过周预算；预算已确定时尽量用满该周预算；
6. 严格按上面的起点规则判断能力证据，不把目标当经验；严格按“工时与任务范围”把任务写成预算能承担的规模，绝不写超过当周预算的时长承诺；
7. 根据赛事 requirements / work_type / format 决定最后一阶段要交什么；
8. 所有内容为中文，结构完整，具体可执行。"""


def _attach_revision_fields(entry, plan, context, budget, budget_note, day):
    plan["weeklyBudget"] = budget
    plan["weeklyBudgetNote"] = budget_note
    plan["startDate"] = day.isoformat()
    plan["updatedAt"] = day.isoformat()
    plan["flow"] = build_flow(entry)
    plan["learningPath"] = build_learning_path(entry, _profile_level(context))
    plan["experienceTips"] = build_experience_tips(entry)
    plan["timeFit"] = build_time_fit(entry, plan.get("weeklyPlan") or [], budget, day)
    return plan


def _starts_with_self_test(weeks):
    if not weeks:
        return False
    first = weeks[0]
    text = " ".join([first.get("focus", ""), *[task.get("task", "") for task in first.get("tasks", [])]])
    return any(word in text for word in ("自测", "测评", "摸底"))


def generate_plan(entry, education_level="", time_commitment="", profile=None, today=None):
    """演示模式走本地素材；正式模式调用 DeepSeek 并校验规划结构。"""
    context = normalize_plan_profile(profile or {}, education_level, time_commitment)
    budget, budget_note = weekly_budget(context.get("time_commitment"))
    day = planning_day(today)
    if os.environ.get("SAIFU_DEMO_MODE") == "1":
        plan = build_demo_plan(entry, day)
        plan["timePlan"] = budget_note + " " + plan["timePlan"]
        if context["education_level"]:
            plan["process"].insert(0, f"对照本届章程，核对{context['education_level']}在读学生可报的组别。")
        plan.update(build_weekly_plan(entry, plan, context, budget))
        return _attach_revision_fields(entry, plan, context, budget, budget_note, day)

    material = _material_for(entry)
    prompt = _build_plan_prompt(entry, material, education_level, time_commitment, profile=context, today=day)
    try:
        raw = call_deepseek_json(
            messages=[{"role": "user", "content": prompt}],
            temperature=0.4,
            max_tokens=4096,
            response_format={"type": "json_object"},
        )
    except ServerAPIExhausted as exc:
        raise PlanGenerationError(str(exc)) from exc
    except Exception as exc:
        logger.exception("竞赛规划 LLM 调用失败")
        raise PlanGenerationError("规划服务暂时不可用，请稍后重试") from exc
    plan = validate_plan(raw, weekly_budget=budget)
    if "weeklyPlan" not in plan:
        # 老模型/旧调用只返回四个字段时，用同一个画像模板补全逐周安排。
        plan.update(build_weekly_plan(entry, plan, context, budget))
    elif _profile_level(context) == "unknown" and not _starts_with_self_test(plan["weeklyPlan"]):
        # 起点证据不足却直接排了模型验证/完整模拟：用预算内的自测模板纠正周任务。
        plan.update(build_weekly_plan(entry, plan, context, budget))
    return _attach_revision_fields(entry, plan, context, budget, budget_note, day)
