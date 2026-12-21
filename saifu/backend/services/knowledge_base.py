"""
竞赛常识库 — 84 项教育部 A 类竞赛 + 分类/好处/避坑/案例/标签。
竞赛数据从 84项A类竞赛知识库.json 加载；静态内容（好处/避坑/案例等）保留在此文件。
"""

import json
import os
import re as _re
from services.registration import annotate
from services.eligibility import eligible, with_education, workload

# ═══════════════════════════════════════════════════════════
# 0. 加载 84 项 A 类竞赛数据
# ═══════════════════════════════════════════════════════════
_KB_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "84项A类竞赛知识库.json")
_KB_PATH = os.path.normpath(os.path.abspath(_KB_PATH))

try:
    with open(_KB_PATH, "r", encoding="utf-8") as f:
        _kb_raw = json.load(f)
    # 转为 dict，key 为竞赛名称（用于模糊匹配）
    COMPETITION_FACTS: dict[str, dict] = {}
    for entry in _kb_raw:
        names = [entry.get("name", "")]
        alt = entry.get("alt_name", "")
        if alt:
            for a in alt.split(";"):
                a = a.strip()
                if a:
                    names.append(a)
        for n in names:
            if n:
                COMPETITION_FACTS[n] = entry
    print(f"[knowledge_base] 已加载 {len(_kb_raw)} 条 A 类竞赛数据")
except Exception as e:
    print(f"[knowledge_base] 加载 JSON 失败: {e}，降级到内置 9 条")
    # 降级：内置备用
    COMPETITION_FACTS = {}  # 下面会重新构建

# ═══════════════════════════════════════════════════════════
# 1. 竞赛分类速查（两类：学校/教育部类 vs 企业类）
# ═══════════════════════════════════════════════════════════
COMPETITION_CATEGORIES = {
    "🏫 学校/教育部类": {
        "keywords": [
            "大创", "互联网+", "挑战杯", "创新创业", "创新大赛", "三创赛",
            "数学建模", "蓝桥杯", "计算机设计", "电子设计", "机械创新", "化工设计",
            "英语竞赛", "力学竞赛", "结构设计", "数字建筑",
            "信息安全", "网络安全", "软件创新", "物联网",
            "服创", "服务外包", "统计建模", "人工智能",
            "三下乡", "志愿服务", "社会实践", "数据要素",
        ],
        "主办方": "政府/教育部/学校/学会",
        "综测": "✅ 通常计入综测",
        "说明": "由教育部门、学校或学会主办，综测加分通常认可",
    },
    "💼 企业类": {
        "keywords": [
            "华为", "欧莱雅", "宝洁", "联合利华", "工行杯",
            "百度之星", "腾讯", "阿里", "京东", "商赛",
            "营销大赛", "商业精英", "企业赛", "金融科技",
            "品牌大赛", "创新挑战赛",
        ],
        "主办方": "企业",
        "综测": "⚠️ 部分学校不计入，先确认本校政策",
        "说明": "企业主办，综测不一定认可但企业认可度高，常含offer/面试直通",
    },
}

# ═══════════════════════════════════════════════════════════
# 2. 六大好处模板
# ═══════════════════════════════════════════════════════════
BENEFIT_TEMPLATES = {
    "实践能力": "把课堂知识转成可展示的项目、论文、作品或答辩经历",
    "综测保研": "高认可度竞赛通常可作为综测、推免或复试材料，具体加分以本校规则为准",
    "考研复试": "竞赛项目能为复试面试提供可追问的项目经历和能力证据",
    "求职简历": "比赛经历可补充项目经历，证明学习能力、协作能力和交付能力",
    "企业直通": "部分企业赛可能提供实习、面试或雇主接触机会，具体权益以赛方规则为准",
    "跨专业跳板": "跨专业参赛能用作品和过程证明迁移学习能力",
}

# ═══════════════════════════════════════════════════════════
# 3. 六大避坑规则
# ═══════════════════════════════════════════════════════════
PITFALL_RULES = {
    "企业赛": "⚠️ 部分企业赛不计入综测加分！选赛前务必确认你学校的综测规则",
    "需要导师": "⚠️ 此竞赛需要指导老师，大一的同学建议提前联系专业课老师或辅导员",
    "团队赛": "👥 需要组队参赛，建议找专业互补的队友（技术+文案+表达各一人）",
    "高难度": "⚠️ 难度较高，建议有一定基础后再报，或者先跟学长学姐打下手积累经验",
    "时间冲突": "⚠️ 注意比赛时间是否与期末考试冲突，合理安排",
    "费用": "⚠️ 此竞赛有报名费，确认学校是否报销",
}

# ═══════════════════════════════════════════════════════════
# 4. 四大焦点标签
# ═══════════════════════════════════════════════════════════
FOCUS_LABELS = {
    "保研加分": "🎓 该竞赛在多数高校计入综测加分，高层次获奖可直接获保研名额或面试加分",
    "企业直通": "💼 企业主办或冠名，终极大奖常含实习/预录用offer/直通终面卡，企业认可度高",
    "能力锻炼": "💪 侧重实践能力成长，适合积累项目经验，丰富简历，提升综合竞争力",
    "拿奖率高": "🏆 门槛相对较低、获奖比例较高，适合首次参赛建立信心和履历",
}

# ═══════════════════════════════════════════════════════════
# 5. 竞赛常识库（从 JSON 加载 84 条，降级时用内置 9 条）
# ═══════════════════════════════════════════════════════════
if not COMPETITION_FACTS:
    # 降级内置（仅 JSON 加载失败时使用）
    COMPETITION_FACTS = {
    "蓝桥杯": {
        "official_url": "https://dasai.lanqiao.cn",
        "报名窗口": "前一年10月—12月（学校统一报名）；补报至当年3月",
        "省赛时间": "当年4月（通常中旬）",
        "国赛时间": "当年5月底—6月初",
        "报名费": "300元/人",
        "组别": "研究生组/大学A组(985/211)/B组(普通本科)/C组(专科)",
        "参赛形式": "个人",
        "备注": "⚠️ 主要报名期是10-12月！3月仅是个人补报最终截止日",
    },
    "华为ICT大赛": {
        "official_url": "https://e.huawei.com/cn/talent/ict-academy",
        "报名窗口": "每年9月左右启动",
        "赛制": "实践赛(网络/云/基础软件/AI四赛道)+创新赛+编程赛+挑战赛",
        "报名费": "免费",
        "参赛形式": "团队(3人+1指导老师)",
    },
    "数学建模": {
        "official_url": "https://www.mcm.edu.cn",
        "全称": "高教社杯全国大学生数学建模竞赛(CUMCM)",
        "比赛时间": "每年9月上旬（连续72小时）",
        "报名时间": "赛前2-4周（通常8月）",
        "报名费": "约200-300元/队",
        "参赛形式": "团队(3人)",
    },
    "计算机设计大赛": {
        "official_url": "https://jsjds.blcu.edu.cn",
        "全称": "中国大学生计算机设计大赛(4C大赛)",
        "时间线": "校赛3-4月 → 省赛5月 → 国赛7-8月",
        "报名费": "免费",
        "参赛形式": "团队(2-5人)",
        "大类": "软件应用与开发/物联网/AI应用/大数据/数媒等11类",
    },
    "服务外包": {
        "official_url": "https://www.fwwb.org.cn",
        "全称": "中国大学生服务外包创新创业大赛",
        "报名窗口": "每年2-3月",
        "参赛形式": "团队",
        "报名费": "免费",
        "赛道": "A类企业命题+B类创业实践+C类OPC创客+D类腾讯开悟AI",
    },
    "挑战杯": {
        "official_url": "https://www.tiaozhanbei.net",
        "全称": "挑战杯全国大学生课外学术科技作品竞赛/创业计划竞赛",
        "时间线": "校赛秋季→省赛次年春→国赛次年夏（两年一届）",
        "参赛形式": "团队(需要指导老师)",
        "报名费": "免费",
        "备注": "⚠️ 需指导老师，大一建议先跟学长学姐项目积累经验",
    },
    "互联网+": {
        "official_url": "https://cy.ncss.cn",
        "全称": "中国国际大学生创新大赛(原互联网+)",
        "时间线": "校赛4-5月 → 省赛6-8月 → 国赛10月",
        "参赛形式": "团队(需要指导老师)",
        "报名费": "免费",
    },
    "大创": {
        "official_url": "各校教务处官网",
        "全称": "大学生创新创业训练计划项目",
        "时间线": "各校自行安排（通常每年3-5月申报）",
        "参赛形式": "团队(需要指导老师)",
    },
    "信息安全竞赛": {
        "official_url": "https://www.ciscn.cn",
        "全称": "全国大学生信息安全竞赛(CISCN)",
        "时间线": "线上初赛5月 → 分区赛6月 → 全国总决赛7-8月",
        "赛道": "作品赛+创新实践能力赛(CTF)",
        "参赛形式": "团队",
        "报名费": "免费",
    },
}

# ═══════════════════════════════════════════════════════════
# 6. 10个真实案例
# ═══════════════════════════════════════════════════════════
REAL_CASES = [
    {"id": 1, "title": "双非大一进前9%决赛",
     "match": ["挑战杯", "互联网+", "创新创业"],
     "story": "三个双非大一学生，在各种名校队伍中进入前9%决赛",
     "lesson": "学校牌子不是决定因素，关键是你愿不愿意做"},
    {"id": 2, "title": "没得奖也能写进简历",
     "match": ["欧莱雅", "宝洁", "联合利华", "商赛", "企业赛"],
     "story": "参加联合利华商赛没得奖，但完整走完全流程，简历写了调研和策划过程",
     "lesson": "面试官看的是你做了什么、怎么做的，不只是奖项本身"},
    {"id": 3, "title": "企业赛直通offer",
     "match": ["华为", "民生银行", "金融科技", "企业赛"],
     "story": "参加民生银行金融科技挑战赛，特等奖直接获预录用offer",
     "lesson": "企业赛的最大价值不是奖金，而是绕过了简历筛选直接见面试官"},
    {"id": 4, "title": "跨专业入职华为",
     "match": ["编程", "Python", "数学建模", "蓝桥杯", "软件"],
     "story": "机械专业同学参加编程比赛，凭借比赛项目经历跨专业入职华为做程序员",
     "lesson": "比赛是跨专业求职的第一步——用比赛证明你有这个能力"},
    {"id": 5, "title": "成绩不好靠比赛逆袭",
     "match": ["华为", "企业赛", "销售", "营销"],
     "story": "大三之前成绩一般还挂过科，靠华为销售挑战赛拿东北区金奖直通终面入职华为",
     "lesson": "成绩不好不代表没路，用比赛证明自己"},
    {"id": 6, "title": "大创一鱼多吃",
     "match": ["大创", "挑战杯", "互联网+"],
     "story": "一个大创项目改题目参加挑战杯，两个比赛都得奖",
     "lesson": "同一份努力，换个包装可以收获两份"},
    {"id": 7, "title": "数学建模找外援",
     "match": ["数学建模", "数模", "美赛"],
     "story": "拿到题目先找博士生聊3小时请教经验，比自己摸索3天还有用",
     "lesson": "大学竞赛不是闭卷考试，找到有经验的人请教比埋头苦干高效得多"},
    {"id": 8, "title": "商赛进全国前200",
     "match": ["欧莱雅", "商赛", "营销", "品牌"],
     "story": "欧莱雅Brandstorm每年2万+队伍，进前200本身就是简历亮点，凭此找到大厂实习",
     "lesson": "商赛即使没拿大奖，进到一定轮次就是简历亮点"},
    {"id": 9, "title": "指导老师层级决定奖项",
     "match": ["大创", "挑战杯", "互联网+"],
     "story": "唯一做出实物并成功飞行的项目只拿校一等奖，室友没做出来拿国二——指导老师是院长",
     "lesson": "选指导老师尽量找职称高的"},
    {"id": 10, "title": "考研复试331逆袭390",
     "match": ["学术", "科研", "论文"],
     "story": "北京协和医院复试，331分考生凭SCI论文经历逆袭390分对手",
     "lesson": "科研和比赛经历在复试中权重极高，能弥补初试差距"},
]

# ═══════════════════════════════════════════════════════════
# 7. 三大误区 + 小贴士
# ═══════════════════════════════════════════════════════════
MYTHS = [
    "❌ 「只有大佬才能参赛」→ ✅ 大佬都是从小白成长的，双非大一也能进前9%决赛",
    "❌ 「等学了专业课再参加」→ ✅ 不是学会了再比，是在比赛中学会",
    "❌ 「不得奖就白参加了」→ ✅ 认真做了就能写进简历，面试官看过程不看奖状",
]

TIPS = [
    "💡 报名前务必去官网核实截止日期和参赛要求，网络信息可能有误",
    "💡 同类型比赛建议只报 2-3 个，精力分散反而难出成绩",
    "💡 大一优先报低门槛的积累经验 → 大二大三再冲高含金量赛事",
]


# ═══════════════════════════════════════════════════════════
# 函数部分
# ═══════════════════════════════════════════════════════════

def classify_competition(name: str) -> str:
    """根据竞赛名称判断分类（两类：学校/教育部类 vs 企业类）。"""
    name_lower = name.lower()
    for cat, info in COMPETITION_CATEGORIES.items():
        for kw in info["keywords"]:
            if kw.lower() in name_lower:
                return cat
    if "大赛" in name or "竞赛" in name or "杯" in name:
        return "🏫 学校/教育部类"
    return "🏫 学校/教育部类"


def _compact_text(text: str, limit: int = 56) -> str:
    """压缩知识库长文本，避免 benefits 变成大段摘要。"""
    clean = _re.sub(r"\s+", "", str(text or "")).strip()
    if len(clean) <= limit:
        return clean
    return clean[:limit].rstrip("，。、；;：:") + "…"


def _specific_benefit_text(name: str, facts: dict | None) -> str:
    """按竞赛名称/知识库字段生成更有区分度的参加收益。"""
    facts = facts or {}
    name_key = " ".join([
        str(name or ""),
        str(facts.get("name", "")),
        str(facts.get("full_name", "")),
        str(facts.get("alt_name", "")),
    ]).lower()
    haystack = " ".join([
        str(name or ""),
        str(facts.get("name", "")),
        str(facts.get("full_name", "")),
        str(facts.get("alt_name", "")),
        str(facts.get("work_type", "")),
        str(facts.get("format", "")),
        str(facts.get("requirements", "")),
    ]).lower()

    name_priority_rules = [
        (["创新", "创业", "互联网+", "挑战杯", "大创", "三创"], "🚀 项目转化：适合把课程、科研或创业想法包装成申报书、路演和可展示成果"),
        (["蓝桥", "程序设计", "acm", "icpc"], "💻 技术作品：能把算法、开发或AI能力落到代码和系统交付上，适合补强项目履历"),
        (["信息安全", "网络安全", "ctf"], "🔐 安全实战：适合沉淀攻防、漏洞分析或安全作品经历，比单纯刷题更能展示能力"),
    ]
    for keywords, text in name_priority_rules:
        if any(kw.lower() in name_key for kw in keywords):
            return text

    keyword_rules = [
        (["信息安全", "网络安全", "ctf"], "🔐 安全实战：适合沉淀攻防、漏洞分析或安全作品经历，比单纯刷题更能展示能力"),
        (["数学建模", "数模", "统计建模"], "📊 建模写作：集中训练建模、数据处理和论文表达，成果可转成科研或量化项目素材"),
        (["程序设计", "蓝桥", "acm", "icpc", "软件", "服务外包", "计算机", "人工智能", "大数据", "物联网"], "💻 技术作品：能把算法、开发或AI能力落到代码和系统交付上，适合补强项目履历"),
        (["电子", "机械", "智能车", "机器人", "力学", "结构", "化工", "交通", "工程"], "🛠 工程实践：训练方案设计、调试验证和实物/系统交付能力，过程材料很适合复盘展示"),
        (["创新", "创业", "互联网+", "挑战杯", "大创", "三创"], "🚀 项目转化：适合把课程、科研或创业想法包装成申报书、路演和可展示成果"),
        (["英语", "外语", "演讲", "翻译", "写作"], "🗣 表达能力：能沉淀演讲、写作或跨文化沟通证明，对面试和简历叙事有帮助"),
        (["商", "营销", "品牌", "金融", "会计", "电商", "欧莱雅", "宝洁", "联合利华", "brandstorm"], "📈 商业分析：训练调研、用户洞察、方案设计和路演表达，适合补充商业项目案例"),
        (["医学", "生命", "生物", "药", "健康"], "🔬 科研入门：适合积累文献阅读、实验或数据分析经验，形成更规范的学术表达材料"),
        (["艺术", "设计", "广告", "动漫", "创意"], "🎨 作品集：能沉淀可展示作品和创作过程，适合丰富作品集与面试讲述素材"),
    ]
    for keywords, text in keyword_rules:
        if any(kw.lower() in haystack for kw in keywords):
            return text

    work_type = _compact_text(facts.get("work_type", ""))
    if work_type:
        return f"📌 赛事产出：围绕{work_type}，更容易形成可复盘的作品、材料或答辩经验"
    return "📌 能力沉淀：适合把兴趣和课程能力转成一次完整项目经历，便于后续简历和面试复盘"


def get_benefit_text(name: str, benefits_text: str = "") -> str:
    """根据竞赛类型和知识库信息生成差异化好处说明。"""
    cat = classify_competition(name)
    facts = find_fact_match(name) or {}
    parts = []

    if benefits_text:
        parts.append(str(benefits_text).strip())

    if "企业类" in cat:
        parts.append("💼 求职价值：" + BENEFIT_TEMPLATES["企业直通"])
    else:
        parts.append("🎓 综测/升学：" + BENEFIT_TEMPLATES["综测保研"])
    parts.append(_specific_benefit_text(name, facts))
    return "\n│ ".join(parts)


def get_pitfall_text(name: str, is_team: bool, is_free: bool, fee: str) -> str:
    """生成避坑提醒。"""
    cat = classify_competition(name)
    warnings = []

    if "企业类" in cat:
        warnings.append(PITFALL_RULES["企业赛"])
    if is_team:
        warnings.append(PITFALL_RULES["团队赛"])
    if not is_free or (fee and fee not in ["免费", "未知"]):
        warnings.append(PITFALL_RULES["费用"])
    if "挑战杯" in name or "大创" in name or "互联网" in name:
        warnings.append(PITFALL_RULES["需要导师"])

    return "\n│ ⚠️ ".join(warnings) if warnings else "暂无明显坑点，放心报名"


def find_fact_match(name: str) -> dict | None:
    """在 COMPETITION_FACTS 中模糊匹配竞赛名（双向包含 + 归一化回退）。"""
    name_lower = name.lower()
    best_key = None
    best_len = 0

    # 第一轮：双向包含（输入包含键名，或键名包含输入）
    for key in COMPETITION_FACTS:
        kl = key.lower()
        if kl in name_lower or name_lower in kl:
            if len(kl) > best_len:
                best_len = len(kl)
                best_key = key

    # 第二轮：字母数字归一化匹配（回退）
    if not best_key:
        def _norm(s):
            return _re.sub(r'[^a-z0-9一-鿿]', '', s.lower())
        nn = _norm(name_lower)
        for key in COMPETITION_FACTS:
            nk = _norm(key)
            if nk == nn or (len(nk) >= 4 and nk in nn) or (len(nn) >= 4 and nn in nk):
                best_key = key
                break

    if best_key:
        return COMPETITION_FACTS[best_key]
    return None


def enrich_with_facts(competition: dict) -> dict:
    """用内置常识库修正/补充竞赛信息。

    从 84 项 A 类竞赛 JSON 读取：url, timing, format, work_type, requirements, fee, form, note, track 等。
    """
    facts = find_fact_match(competition.get("name", ""))
    if not facts:
        # 尝试用全称匹配
        alt = competition.get("full_name") or competition.get("alt_name", "")
        if alt:
            facts = find_fact_match(alt)
    if not facts:
        return competition

    competition["_verified_by_facts"] = True

    # --- 官网修正 ---
    known_url = (facts.get("url") or facts.get("official_url") or "").rstrip("/")
    comp_url = (competition.get("official_url") or "").rstrip("/")
    if known_url and known_url != comp_url:
        old_url = competition.get("official_url", "")
        if old_url and old_url not in ("未知", "无", ""):
            competition["_url_was"] = old_url
            competition["_url_fixed"] = True
        competition["official_url"] = known_url
    elif known_url and known_url == comp_url:
        competition["_url_verified"] = True

    # --- 时间规律补充 ---
    timing = facts.get("timing", "")
    if timing:
        competition["timing"] = timing
    # --- 费用补充 ---
    fee = facts.get("fee", "")
    if fee and not competition.get("fee_amount"):
        competition["fee_amount"] = fee
        competition["is_free"] = (fee == "免费")

    # --- 参赛形式补充 ---
    form = facts.get("form", "")
    if form and not competition.get("participation_type"):
        if "团队" in form:
            competition["participation_type"] = "团队"
            competition["registration_form"] = "团队"
        elif "个人" in form:
            competition["participation_type"] = "个人"
            competition["registration_form"] = "个人"

    # --- 备注/备注补充 ---
    note = facts.get("note", "")
    if note:
        existing_notes = competition.get("notes", "")
        if note not in (existing_notes or ""):
            competition["notes"] = f"{existing_notes} | 📌 {note}".strip(" |")

    # --- 赛道/组别补充到 desc ---
    extra_desc_parts = []
    for field, label in [("track", "赛道"), ("group", "组别"), ("category", "类别")]:
        val = facts.get(field, "")
        if val and val not in competition.get("desc", ""):
            extra_desc_parts.append(f"{label}: {val}")
    if extra_desc_parts:
        existing_desc = competition.get("desc", "")
        competition["desc"] = f"{existing_desc} | {'; '.join(extra_desc_parts)}".strip(" |")

    # --- 参赛要求补充 ---
    req = facts.get("requirements", "")
    if req and not competition.get("requirements_text"):
        competition["requirements_text"] = req

    return competition


def check_date_sanity(competition: dict, today_str: str) -> list[str]:
    """检查日期是否与常识模式冲突，返回警告列表。"""
    warnings = []
    facts = find_fact_match(competition.get("name", ""))
    if not facts:
        return warnings

    dl = competition.get("registration_deadline", "")
    if not dl or dl == "未知":
        return warnings

    if "蓝桥杯" in competition.get("name", ""):
        if dl[5:7] in ("04", "05"):
            warnings.append("⚠️ 蓝桥杯省赛通常在4月，此截止日期可能是补报/国赛信息，请确认")
    if "数学建模" in competition.get("name", "") or "数模" in competition.get("name", ""):
        if dl[5:7] in ("11", "12"):
            warnings.append("⚠️ 国赛通常在9月举行，此日期可能不是国赛报名截止日，请到 mcm.edu.cn 确认")

    return warnings


def find_related_case(name: str) -> dict | None:
    """匹配相关案例。"""
    best = None
    best_score = 0
    for case in REAL_CASES:
        score = 0
        for kw in case["match"]:
            if kw.lower() in name.lower():
                score += 1
        if score > best_score:
            best_score = score
            best = case
    return best if best_score > 0 else None


# ═══════════════════════════════════════════════════════════
# 本地优先匹配 — 从 84 项 A 类知识库中匹配（不联网，不用 LLM）
# ═══════════════════════════════════════════════════════════

# 常见学生口语/简称 → 知识库规范词（解决「视传」命中不了「视觉传达设计」这类同义问题）
_SYNONYM_MAP = {
    "视传": ["视觉传达", "视觉传达设计", "广告艺术", "平面设计"],
    "数媒": ["数字媒体", "数字艺术", "动画", "动漫"],
    "软工": ["软件工程", "软件", "计算机"],
    "计科": ["计算机", "计算机科学", "软件"],
    "计算机": ["软件", "程序设计", "人工智能", "信息安全"],
    "ai": ["人工智能", "机器学习", "深度学习", "大模型"],
    "人工智能": ["机器学习", "深度学习", "大模型"],
    "大模型": ["人工智能", "机器学习"],
    "商赛": ["商业", "营销", "金融", "管理", "品牌"],
    "电商": ["电子商务", "营销", "商业"],
    "电子": ["电子设计", "电子信息", "电路"],
    "电气": ["电子", "自动化", "控制"],
    "自动化": ["机器人", "智能制造", "控制"],
    "机械": ["机械创新", "机器人", "智能制造"],
    "土木": ["建筑", "结构设计", "土木工程"],
    "建筑": ["土木", "结构设计"],
    "英语": ["外语", "翻译", "演讲"],
    "翻译": ["英语", "外语"],
    "医": ["医学", "临床", "生命科学"],
    "生物": ["生命科学", "医学", "药学"],
    "化工": ["化学", "材料", "能源"],
    "材料": ["化工", "能源"],
    "数学": ["数学建模", "统计", "力学"],
    "统计": ["数学", "数据分析", "数学建模"],
    "会计": ["财会", "财务", "会计", "审计", "税务", "税收", "企业经营"],
    "金融": ["金融科技", "金融", "数智金融", "经济学"],
    "审计": ["审计", "财会", "风险管控"], "医学": ["医学", "临床", "医疗"],
    "中文": ["诵读", "诵写", "文学", "汉语", "语言文字"],
    "编程": ["软件开发", "软件设计", "程序设计", "编程", "代码"],
    "算法": ["程序设计", "算法设计", "算法", "icpc"],
    "python": ["编程", "程序设计", "算法设计", "数据分析", "软件开发"],
    "java": ["编程", "程序设计", "软件开发"], "c++": ["程序设计", "算法设计"],
    "excel": ["统计建模", "数据分析", "财务"],
    "数据分析": ["统计建模", "市场调查与分析", "数据挖掘", "数学建模"],
    "硬件": ["嵌入式", "芯片", "电子设计", "电路"],
    "ui": ["交互设计", "界面设计", "视觉传达", "平面设计"],
    "设计": ["艺术设计", "视觉传达", "数字媒体", "平面设计", "工业设计"],
    "文案写作": ["文案", "广告艺术", "写作"], "剪辑": ["短视频", "影视", "动画"],
    "商业": ["创业", "企业经营", "市场调查", "商业策划"],
    "科研": ["学术论文", "科学研究", "实验设计"],
}


def _char_bigrams(text: str) -> set:
    """把文本切成重叠的双字 bigram（中文友好，无需分词器）。"""
    text = _re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", str(text or "").lower())
    if len(text) < 2:
        return {text} if text else set()
    return {text[i:i + 2] for i in range(len(text) - 1)}


def _overlap(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / max(len(a | b), 1)


def _expand_terms(keywords: set) -> set:
    """把简称/口语展开成同义词，扩大召回（原始词保留）。"""
    out = set(keywords)
    for kw in list(keywords):
        for syn in _SYNONYM_MAP.get(kw, []):
            out.add(syn)
    return out


# 画像中的正式专业名、简称和前端选项共享方向词。只做单层扩展，避免相关词无限传播。
_DIRECTIONS = {
    "会计学": "会计", "财务管理": "会计", "审计学": "审计", "金融学": "金融",
    "数字媒体技术": "数媒", "数字媒体艺术": "数媒", "数字媒体": "数媒",
    "视觉传达设计": "视传", "视觉传达": "视传", "视觉设计": "视传",
    "计算机科学与技术": "计算机", "计科": "计算机", "软件工程": "软工",
    "数学与应用数学": "数学", "应用数学": "数学", "统计学": "统计",
    "电子信息工程": "电子", "电子信息科学与技术": "电子",
    "机械工程": "机械", "机械设计制造及其自动化": "机械",
    "电气工程及其自动化": "电气", "土木工程": "土木", "临床医学": "医学",
    "汉语言文学": "中文", "生物科学": "生物", "化学工程与工艺": "化工",
    "算法竞赛": "算法", "编程开发": "编程", "人工智能": "ai",
}

# 近义专业名比相关领域更可靠。通用技能只提供辅助证据。
_CORE_TERMS = {
    "会计": ("会计", "财会", "财务"), "医学": ("临床", "医学"),
    "数媒": ("数字媒体", "数字艺术"), "视传": ("视觉传达", "平面设计", "广告艺术"),
    "计算机": ("计算机",), "软工": ("软件",), "电子": ("电子信息", "电子设计", "电路"),
    "数学": ("数学建模",), "金融": ("金融",), "机械": ("机械",),
    "中文": ("诵读", "诵写", "汉语"), "统计": ("统计",), "ai": ("人工智能",),
    "编程": ("编程", "程序设计", "软件开发"), "算法": ("算法", "程序设计"),
}

_GOAL_TERMS = {
    "求职直通": ["实习", "招聘", "直通", "offer"], "企业实习": ["实习", "企业命题"],
    "拿奖金": ["奖金"], "丰富简历": ["作品集", "项目实践"],
    "能力锻炼": ["实训", "实践", "实战"], "保研加分": ["推免", "保研", "综测"],
}
# 泛词不能独立触发推荐。保留“设计”这类选项对应的具体方向。
_GENERIC = {"竞赛", "比赛", "大赛", "技术", "工程", "设计", "实践", "项目", "产品", "答辩", "控制", "管理",
            "大学生", "不限", "没有", "其他", "参加过", "没参加过", "没怎么用过", "未填写"}


def _tokens(value):
    values = value if isinstance(value, (list, tuple)) else [value]
    for part in values:
        for word in _re.split(r"[,，、;；\s/()（）]+", str(part or "").casefold()):
            if len(word) >= 2 and _re.search(r"[a-z\u4e00-\u9fff]", word):
                yield word


def _terms(*values):
    """完整输入优先，展开词降权。相同证据不随重复勾选而累加。"""
    weights = {}
    for value in values:
        for word in _tokens(value):
            direction = _DIRECTIONS.get(word, word)
            for term in _expand_terms({direction}):
                if term not in _GENERIC:
                    weights[term] = max(weights.get(term, 0), .80)
            for term in _CORE_TERMS.get(direction, ()):
                weights[term] = max(weights.get(term, 0), .96)
            if word not in _GENERIC:
                weights[word] = 1.0
    return weights


def _profile_terms(profile):
    followups = profile.get("followups") or {}
    goals = set(_tokens(profile.get("goals") or profile.get("goal")))
    return {
        "专业": _terms(profile.get("major")),
        "技能": _terms(profile.get("skills"), profile.get("other_skills"), profile.get("tools"),
                     profile.get("tech_directions"), *followups.values()),
        "兴趣": _terms(profile.get("interests") or profile.get("interest")),
        "目标": {term: 1.0 for goal in goals for term in _GOAL_TERMS.get(goal, [goal])
               if term not in _GENERIC},
    }


def _best_match(fields, terms):
    best = (0, "", "")
    for term, weight in terms.items():
        for label, text, importance in fields:
            if term not in text:
                continue
            if term.isascii() and not _re.search(r"(?<![a-z0-9])" + _re.escape(term) + r"(?![a-z0-9])", text):
                continue
            # 双字相似度仅在完整词已命中时微调，不能单独召回赛事。
            specificity = _overlap(_char_bigrams(term), _char_bigrams(text)) if label == "名称" else 0
            strength = weight * (importance + .08 * specificity)
            best = max(best, (strength, term, label))
    return best


_EXPLANATION_KINDS = (
    ("专业", "major", "专业匹配"),
    ("技能", "skill", "技能匹配"),
    ("兴趣", "interest", "兴趣匹配"),
    ("目标", "goal", "目标匹配"),
)
_EXPLANATION_BY_SOURCE = {key: (kind, label) for key, kind, label in _EXPLANATION_KINDS}

_PENDING_EDUCATION_LABELS = {"分组要求见详情", "设高职或专科组", "含专科或高职", "职业院校在校生"}


def _profile_items(value):
    if isinstance(value, (list, tuple)):
        return [str(item).strip() for item in value if item is not None and str(item).strip()]
    if isinstance(value, str):
        return [item.strip() for item in _re.split(r"[,，、;；\n]+", value) if item.strip()]
    return []


def _term_source(profile, key, term):
    """Find the value the user entered that produced a matched term."""
    if key == "专业":
        return str(profile.get("major") or "").strip() or term
    if key == "技能":
        values = []
        for field in ("skills", "other_skills", "tools", "tech_directions"):
            values.extend(_profile_items(profile.get(field)))
        for answers in (profile.get("followups") or {}).values():
            values.extend(_profile_items(answers))
        matched = list(dict.fromkeys(value for value in values if term in _terms(value)))
        return "、".join(matched) or "、".join(values[:4]) or term
    if key == "兴趣":
        values = _profile_items(profile.get("interests") or profile.get("interest"))
        matched = list(dict.fromkeys(value for value in values if term in _terms(value)))
        return "、".join(matched) or "、".join(values) or term
    if key == "目标":
        values = _profile_items(profile.get("goals") or profile.get("goal"))
        matched = list(dict.fromkeys(
            value for value in values
            if term == value or term in _GOAL_TERMS.get(value, [value]) or term in _terms(value)
        ))
        return "、".join(matched) or "、".join(values) or term
    return term


def _excerpt(text, term, radius=24):
    """A short excerpt around the matched word, never an invented quote."""
    text = _re.sub(r"\s+", " ", str(text or "")).strip()
    pos = text.find(term)
    if pos < 0:
        return ""
    start = max(0, pos - radius)
    end = min(len(text), pos + len(term) + radius)
    return ("…" if start else "") + text[start:end].strip() + ("…" if end < len(text) else "")


def _dimensions_from_reason(reason):
    """Read only the numeric scores the engine/LLM actually returned in match_reason."""
    text = str(reason or "")
    patterns = (
        ("major", "专业匹配", r"专业匹配度\s*[:：]\s*(\d{1,3})"),
        ("schedule", "年级/时间合适度", r"年级\s*[\/／、]?\s*时间\s*合适度\s*[:：]\s*(\d{1,3})"),
        ("interest", "兴趣/目标契合度", r"兴趣\s*[\/／、]?\s*目标\s*契合度\s*[:：]\s*(\d{1,3})"),
    )
    found = []
    for key, label, pattern in patterns:
        match = _re.search(pattern, text)
        if not match:
            continue
        value = int(match.group(1))
        if 0 <= value <= 100:
            found.append({"key": key, "label": label, "score": value})
    return found


def build_match_explanation(profile, entry, strengths=None, dimensions=None, workload_note=""):
    """Build the additive "why recommended" payload from real match fields.

    Local matches pass the scoring evidence they already computed. LLM matches
    only get the numeric sub-scores that were actually present in match_reason;
    no value is derived from the total match_score.
    """
    profile = profile or {}
    label = str(entry.get("education_label") or "").strip()
    level = str(profile.get("education_level") or "").strip()
    if not label:
        education = {
            "status": "pending",
            "value": "",
            "detail": "赛事资料里没有可识别的明确学历限制，请以本届通知确认学历与组别要求。",
        }
    elif label in _PENDING_EDUCATION_LABELS or not level:
        education = {
            "status": "pending",
            "value": label,
            "detail": (f"赛事资料只识别到「{label}」，需按本届对应组别通知确认；"
                       if label in _PENDING_EDUCATION_LABELS
                       else f"赛事要求为「{label}」，画像未填写在读层次，需先确认。"),
        }
    else:
        education = {
            "status": "clear",
            "value": label,
            "detail": f"赛事要求识别为「{label}」，已按画像中的在读层次「{level}」筛选；以本届对应组别通知为准。",
        }

    dims = dimensions if dimensions is not None else _dimensions_from_reason(entry.get("match_reason"))
    gaps = []
    if dims and all(item.get("key") in {"major", "skill", "interest", "goal"} for item in dims):
        if not any(item.get("key") == "skill" for item in dims):
            gaps.append("画像里暂时找不到与赛事直接对应的技能优势；可先按赛事作品类别提到的方向补基础，或检查技能是否漏填。")
    elif not strengths:
        gaps.append("这条结果只有简短文字理由，没有更多可逐项核对的画像依据。")
    if workload_note and "超出" in workload_note:
        gaps.append(workload_note + "。可调整每周投入，或换一项时间更合适的赛事。")
    return {
        "eligibility": education,
        "strengths": list(strengths or []),
        "gaps": gaps,
        "dimensions": dims or [],
    }


def _rank_entry(entry, terms, profile):
    requirements = str(entry.get("requirements") or "")
    if not eligible(requirements, profile):
        return None
    fields = [
        ("名称", str(entry.get("name") or "").casefold(), .92),
        ("别名", str(entry.get("alt_name") or "").casefold(), .88),
        ("全称", str(entry.get("full_name") or "").casefold(), .85),
        ("作品类别", str(entry.get("work_type") or "").casefold(), .81),
        ("赛道", str(entry.get("side_events") or "").casefold(), .73),
        ("参赛要求", requirements.casefold(), .67),
        ("赛制", str(entry.get("format") or "").casefold(), .55),
    ]
    hits = {key: _best_match(fields, words) for key, words in terms.items()}
    major, skill, interest = (hits[key][0] for key in ("专业", "技能", "兴趣"))
    # 最强方向决定基础相关性，多个维度同时有证据再加分。目标只能调序。
    strongest = max(major, .87 * skill, .76 * interest)
    if strongest < .48:
        return None
    # 例如“计算机 / 技术”与计算机专业重复时，同一词只拿一次维度加分。
    score = 35 + 32 * strongest
    credited = set()
    reasons = []
    strengths = []
    dimensions = []
    for key, points in (("专业", 12), ("技能", 11), ("兴趣", 6), ("目标", 4)):
        strength, term, label = hits[key]
        if not term:
            continue
        kind, display_label = _EXPLANATION_BY_SOURCE[key]
        dimensions.append({"key": kind, "label": display_label, "score": round(strength * 100)})
        source = _term_source(profile, key, term)
        basis_text = next((text for field_label, text, _ in fields if field_label == label), "")
        strengths.append({
            "kind": kind,
            "label": display_label,
            "profile_value": source,
            "field": label,
            "term": term,
            "excerpt": _excerpt(basis_text, term),
            "strength": round(strength * 100),
        })
        if term in credited:
            continue
        credited.add(term)
        score += points * strength
        reasons.append(f"{key}匹配，{label}含「{term}」")
    adjustment, note = workload(requirements + "。" + str(entry.get("format") or ""), profile.get("time_commitment"))
    if note:
        reasons.append(note)
    details = {"strengths": strengths, "dimensions": dimensions, "workload_note": note}
    return min(100, score + adjustment), "；".join(reasons), details


def _kb_entry_to_result(entry: dict, score: int, reason: str) -> dict:
    """将知识库条目转为匹配结果 dict（与 LLM 输出格式兼容）。"""
    name = entry.get("name", "")
    url = entry.get("url", "")

    # 描述：格式说明（截断到 300 字）+ 作品类型摘要
    fmt = str(entry.get("format", ""))
    wt = str(entry.get("work_type", ""))
    desc_base = fmt if len(fmt) > 20 else wt
    desc = desc_base[:300]

    # 推荐指数
    if score >= 88:
        rec_idx = 5
    elif score >= 80:
        rec_idx = 4
    elif score >= 70:
        rec_idx = 3
    else:
        rec_idx = 2

    # ── 从 KB JSON 提取真实数据（不再硬编码"未知"）──
    timing = entry.get("timing", "")
    kb_fee = entry.get("fee", "")
    kb_form = entry.get("form", "")
    kb_note = entry.get("note", "")

    # 参赛形式：个人/团队 + 人数/要求
    if kb_form:
        partic_type = "团队" if "团队" in str(kb_form) else "个人"
        reg_form = kb_form  # 保留完整形式描述（如"团队(3人)"）
    else:
        partic_type = "个人"
        reg_form = "个人"

    # 费用
    is_free_val = (str(kb_fee) == "免费" or kb_fee == "" or kb_fee is None)
    fee_amount_val = str(kb_fee) if kb_fee else "免费"

    return {
        "type": "competition",
        "name": name,
        "match_score": score,
        "match_reason": reason,
        "cat": "🏫 学校/教育部类",
        "benefits": "",
        "pitfalls": "",
        "recommend_index": rec_idx,
        "registration_form": reg_form,
        "registration_url": url,
        "official_url": url,
        "registration_deadline": "",
        "timing": timing,
        "registration": entry.get("registration"),
        "suitable_majors": "",
        "cross_school_allowed": True,
        "participation_type": partic_type,
        "is_free": is_free_val,
        "fee_amount": fee_amount_val,
        "notes": kb_note,
        "source_url": url,
        "source_type": "官方",
        "desc": desc,
        "deadline_reference": "",
        "focus": "",
        "_from_kb": True,
        "_kb_id": entry.get("id"),
        "requirements": entry.get("requirements", ""),
    }


def local_match_from_kb(profile: dict, top_n: int = 15, entries=None) -> list[dict]:
    """内置和已发布赛事共用规则。按原始分排序，返回时才取整。"""
    terms = _profile_terms(profile)
    if top_n <= 0 or not any(terms[key] for key in ("专业", "技能", "兴趣")):
        return []
    seen = set()
    scored = []
    for entry in (COMPETITION_FACTS.values() if entries is None else entries):
        key = entry.get("id") or entry.get("name")
        if not key or key in seen:
            continue
        seen.add(key)
        rank = _rank_entry(entry, terms, profile)
        if rank:
            score, reason, details = rank
            scored.append((score, entry, reason, details))
    scored.sort(key=lambda row: (-row[0], row[1].get("name", "")))
    items = []
    for score, entry, reason, details in scored[:top_n]:
        item = annotate(with_education(_kb_entry_to_result(entry, round(score), reason)))
        item["match_explanation"] = build_match_explanation(
            profile,
            item,
            strengths=details["strengths"],
            dimensions=details["dimensions"],
            workload_note=details["workload_note"],
        )
        items.append(item)
    return items


def get_kb_competition_list() -> str:
    """生成 84 项 A 类竞赛的紧凑列表文本，用于注入 LLM prompt。

    返回值按编号排列，格式为「序号. 竞赛名（别称）」。
    """
    seen_ids: set = set()
    lines: list[str] = []

    for key, entry in COMPETITION_FACTS.items():
        cid = entry.get("id")
        if cid in seen_ids:
            continue
        seen_ids.add(cid)

        name = entry.get("name", key)
        alt = entry.get("alt_name", "")
        timing = entry.get("timing", "")

        if alt:
            line = f"{cid}. {name}（{alt}）— {timing}"
        else:
            line = f"{cid}. {name} — {timing}"

        lines.append(line)

    # 按 id 排序
    lines.sort(key=lambda x: int(x.split(".")[0]) if x.split(".")[0].isdigit() else 999)

    return "\n".join(lines)
