"""竞赛规划生成 —— 按 competitionId 取赛事资料，结合专项素材调用 DeepSeek。"""
import copy
import json
import logging
import math
import os
import re
from datetime import date

from services.ai_client import call_deepseek_json, ServerAPIExhausted
from services.knowledge_base import _kb_raw
from services.registration import annotate

logger = logging.getLogger(__name__)

_MATERIALS_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "planning_materials.json")
with open(_MATERIALS_PATH, "r", encoding="utf-8") as _f:
    _PLAN_MATERIALS = json.load(_f)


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
    """Only use wording actually present in the profile; no inferred ability."""
    text = " ".join([
        profile.get("major", ""),
        *profile.get("skills", []),
        *profile.get("followup_replies", []),
        *profile.get("experience", []),
        *profile.get("goals", []),
        *profile.get("interests", []),
    ]).casefold()
    if re.search(r"初学|入门|零基础|刚开始|刚学|没学过|没经验|没有经验|第一次", text):
        return "beginner"
    cleaned = text.replace("没参加过", "").replace("没有参加过", "")
    if re.search(r"经验|熟练|精通|擅长|参加过|获奖|省一|国一|一等奖", cleaned):
        return "advanced"
    return "standard"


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


def _math_demo_weeks(level):
    """本地模板的数学建模路线：入门先补基础，有经验者直接比较模型并验证。"""
    if level == "advanced":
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
            _week("12 小时压缩全真模拟", [
                _task("按正式流程完成 1 套往年真题的 12 小时全真模拟（读题→建模→求解→写作）", 10,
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

    if level == "beginner":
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
            _week("4 小时简化模拟", [
                _task("限时 4 小时完成一道简化题的读题、建模与求解", 3, "提交可复现代码和 1 页结果"),
                _task("写 1 页摘要（问题、方法、结果、不足）", 1, "1 页摘要初稿"),
            ]),
            _week("复盘与最终交付清单", [
                _task("按评分标准给模拟论文打分，列出 3 条改进", 1.5, "1 份评分表和 3 条修改清单"),
                _task("对照赛事要求整理提交清单（论文摘要、正文、附录与代码）", 1.5, "最终提交检查清单"),
                _task("整理本阶段错题与待学清单", 1, "1 条错题记录和 3 个待补点"),
            ]),
        ]

    return [
        _week("规则确认与起点自测", [
            _task("读官网规则与近两年赛题，列出评分标准和全部交付物", 1.5, "1 页规则与交付物清单"),
            _task("做 1 道基础题或复现 1 个示例，检查现有水平", 2, "1 份自测记录（会/不会各列 3 项）"),
            _task("确定 1 个本周可完成的小目标", 1.5, "1 份周计划"),
        ]),
        _week("数据与基础模型", [
            _task("完成 1 个数据清洗练习并画 1 张图", 2, "1 个可复现脚本 + 1 张图"),
            _task("复现 1 个基础模型并记录假设", 2, "1 份模型卡：假设、输入、输出"),
            _task("整理 3 个还不清楚的概念问题", 1, "3 条待查问题"),
        ]),
        _week("专题训练与短板补齐", [
            _task("按薄弱点完成 1 个专题练习并写复盘", 3, "练习题结果与 1 页复盘"),
            _task("整理 1 页公式或方法论小抄", 1, "1 页可查阅的小抄"),
            _task("与同学或队友对 1 次答案", 1, "3 条修改记录"),
        ]),
        _week("限时真题训练", [
            _task("选自 1 套往年题，限时完成读题、建模与求解", 3, "完整代码和 1 张结果图"),
            _task("整理结果并写出 1 段摘要", 1, "1 段摘要初稿"),
            _task("标出 3 处卡点", 1, "3 条卡点与下次改进"),
        ]),
        _week("全流程模拟与提交检查", [
            _task("按正式流程完成 1 套压缩模拟并组装论文", 3.5, "1 份完整论文和可复现代码"),
            _task("对照评分标准自评并列出 3 条改进", 1, "1 份评分表和 3 条修正清单"),
            _task("对照赛事要求确认最终提交材料", 0.5, "最终提交 checklist"),
        ]),
    ]


def _generic_demo_weeks(entry, plan, level):
    name = entry.get("name", "这项竞赛")
    deliverable = str(entry.get("work_type") or entry.get("format") or "赛事要求的最终作品或材料").strip()
    deliverable = deliverable[:60]
    if level == "advanced":
        return [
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
            _task(f"读「{name}」官网通知，确认最终要交的材料与评分标准", 1.5, "1 页规则与交付物清单"),
            _task("做 1 次基础自测，列出会做与待学的项目", 1.5, "1 页自测清单"),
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
        weeks = _math_demo_weeks(level)
    else:
        weeks = _generic_demo_weeks(entry, plan, level)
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


def _time_prefix(entry):
    timing = entry.get("timing") or "以官网当年通知为准"
    return (
        f"今天是 {date.today().isoformat()}。知识库记录的赛事时间规律是「{timing}」，"
        "具体报名与比赛日期以官网当年通知为准；如果本届已过或不在当前周期内，按下一届提前准备。"
    )


def build_demo_plan(entry):
    """演示模式：不调 LLM，按本地资料返回稳定、可展示的四字段规划。"""
    material = _material_for(entry)
    plan = copy.deepcopy(material) if material else _generic_demo_plan(entry)
    plan["timePlan"] = _time_prefix(entry) + " " + plan["timePlan"]
    return validate_plan(plan)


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


def _build_plan_prompt(entry, material, education_level="", time_commitment="", profile=None):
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
    return f"""你是一名大学生竞赛备赛规划顾问。今天是 {date.today().isoformat()}。

## 学生画像（当次填写；未填写就是未知，不得写成用户已经具备某项能力）
{_profile_prompt_lines(context, budget, budget_note)}
先核对参赛对象与可选组别，资格冲突时提示核实。如画像明确写了“初学/入门/没经验”，第一周就从基础练习和环境跑通开始，周交付要小；如明确写了相关经验，第一周可直接进入模型比较、验证或完整模拟；未写技能时不要假设已有能力，从规则确认和基础自测开始。
每周任务量必须按上面“本次采用的周预算”安排；使用“第 1 周、第 2 周……”排期，不按日期猜排期。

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
6. 根据用户已填写的技能决定起点，根据每周预算决定任务量，根据赛事 requirements / work_type / format 决定最后一阶段要交什么；
7. 所有内容为中文，结构完整，具体可执行。"""


def generate_plan(entry, education_level="", time_commitment="", profile=None):
    """演示模式走本地素材；正式模式调用 DeepSeek 并校验规划结构。"""
    context = normalize_plan_profile(profile or {}, education_level, time_commitment)
    budget, budget_note = weekly_budget(context.get("time_commitment"))
    if os.environ.get("SAIFU_DEMO_MODE") == "1":
        plan = build_demo_plan(entry)
        plan["timePlan"] = budget_note + " " + plan["timePlan"]
        if context["education_level"]:
            plan["process"].insert(0, f"对照本届章程，核对{context['education_level']}在读学生可报的组别。")
        plan.update(build_weekly_plan(entry, plan, context, budget))
        plan["weeklyBudget"] = budget
        plan["weeklyBudgetNote"] = budget_note
        return plan

    material = _material_for(entry)
    prompt = _build_plan_prompt(entry, material, education_level, time_commitment, profile=context)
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
    plan["weeklyBudget"] = budget
    plan["weeklyBudgetNote"] = budget_note
    return plan
