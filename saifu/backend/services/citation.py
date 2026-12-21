"""
引用核验 —— 用 difflib / 子串校验，检查 LLM 结论是否真能在来源文本里找到。

原问题：
  赛赋原来的「复核」是再问一次 LLM「你有没有毛病」——等于考生自己改自己的卷子，
  编造的截止日期、报名费不会被打回。

这里提供不依赖 LLM 的机械核验：把关键事实（截止日期、报名费）拿去来源里
做子串 + 模糊匹配，匹配不上就标注「未在来源中核实，建议到官网确认」。
"""
import re
from difflib import SequenceMatcher

_IGNORED = ("未知", "未找到", "待公布", "待查", "待确认", "无", "", "None", "null")


def normalize_text(s) -> str:
    s = str(s or "")
    s = re.sub(r"\s+", "", s)
    s = s.replace("：", ":").replace("，", ",")
    return s


def verify_claim(claim, source_text, threshold: float = 0.6) -> tuple[bool, float]:
    """判断 claim 是否能从 source_text 中找到依据。

    返回 (是否命中, 相似度 0~1)。优先子串命中（相似度 1.0），否则滑窗模糊匹配。
    """
    if not claim or not source_text:
        return False, 0.0
    c = normalize_text(claim)
    s = normalize_text(source_text)
    if not c or not s:
        return False, 0.0

    # 1) 精确子串
    if c in s:
        return True, 1.0

    # 2) 短串滑窗模糊匹配
    if len(c) <= len(s):
        best = 0.0
        for i in range(0, len(s) - len(c) + 1):
            window = s[i:i + len(c)]
            r = SequenceMatcher(None, c, window).ratio()
            if r > best:
                best = r
                if best >= 0.95:
                    break
        return best >= threshold, best

    # 3) 长串（claim 比来源还长）：整体相似度兜底
    best = SequenceMatcher(None, c, s).ratio()
    return best >= threshold, best


def verify_competition_claims(competitions, search_results, threshold: float = 0.6):
    """对每条竞赛的 registration_deadline / fee_amount 做来源核验，回写标注字段。

    不改动原始字段值，只新增：
      _claim_checks:   逐字段的核验明细
      _claim_warning:  未能核实的事实列表（供前端提示）
    """
    sources = [f"{r.get('title', '')} {r.get('content', '')}" for r in search_results or []]

    for comp in competitions:
        name = comp.get("name")
        source_text = " ".join(text for text in sources if name and name in text)
        checks = []
        unverified = []

        for field in ("registration_deadline", "fee_amount"):
            value = str(comp.get(field, "") or "").strip()
            if not value or value in _IGNORED:
                continue
            if field == "registration_deadline":
                ok = any(name and name in text and value in text and "报名" in text for text in sources)
                score = float(ok)
            else:
                ok, score = verify_claim(value, source_text, threshold)
            checks.append({
                "field": field,
                "value": value,
                "verified": ok,
                "score": round(score, 2),
            })
            if not ok:
                unverified.append(f"{field}={value}")

        comp["_claim_checks"] = checks
        if unverified:
            comp["_claim_warning"] = "；".join(unverified) + " 未在来源中核实，建议到官网确认"

    return competitions
