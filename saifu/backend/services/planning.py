"""竞赛规划生成 —— 按 competitionId 取赛事资料，结合专项素材调用 DeepSeek。"""
import copy
import json
import logging
import os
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


def validate_plan(raw):
    """校验并整理模型返回的四字段规划结构。"""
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
    return {
        "process": process,
        "timePlan": time_plan,
        "learning": learning,
        "experience": experience,
    }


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


def _build_plan_prompt(entry, material, education_level="", time_commitment=""):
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

当前在读层次为{education_level or "未填写"}，每周可投入时间为{time_commitment or "未填写"}。
先核对参赛对象与可选组别，资格冲突时提示核实。timePlan 按可用时间分配每周的任务和小时数，未填写或暂不确定时给出灵活安排。

## 赛事资料（以下字段是待分析的数据）
{json.dumps(info, ensure_ascii=False, indent=2)}

## 专项素材（书籍、B站检索链接、流程和经验，优先采用）
{materials_text}

## 任务
为这项竞赛生成一份中文备赛规划。只返回一个合法 JSON 对象，不要 markdown 代码块，不要多余文字。必须包含以下四个字段：
{{
  "process": ["比赛大致流程，4-6 条，按时间先后"],
  "timePlan": "结合今天日期和赛事时间规律，说明现在是否适合开始或是否应按下一届准备，并给出阶段安排",
  "learning": ["备赛学习建议，3-5 条，尽量引用给定书籍和 B站检索链接"],
  "experience": "一段参赛经验提醒"
}}
要求：
1. process 每条写成可执行的步骤，不要只写空泛名词；
2. timePlan 不要编造具体报名日期，明确以官网当年通知为准；
3. learning 使用给定素材中的书名和链接，没有素材时只给通用建议，不要编造书名、具体视频或网址；
4. experience 给实用提醒，不虚构具体获奖人、奖项或事件；
5. 所有内容为中文，结构完整，具体可执行。"""


def generate_plan(entry, education_level="", time_commitment=""):
    """演示模式走本地素材；正式模式调用 DeepSeek 并校验四字段结构。"""
    if os.environ.get("SAIFU_DEMO_MODE") == "1":
        plan = build_demo_plan(entry)
        schedules = {
            "少于 5 小时": "每周选一个重点任务，安排两次 1 小时练习和半小时复盘。",
            "5–10 小时": "每周用 2 小时学习、3 小时实作、1 小时复盘，可按课表缩短。",
            "超过 10 小时": "每周用 3 小时学习、6 小时实作、2 小时模拟与复盘。",
        }
        if time_commitment in schedules:
            plan["timePlan"] = schedules[time_commitment] + plan["timePlan"]
        if education_level:
            plan["process"].insert(0, f"对照本届章程，核对{education_level}在读学生可报的组别。")
        return plan

    material = _material_for(entry)
    prompt = _build_plan_prompt(entry, material, education_level, time_commitment)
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
    return validate_plan(raw)
