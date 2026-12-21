"""
Pydantic 校验模型 —— 画像入参校验 + 对 LLM 返回的竞赛条目做字段级验收。

原问题：
  1. call_deepseek_json 用正则拼凑坏掉的 JSON，缺字段就静默变成 []，前端就显示空白；
  2. match_score 可能被 LLM 输出成字符串 "85" 或越界值 200，后面 int() 排序会崩；
  3. 缺 name 的空条目没被过滤，最终展示里出现「（空）」。

这里的 validate_competitions() 做三件事：丢空条目、强转/夹取 match_score、补齐默认字段。
"""
from typing import Annotated, Any, Optional

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator


def _join_profile_text(value: Any) -> Any:
    """把多选数组归一成匹配引擎使用的文本；非数组原样交给 Pydantic 校验。"""
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (list, tuple)):
        parts = []
        for item in value:
            if item is None:
                continue
            text = str(item).strip()
            if text:
                parts.append(text)
        return "、".join(parts)
    return value


def _normalize_goal_values(value: Any) -> Any:
    """把参赛目标归一成去空白的字符串列表；非法类型留给 Pydantic 报错。"""
    if value is None:
        return []
    if isinstance(value, str):
        text = value.strip()
        return [text] if text else []
    if isinstance(value, (list, tuple)):
        out = []
        for item in value:
            if item is None:
                continue
            text = str(item).strip()
            if text:
                out.append(text)
        return out
    return value


def normalize_profile_fields(data: Any) -> Any:
    """把简化画像字段映射为旧接口内部使用的 goals/interests/skills 形式。

    规范字段存在时优先；保留原始字典的其他键，返回浅拷贝，不修改调用方数据。
    """
    if not isinstance(data, dict):
        return data
    out = dict(data)
    if "goal" in data:
        out["goals"] = _normalize_goal_values(data.get("goal"))
    elif "goals" in data:
        out["goals"] = _normalize_goal_values(data.get("goals"))
    if "interest" in data:
        out["interests"] = _join_profile_text(data.get("interest"))
    elif "interests" in data:
        out["interests"] = _join_profile_text(data.get("interests"))
    if "skills" in data:
        out["skills"] = _join_profile_text(data.get("skills"))
    if "core_skills" in data:
        out["core_skills"] = _join_profile_text(data.get("core_skills"))
    return out


class ProfileInput(BaseModel):
    """画像入参：规范字段为 school/major/grade/skills/goal/interest，兼容旧字段。

    规范字段见任务书；旧的 goals/interests 仍可提交，规范字段存在时优先。
    技能追问是可选字段，旧版调用可省略。
    """

    school: Optional[str] = ""
    major: Optional[str] = ""
    grade: Optional[str] = ""
    education_level: Optional[str] = ""
    interests: Optional[str] = Field(
        default="", validation_alias=AliasChoices("interest", "interests")
    )
    skills: Optional[str] = ""
    followups: dict[
        Annotated[str, Field(min_length=1, max_length=50)],
        Annotated[list[Annotated[str, Field(min_length=1, max_length=120)]], Field(max_length=10)],
    ] = Field(default_factory=dict, max_length=20)
    tech_directions: Optional[list] = []
    tools: Optional[list] = []
    other_skills: Optional[str] = ""
    goals: Optional[list] = Field(
        default_factory=list, validation_alias=AliasChoices("goal", "goals")
    )
    time_commitment: Optional[str] = ""
    available_months: Optional[str] = ""
    summer_winter: Optional[str] = ""
    preference: Optional[str] = ""
    team_preference: Optional[str] = ""
    preferred_duration: Optional[str] = ""
    preferred_format: Optional[str] = ""
    fee_budget: Optional[str] = ""
    language_pref: Optional[str] = ""
    has_advisor: Optional[str] = ""
    can_cross_school: Optional[str] = ""
    avoid_types: Optional[str] = ""
    past_highest_award: Optional[str] = ""
    representative_projects: Optional[list] = []
    has_portfolio: Optional[bool] = False
    portfolio_link: Optional[str] = ""
    has_lab: Optional[bool] = False
    join_school_team: Optional[bool] = False
    need_teammate: Optional[bool] = False
    min_award: Optional[str] = ""
    ideal_goal: Optional[str] = ""
    strategy: Optional[str] = ""
    # 可选：用户自己的 API Key（存在浏览器 localStorage，不落盘）
    user_api_key: Optional[str] = ""
    # 可选：用户指定的 API Base URL 和模型（支持 OpenAI / 豆包 等）
    user_api_base_url: Optional[str] = ""
    user_api_model: Optional[str] = ""

    @field_validator("skills", "interests", mode="before")
    @classmethod
    def _coerce_profile_text(cls, value: Any) -> Any:
        return _join_profile_text(value)

    @field_validator("goals", mode="before")
    @classmethod
    def _coerce_goals(cls, value: Any) -> Any:
        return _normalize_goal_values(value)


class PlanInput(BaseModel):
    """生成竞赛规划的请求体：兼容仅提交 competitionId 的旧客户端。

    旧客户端只传 education_level / time_commitment；新客户端补充画像表单
    实际采集的专业、技能、目标、兴趣、追问，以及早期画像可能保存的获奖/项目。
    """

    competitionId: str | int
    education_level: Optional[str] = ""
    time_commitment: Optional[str] = ""
    major: Optional[str] = ""
    grade: Optional[str] = ""
    skills: Optional[list[str]] = Field(default_factory=list)
    goals: Optional[list[str]] = Field(
        default_factory=list, validation_alias=AliasChoices("goal", "goals")
    )
    interests: Optional[list[str]] = Field(
        default_factory=list, validation_alias=AliasChoices("interest", "interests")
    )
    followups: Optional[dict] = Field(default_factory=dict)
    customSkills: Optional[list[str]] = Field(default_factory=list)
    past_highest_award: Optional[str] = ""
    representative_projects: Optional[list[str]] = Field(default_factory=list)
    experience: Optional[str] = ""
    competition_experience: Optional[str] = ""
    weekly_hours: Optional[str] = ""

    @field_validator("skills", "goals", "interests", "customSkills", "representative_projects", mode="before")
    @classmethod
    def _coerce_plan_list(cls, value: Any) -> Any:
        return _normalize_goal_values(value)


class ImportResearchInput(BaseModel):
    """导入用户报告 + 触发调研的请求体。"""

    user_data: dict

    @field_validator("user_data", mode="before")
    @classmethod
    def _normalize_user_data(cls, value: Any) -> Any:
        return normalize_profile_fields(value)


class TargetResearchInput(BaseModel):
    """定向调研（知道比赛名称）请求体；画像六字段与 /api/match 同名。"""

    school: str = ""
    major: str = ""
    grade: str = ""
    education_level: str = ""
    competition_name: str = ""  # 用户指定的比赛名称
    skills: Optional[str] = ""
    major_category: str = ""
    goals: Optional[list] = Field(
        default_factory=list, validation_alias=AliasChoices("goal", "goals")
    )
    interests: Optional[str] = Field(
        default="", validation_alias=AliasChoices("interest", "interests")
    )
    time_commitment: str = ""
    alias: str = ""
    # 可选：用户自己的 API Key
    user_api_key: Optional[str] = ""
    user_api_base_url: Optional[str] = ""
    user_api_model: Optional[str] = ""

    @field_validator("skills", "interests", mode="before")
    @classmethod
    def _coerce_text(cls, value: Any) -> Any:
        return _join_profile_text(value)

    @field_validator("goals", mode="before")
    @classmethod
    def _coerce_goals(cls, value: Any) -> Any:
        return _normalize_goal_values(value)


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
