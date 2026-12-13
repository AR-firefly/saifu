"""
Pydantic 校验模型 —— 对 LLM 返回的竞赛条目做字段级验收。

原问题：
  1. call_deepseek_json 用正则拼凑坏掉的 JSON，缺字段就静默变成 []，前端就显示空白；
  2. match_score 可能被 LLM 输出成字符串 "85" 或越界值 200，后面 int() 排序会崩；
  3. 缺 name 的空条目没被过滤，最终展示里出现「（空）」。

这里的 validate_competitions() 做三件事：丢空条目、强转/夹取 match_score、补齐默认字段。
"""
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, field_validator


def _coerce_score(v: Any) -> int:
    try:
        s = int(float(v))
    except (TypeError, ValueError):
        return 0
    return max(0, min(100, s))


def _coerce_recommend_index(v: Any) -> int:
    try:
        s = int(float(v))
    except (TypeError, ValueError):
        return 3
    return max(1, min(5, s))


class CompetitionEntry(BaseModel):
    """单条竞赛匹配结果（对齐 engine._build_json_template 的字段）。"""
    model_config = ConfigDict(extra="allow")

    type: str = "competition"
    name: str = ""
    match_score: int = 0
    match_reason: str = ""
    cat: str = ""
    benefits: str = ""
    pitfalls: str = ""
    recommend_index: int = 3
    registration_form: str = ""
    registration_url: str = ""
    official_url: str = ""
    registration_deadline: str = ""
    suitable_majors: str = ""
    cross_school_allowed: bool = True
    participation_type: str = ""
    is_free: bool = True
    fee_amount: str = ""
    notes: str = ""
    source_url: str = ""
    source_type: str = ""
    desc: str = ""
    deadline_reference: str = ""
    focus: str = ""

    _score = field_validator("match_score", mode="before")(_coerce_score)
    _rec = field_validator("recommend_index", mode="before")(_coerce_recommend_index)

    def merged(self) -> dict:
        """把校验后的字段与未声明的额外字段合并回一个 dict。"""
        return {**self.__pydantic_extra__, **self.model_dump()}


def validate_competitions(raw: Any) -> list[dict]:
    """校验一串 LLM 返回的竞赛条目。

    - 非 dict 的元素跳过；
    - name 为空白的条目丢弃（空条目会污染前端展示）；
    - match_score / recommend_index 强转为合法整数；
    - 返回合并后的 dict 列表（保留额外字段）。
    """
    if not isinstance(raw, list):
        return []
    out: list[dict] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        if not str(item.get("name", "")).strip():
            continue
        try:
            entry = CompetitionEntry(**item)
        except Exception:
            # 单条校验失败不拖垮整批，尽力保留原始 dict
            if str(item.get("name", "")).strip():
                out.append(item)
            continue
        out.append(entry.merged())
    return out


def validate_personal_summary(raw: Any) -> dict:
    """校验个人总结结构，缺字段给安全兜底，保证 advice/risks/summary 三件套齐全。"""
    if not isinstance(raw, dict):
        raw = {}
    advice = raw.get("advice") if isinstance(raw.get("advice"), dict) else {}
    risks = raw.get("risks") if isinstance(raw.get("risks"), list) else []
    summary = raw.get("summary", "")

    if not isinstance(advice.get("time_plan"), str):
        advice["time_plan"] = ""
    if not isinstance(advice.get("skill_improvement"), str):
        advice["skill_improvement"] = ""
    if not isinstance(advice.get("team_strategy"), str):
        advice["team_strategy"] = ""

    cleaned_risks = []
    for r in risks:
        if isinstance(r, dict) and r.get("type"):
            cleaned_risks.append({
                "type": str(r.get("type", "")),
                "detail": str(r.get("detail", "")),
                "solution": str(r.get("solution", "")),
            })

    return {
        "advice": advice,
        "risks": cleaned_risks,
        "summary": str(summary or ""),
    }
