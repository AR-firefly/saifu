"""
赛赋(SaiFu) FastAPI 应用入口 — 提供 Web API。
采用提交+轮询模式处理长时匹配任务，避免 Cloudflare Tunnel 断连。
"""
from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel
import os
import asyncio
import uuid
import time
import hmac
import hashlib
import logging
import secrets
from datetime import datetime

from match.engine import match_competitions, generate_personal_summary
from config import LLM_API_KEY, SAIFU_ENABLED, ADMIN_HASH, ADMIN_SESSION_SECRET
from services.knowledge_base import COMPETITION_FACTS
from services.research import run_research
from services.ai_client import ServerAPIExhausted
from services.budget import get_budget_status, is_bankrupt, call_ctx_type, call_ctx_admin, get_analytics
from services.ics_export import competitions_to_events, build_ics
from services.registration import GROUPS, annotate
from services.eligibility import with_education
from services.planning import PlanGenerationError, generate_plan, get_competition
from services import account_plans as plan_storage, custom_competitions, match_history, messages
from services.schemas import ImportResearchInput, PlanInput, ProfileInput, TargetResearchInput
from storage import get_storage

app = FastAPI(title="赛赋 SaiFu - 智能竞赛匹配平台", version="1.0.0")

# ── CORS 中间件 ──
FRONTEND_URL = os.environ.get("FRONTEND_URL", "*")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[FRONTEND_URL] if FRONTEND_URL != "*" else ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── 维护模式守卫 ──
async def _require_public_or_admin(request: Request):
    """如果 SAIFU_ENABLED=false，仅允许带有效管理员 token 的请求通过。"""
    if SAIFU_ENABLED:
        return
    if not _is_admin_request(request):
        raise HTTPException(status_code=503, detail="网站维护中，仅管理员可访问")

# ── 任务存储（SQLite 持久化，替代原先的内存 dict）──
# 原实现 tasks/free_usage_by_client/admin_login_attempts 都在内存里，
# Render 免费层 15 分钟休眠重启后全部丢失。现在落在 data/saifu.db。
_storage = get_storage()

# ── 并发控制（最多同时处理 5 个匹配/调研任务）──
match_semaphore = asyncio.Semaphore(5)

ADMIN_TOKEN_TTL_SECONDS = int(os.environ.get("ADMIN_TOKEN_TTL_SECONDS", "86400"))
ADMIN_COOKIE_NAME = "saifu_admin_token"
FREE_QUOTA_ENABLED = os.getenv("SAIFU_FREE_QUOTA_ENABLED", "false").strip().lower() in {"1", "true", "yes", "on"}
FREE_LIMIT_PER_CLIENT = int(os.environ.get("SAIFU_FREE_LIMIT_PER_CLIENT", "3"))
ADMIN_LOGIN_MAX_ATTEMPTS = int(os.environ.get("ADMIN_LOGIN_MAX_ATTEMPTS", "5"))
ADMIN_LOGIN_WINDOW_SECONDS = int(os.environ.get("ADMIN_LOGIN_WINDOW_SECONDS", "600"))


def _make_admin_token() -> tuple[str, int]:
    """生成短期管理员 token，避免把固定管理员 hash 暴露给前端。"""
    expires_at = int(time.time()) + ADMIN_TOKEN_TTL_SECONDS
    payload = f"{expires_at}.{secrets.token_urlsafe(18)}"
    sig = hmac.new(
        ADMIN_SESSION_SECRET.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"{payload}.{sig}", expires_at


def _verify_admin_token(token: str | None) -> bool:
    if not token:
        return False
    try:
        expires_raw, nonce, sig = token.split(".", 2)
        expires_at = int(expires_raw)
    except (ValueError, TypeError):
        return False
    if expires_at < int(time.time()):
        return False
    payload = f"{expires_raw}.{nonce}"
    expected = hmac.new(
        ADMIN_SESSION_SECRET.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(sig, expected)


def _admin_token_from_request(request: Request) -> str | None:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth.split(" ", 1)[1].strip()
    return request.cookies.get(ADMIN_COOKIE_NAME)


def _is_admin_request(request: Request) -> bool:
    return _verify_admin_token(_admin_token_from_request(request))


def _client_usage_key(request: Request) -> str:
    forwarded_for = request.headers.get("x-forwarded-for", "")
    if forwarded_for:
        return forwarded_for.split(",", 1)[0].strip()
    return request.client.host if request.client else "unknown"


def _has_user_llm_key(payload: dict | None) -> bool:
    return bool((payload or {}).get("user_api_key"))


def _require_server_key_quota(request: Request, payload: dict | None):
    """启用免费次数限制时，按客户端地址统计使用服务端 Key 的请求。"""
    if not FREE_QUOTA_ENABLED or _is_admin_request(request) or _has_user_llm_key(payload):
        return
    key = _client_usage_key(request)
    allowed, _used = _storage.increment_quota(key, FREE_LIMIT_PER_CLIENT)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="免费次数已用完，请在页面右上角设置自己的 API Key 后继续使用",
        )


def _check_admin_login_limit(request: Request):
    key = _client_usage_key(request)
    allowed, retry_after = _storage.check_login_attempt(key, ADMIN_LOGIN_MAX_ATTEMPTS, ADMIN_LOGIN_WINDOW_SECONDS)
    if not allowed:
        raise HTTPException(status_code=429, detail=f"管理员登录尝试过多，请 {retry_after} 秒后再试")


def _record_admin_login_failure(request: Request):
    _storage.record_login_failure(_client_usage_key(request), ADMIN_LOGIN_WINDOW_SECONDS)


def _clear_admin_login_failures(request: Request):
    _storage.clear_login_failures(_client_usage_key(request))


def _get_queue_position(task_id: str) -> int:
    """计算某任务前面还有几个排队的。"""
    return _storage.get_queue_position(task_id)


class AdminLoginInput(BaseModel):
    """管理员登录请求体。密码只在 HTTPS 请求中传输，不再写进前端代码。"""
    password: str = ""


@app.get("/api/health")
async def health():
    """健康检查端点。"""
    budget = get_budget_status()
    return {
        "status": "ok",
        "llm_configured": bool(LLM_API_KEY),
        "public_enabled": SAIFU_ENABLED,
        "budget": budget,
    }


@app.get("/api/budget")
async def budget_status():
    """查询服务端 API 预算状态。"""
    return get_budget_status()


@app.post("/api/admin/login")
async def admin_login(body: AdminLoginInput, request: Request):
    """管理员登录：校验密码后签发短期 token。"""
    _check_admin_login_limit(request)
    password_hash = hashlib.sha256((body.password or "").encode("utf-8")).hexdigest()
    if not hmac.compare_digest(password_hash, ADMIN_HASH):
        _record_admin_login_failure(request)
        raise HTTPException(status_code=403, detail="管理员密码错误")
    _clear_admin_login_failures(request)

    token, expires_at = _make_admin_token()
    resp = JSONResponse({
        "success": True,
        "token": token,
        "expires_at": expires_at,
    })
    resp.set_cookie(
        key=ADMIN_COOKIE_NAME,
        value=token,
        max_age=ADMIN_TOKEN_TTL_SECONDS,
        httponly=True,
        secure=True,
        samesite="none",
    )
    return resp


@app.post("/api/admin/logout")
async def admin_logout():
    """清除管理员 cookie。前端也会清掉 localStorage token。"""
    resp = JSONResponse({"success": True})
    resp.delete_cookie(key=ADMIN_COOKIE_NAME)
    return resp


@app.get("/api/admin/session")
async def admin_session(request: Request):
    """检查当前管理员 token 是否有效。"""
    return {"success": True, "admin": _is_admin_request(request)}


@app.get("/api/admin/analytics")
async def admin_analytics(request: Request):
    """管理员专用：查看完整使用分析数据。

    需要携带管理员登录后签发的 bearer token 或 cookie。
    返回：总调用次数/费用、按类型/角色/天分类统计、最近调用记录。
    """
    if not _is_admin_request(request):
        raise HTTPException(status_code=403, detail="仅管理员可访问")
    return get_analytics()


@app.get("/admin")
async def admin_dashboard():
    """管理员数据看板页面（由 Render 后端直接托管，绕过 Vercel 部署限速）。"""
    import os as _os
    html_path = _os.path.join(_os.path.dirname(__file__), "admin.html")
    if _os.path.exists(html_path):
        with open(html_path, "r", encoding="utf-8") as f:
            return HTMLResponse(content=f.read())
    return HTMLResponse(content="<h1>admin.html 未找到</h1>", status_code=404)


@app.get("/api/competitions")
async def list_competitions():
    """返回84项A类竞赛知识库。"""
    # 去重（同一竞赛可能有多个别称）
    seen_ids = set()
    items = []
    for name, info in COMPETITION_FACTS.items():
        cid = info.get("id")
        if cid in seen_ids:
            continue
        seen_ids.add(cid)
        items.append({
            "id": cid,
            "name": info.get("name", name),
            "alt_name": info.get("alt_name", ""),
            "url": info.get("url", ""),
            "form": info.get("form", ""),
            "timing": info.get("timing", ""),
            "fee": info.get("fee", ""),
            "format": info.get("format", ""),
            "requirements": info.get("requirements", ""),
        })
    # 按 id 排序
    items.sort(key=lambda x: x.get("id") or 999)
    return {
        "success": True,
        "count": len(items),
        "competitions": [annotate(with_education(row)) for row in items],
    }


@app.post("/api/match")
async def start_match(profile: ProfileInput, request: Request):
    """提交匹配任务 — 立即返回 task_id，后台异步处理。

    前端用 task_id 轮询 GET /api/match/{task_id} 获取结果。
    """
    await _require_public_or_admin(request)
    profile_dict = profile.model_dump()
    _require_server_key_quota(request, profile_dict)

    task_id = str(uuid.uuid4())[:8]
    _storage.save_task(task_id, status="queued")

    # 判断是否管理员 & 设置调用上下文（自动传递到后台任务）
    is_admin = _is_admin_request(request)
    call_ctx_admin.set(is_admin)
    call_ctx_type.set("match")

    # 启动后台任务
    asyncio.create_task(_run_match(task_id, profile_dict, is_admin=is_admin))

    return {
        "success": True,
        "task_id": task_id,
        "message": "匹配任务已提交，请轮询获取结果",
    }


@app.get("/api/match/{task_id}")
async def get_match_result(task_id: str):
    """查询匹配任务状态和结果。

    status="queued": 排队等待中
    status="processing": 还在处理中
    status="done": 已完成，result 字段包含匹配结果
    status="error": 出错，error 字段包含错误信息
    """
    task = _storage.get_task(task_id)
    if not task:
        return {"success": False, "error": "任务不存在或已过期", "status": "not_found"}

    return {
        "success": True,
        "task_id": task_id,
        "status": task["status"],
        "queue_position": _get_queue_position(task_id) if task["status"] == "queued" else 0,
        "result": task["result"],
        "error": task["error"],
    }


async def _history_call(operation, *args):
    try:
        return await asyncio.to_thread(operation, *args)
    except Exception as exc:
        logging.getLogger(__name__).warning("Match history storage unavailable (%s)", type(exc).__name__)
        raise HTTPException(503, "匹配记录暂时无法访问，请稍后重试") from exc


@app.post("/api/matches")
async def create_saved_match(profile: ProfileInput, request: Request):
    await _require_public_or_admin(request)
    owner = await match_history.match_owner(request)
    data = profile.model_dump()
    _require_server_key_quota(request, data)
    task_id = str(uuid.uuid4())
    record = match_history.new_record(task_id, data)
    await _history_call(match_history.save, owner, record)
    asyncio.create_task(_run_match(task_id, data, is_admin=_is_admin_request(request), history=(owner, record)))
    return {"success": True, "task_id": task_id}


@app.get("/api/matches")
async def saved_matches(request: Request):
    owner = await match_history.match_owner(request)
    return {"success": True, "records": await _history_call(match_history.list_records, owner)}


@app.get("/api/matches/{task_id}")
async def saved_match(task_id: uuid.UUID, request: Request):
    owner = await match_history.match_owner(request)
    record = await _history_call(match_history.get, owner, str(task_id))
    if record is None:
        raise HTTPException(404, "没有找到这次匹配记录")
    return {"success": True, **record}


@app.get("/api/matches/{task_id}/stream")
async def saved_match_stream(task_id: uuid.UUID, request: Request):
    import json
    owner = await match_history.match_owner(request)
    async def events():
        previous = None
        for _ in range(300):
            record = await _history_call(match_history.get, owner, str(task_id))
            data = record or {"status": "not_found"}
            if data != previous:
                yield "data: " + json.dumps(data, ensure_ascii=False) + "\n\n"
                previous = data
            if data["status"] not in ("queued", "processing"):
                return
            await asyncio.sleep(2)
    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


async def _run_match(task_id: str, profile_dict: dict, is_admin: bool = False, history=None):
    """后台执行匹配任务。"""
    import logging
    # 提取用户 LLM 配置（如有），用后即弃不落盘
    user_api_key = profile_dict.pop("user_api_key", None) or None
    user_api_base = profile_dict.pop("user_api_base_url", None) or None
    user_api_model = profile_dict.pop("user_api_model", None) or None

    # 构建用户 LLM 配置（有 key 才构建，否则传 None 走服务器 Key）
    user_llm = None
    if user_api_key:
        user_llm = {"api_key": user_api_key}
        if user_api_base:
            user_llm["base_url"] = user_api_base
        if user_api_model:
            user_llm["model"] = user_api_model

    # 确保调用上下文（端点已设置，这里做兜底）
    call_ctx_admin.set(is_admin)

    def report(stage, message, sources=None):
        owner, record = history
        record['status'] = 'processing'
        record['progress'].append({"stage": stage, "message": message, "sources": sources or [], "at": time.time()})
        try:
            match_history.save(owner, record)
        except Exception as exc:
            logging.getLogger(__name__).warning("Match progress could not be saved (%s)", type(exc).__name__)

    async def finish(status, result=None, error=None):
        if history:
            owner, record = history
            count = sum(len(result.get(key, [])) for key in GROUPS) if result else 0
            record.update(status=status, result=result, error=error, count=count)
            try:
                await _history_call(match_history.save, owner, record)
            except HTTPException:
                logging.getLogger(__name__).error("Match %s final status could not be saved", task_id)
        elif status == 'done':
            _storage.set_result(task_id, result)
        else:
            _storage.set_error(task_id, error)

    try:
        # 排队：获取并发槽位
        async with match_semaphore:
            if history:
                await asyncio.to_thread(report, 'profile', '开始读取画像和竞赛知识库')
            else:
                _storage.update_status(task_id, "processing")
            # 在线程池中运行同步匹配函数，避免阻塞事件循环
            call_ctx_type.set("match")
            if history:
                result = await asyncio.to_thread(match_competitions, profile_dict, api_key=user_llm, on_progress=report)
            else:
                result = await asyncio.to_thread(match_competitions, profile_dict, api_key=user_llm)
        # 生成个性化总结（备赛建议 + 风险提示 + 总体评估）
        try:
            if history:
                await asyncio.to_thread(report, 'summary', '推荐名单已整理，正在生成备赛建议')
            call_ctx_type.set("personal_summary")
            top_matches = [row for key in GROUPS for row in result.get(key, [])][:5]
            summary_data = await asyncio.to_thread(
                generate_personal_summary, profile_dict, top_matches, api_key=user_llm
            )
            result["advice"] = summary_data.get("advice", {})
            result["risks"] = summary_data.get("risks", [])
            result["summary"] = summary_data.get("summary", "")
            # 校验：LLM 可能返回空字段，用模板补全
            if not result["advice"].get("time_plan") and not result["advice"].get("skill_improvement") and not result["advice"].get("team_strategy"):
                top_names = [m.get("name", "目标竞赛") for m in top_matches[:3] if m.get("name")]
                result["advice"] = {
                    "time_plan": f"建议优先关注 {'、'.join(top_names) if top_names else '匹配到的竞赛'}，提前规划备赛节奏。",
                    "skill_improvement": "结合你的专业基础，针对竞赛要求补强相关技能。",
                    "team_strategy": "寻找优势互补的队友，通过学校竞赛群或实验室招募。",
                }
            if not result.get("risks") or len(result.get("risks", [])) == 0:
                result["risks"] = [
                    {"type": "时间管理", "detail": "备赛需持续投入，可能与课业冲突", "solution": "制定周计划，拆解为每日小目标"},
                ]
            if not result.get("summary") or len(str(result.get("summary", "")).strip()) < 10:
                total_open = sum(len(result.get(key, [])) for key in GROUPS[:-1])
                total_closed = len(result.get("closed", []))
                top_name = top_matches[0].get("name", "匹配到的竞赛") if top_matches else "匹配到的竞赛"
                result["summary"] = f"系统为你匹配到 {total_open} 个推荐候选，报名状态请查看卡片" + (f"和 {total_closed} 个可提前规划的竞赛" if total_closed else "") + f"。建议优先关注 {top_name}，结合你的专业和时间安排重点准备。"
        except Exception as e:
            logging.warning(f"生成个人总结失败，使用模板兜底: {e}")
            # 模板兜底：即使 LLM 失败，也保证用户能看到总结
            open_list = [row for key in GROUPS[:-1] for row in result.get(key, [])]
            closed_list = result.get("closed", [])
            top3 = [m.get("name", "") for m in (open_list[:3]) if m.get("name")]
            names_str = "、".join(top3) if top3 else "匹配到的竞赛"
            result["advice"] = {
                "time_plan": f"建议优先关注 {names_str}，根据报名截止时间倒推备赛节奏，提前 1-3 个月开始准备。",
                "skill_improvement": f"针对 {names_str} 的要求，建议结合你的专业和技能基础，提前补强竞赛所需的特定技能。",
                "team_strategy": "建议寻找 2-3 名优势互补的队友（如技术+设计+答辩），通过学校竞赛群或实验室招募。",
            }
            result["risks"] = [
                {"type": "时间管理", "detail": "备赛需要持续投入时间，与课业可能冲突", "solution": "制定周计划，将备赛任务拆解为每天 1-2 小时的小目标"},
                {"type": "信息不对称", "detail": "竞赛规则和评审标准可能更新", "solution": "定期查看官网通知，加入竞赛交流群获取最新动态"},
            ]
            total_open = len(open_list)
            total_closed = len(closed_list)
            result["summary"] = f"系统为你匹配到 {total_open} 个推荐候选，报名状态请查看卡片" + (f"和 {total_closed} 个可提前规划的竞赛" if total_closed else "") + f"。建议优先关注 {names_str}，结合你的专业背景和时间安排，选择匹配度最高的 2-3 个竞赛重点准备。"
        await finish('done', result=result)
    except ServerAPIExhausted as e:
        await finish('error', error=str(e))
    except Exception as e:
        if history:
            logging.getLogger(__name__).exception("Saved match %s failed", task_id)
        await finish('error', error="匹配服务暂时不可用，请稍后重试" if history else str(e) or "匹配服务暂时不可用")


# ── 定期清理过期任务 ──
# ── 导入调研 API ──
@app.post("/api/import-and-research")
async def start_import_research(body: ImportResearchInput, request: Request):
    """导入用户报告 + 发起调研 — 立即返回 task_id，后台异步处理。

    前端用 task_id 轮询 GET /api/import-and-research/{task_id} 获取调研结果。
    """
    await _require_public_or_admin(request)
    user_data = body.user_data
    _require_server_key_quota(request, user_data)

    task_id = "research_" + str(uuid.uuid4())[:8]
    _storage.save_task(task_id, status="queued")

    # 设置调用上下文
    is_admin = _is_admin_request(request)
    call_ctx_admin.set(is_admin)
    call_ctx_type.set("import_research")

    # 启动后台调研任务
    asyncio.create_task(_run_import_research(task_id, user_data, is_admin=is_admin))

    return {
        "success": True,
        "task_id": task_id,
        "message": "调研任务已提交，请轮询获取结果",
    }


@app.get("/api/import-and-research/{task_id}")
async def get_research_result(task_id: str):
    """查询调研任务状态和结果。

    status="processing": 还在分析中
    status="done": 已完成，result 字段包含调研结果
    status="error": 出错，error 字段包含错误信息
    """
    task = _storage.get_task(task_id)
    if not task:
        return {"success": False, "error": "任务不存在或已过期", "status": "not_found"}

    return {
        "success": True,
        "task_id": task_id,
        "status": task["status"],
        "queue_position": _get_queue_position(task_id) if task.get("status") == "queued" else 0,
        "result": task["result"],
        "error": task["error"],
    }


async def _run_import_research(task_id: str, user_data: dict, is_admin: bool = False):
    """后台执行导入调研任务：保存用户数据 + 调用 AI 调研。"""
    import json
    import os
    from datetime import date

    # 提取用户 LLM 配置（如有），用后即弃，不落盘
    user_api_key = user_data.pop("user_api_key", None) or None
    user_api_base = user_data.pop("user_api_base_url", None) or None
    user_api_model = user_data.pop("user_api_model", None) or None

    user_llm = None
    if user_api_key:
        user_llm = {"api_key": user_api_key}
        if user_api_base:
            user_llm["base_url"] = user_api_base
        if user_api_model:
            user_llm["model"] = user_api_model

    # 确保调用上下文
    call_ctx_admin.set(is_admin)
    call_ctx_type.set("import_research")

    try:
        # 1. 保存用户数据到本地 JSON（不含 api_key）
        name = user_data.get("name", "未知用户")
        safe_name = name.replace("/", "_").replace("\\", "_").replace(" ", "_")
        today_str = date.today().isoformat()
        users_dir = os.path.join(os.path.dirname(__file__), "data", "users")
        os.makedirs(users_dir, exist_ok=True)

        user_filename = f"{safe_name}_{today_str}.json"
        user_path = os.path.join(users_dir, user_filename)
        with open(user_path, "w", encoding="utf-8") as f:
            json.dump(user_data, f, ensure_ascii=False, indent=2)

        # 2. 排队获取并发槽位，然后调用 AI 调研
        async with match_semaphore:
            _storage.update_status(task_id, "processing")
            research_result = await asyncio.to_thread(run_research, user_data, api_key=user_llm)

        # 3. 保存调研结果到本地 JSON
        research_filename = f"{safe_name}_{today_str}_research.json"
        research_path = os.path.join(users_dir, research_filename)
        with open(research_path, "w", encoding="utf-8") as f:
            json.dump(research_result, f, ensure_ascii=False, indent=2)

        # 4. 构建返回结果
        _storage.set_result(task_id, {
            "success": True,
            "user_name": name,
            "user_school": user_data.get("school", ""),
            "user_file": user_filename,
            "research_file": research_filename,
            "recommendations": research_result.get("recommendations", []),
            "advice": research_result.get("advice", {}),
            "risks": research_result.get("risks", []),
            "summary": research_result.get("summary", ""),
        })
    except ServerAPIExhausted as e:
        _storage.set_error(task_id, str(e))
    except Exception as e:
        _storage.set_error(task_id, str(e) or "调研服务暂时不可用")


# ── 定向调研 API（知道比赛名称 → 深度分析）──
@app.post("/api/target-research")
async def start_target_research(body: TargetResearchInput, request: Request):
    """提交定向调研任务 — 立即返回 task_id，后台异步处理。

    用户知道比赛名称，填写简化画像后，AI 查找该比赛详情并生成个性化备赛规划。
    """
    await _require_public_or_admin(request)
    profile_dict = body.model_dump()
    _require_server_key_quota(request, profile_dict)

    task_id = "target_" + str(uuid.uuid4())[:8]
    _storage.save_task(task_id, status="queued")

    # 设置调用上下文
    is_admin = _is_admin_request(request)
    call_ctx_admin.set(is_admin)
    call_ctx_type.set("target_research")

    # 启动后台任务
    asyncio.create_task(_run_target_research(task_id, profile_dict, is_admin=is_admin))

    return {
        "success": True,
        "task_id": task_id,
        "message": "定向调研任务已提交，请轮询获取结果",
    }


@app.get("/api/target-research/{task_id}")
async def get_target_research_result(task_id: str):
    """查询定向调研任务状态和结果。"""
    task = _storage.get_task(task_id)
    if not task:
        return {"success": False, "error": "任务不存在或已过期", "status": "not_found"}

    return {
        "success": True,
        "task_id": task_id,
        "status": task["status"],
        "queue_position": _get_queue_position(task_id) if task.get("status") == "queued" else 0,
        "result": task["result"],
        "error": task["error"],
    }


async def _run_target_research(task_id: str, profile_dict: dict, is_admin: bool = False):
    """后台执行定向调研任务。"""
    from services.research import run_targeted_research
    import logging

    # 提取用户 LLM 配置（如有）
    user_api_key = profile_dict.pop("user_api_key", None) or None
    user_api_base = profile_dict.pop("user_api_base_url", None) or None
    user_api_model = profile_dict.pop("user_api_model", None) or None

    user_llm = None
    if user_api_key:
        user_llm = {"api_key": user_api_key}
        if user_api_base:
            user_llm["base_url"] = user_api_base
        if user_api_model:
            user_llm["model"] = user_api_model

    # 确保调用上下文
    call_ctx_admin.set(is_admin)
    call_ctx_type.set("target_research")

    try:
        async with match_semaphore:
            _storage.update_status(task_id, "processing")
            result = await asyncio.to_thread(run_targeted_research, profile_dict, api_key=user_llm)
        _storage.set_result(task_id, {
            "success": True,
            "user_name": profile_dict.get("alias", "") or profile_dict.get("school", ""),
            "recommendations": result.get("recommendations", []),
            "advice": result.get("advice", {}),
            "risks": result.get("risks", []),
            "summary": result.get("summary", ""),
        })
    except ServerAPIExhausted as e:
        _storage.set_error(task_id, str(e))
    except Exception as e:
        logging.exception("定向调研失败")
        _storage.set_error(task_id, str(e) or "定向调研服务暂时不可用")


async def _cleanup_old_tasks():
    """每 5 分钟清理超过 30 分钟的任务（现在直接删 SQLite 里的旧任务）。"""
    from datetime import timedelta
    while True:
        await asyncio.sleep(300)
        before = (datetime.now() - timedelta(minutes=30)).isoformat()
        _storage.delete_old_tasks(before)


class IcsExportInput(BaseModel):
    """日历导出请求体：直接传前端已拿到的匹配结果。"""
    competitions: list = []
    remind_days: int = 7


@app.post("/api/plan")
async def create_plan(body: PlanInput, request: Request):
    """按 competitionId 生成竞赛规划（正式模式调用 DeepSeek，演示模式用本地素材）。"""
    await _require_public_or_admin(request)
    competition_id = str(body.competitionId)
    if competition_id.startswith("custom-"):
        owner = await _competition_owner(request)
        competition = await _custom_call(custom_competitions.get, owner, competition_id)
    elif competition_id.startswith("public-"):
        competition = await _custom_call(custom_competitions.get, "public", competition_id)
    else:
        competition = get_competition(competition_id)
    if not competition:
        raise HTTPException(status_code=404, detail="竞赛不存在")

    call_ctx_type.set("plan")
    call_ctx_admin.set(_is_admin_request(request))
    try:
        profile = body.model_dump(exclude={"competitionId"})
        plan = await asyncio.to_thread(generate_plan, competition, profile=profile)
    except PlanGenerationError as exc:
        raise HTTPException(status_code=502, detail=str(exc) or "规划生成失败，请稍后重试")
    return {
        "success": True,
        "plan": {
            "competitionId": competition.get("id"),
            "name": competition.get("name", ""),
            **plan,
        },
    }


class SavedPlan(BaseModel):
    name: str
    process: list[str]
    timePlan: str
    learning: list[str]
    experience: str
    weeklyPlan: list[dict] = []
    weeklyBudget: float | None = None
    weeklyBudgetNote: str = ""
    startDate: str = ""
    updatedAt: str = ""
    flow: dict | None = None
    learningPath: list[dict] = []
    experienceTips: list[dict] = []
    timeFit: dict | None = None
    source: str = "api"
    owner: str | None = None


async def _plan_collection(request):
    if not request.headers.get("authorization"):
        raise HTTPException(401, "请先登录")
    return await match_history.match_owner(request)


@app.get("/api/plans")
async def account_plans(request: Request):
    collection = await _plan_collection(request)
    items = await _custom_call(plan_storage.list_records, collection, unavailable="规划读取失败，请重试")
    return {"success": True, "items": items}


@app.put("/api/plans/{plan_id}")
async def save_account_plan(plan_id: str, body: SavedPlan, request: Request, only_if_missing: bool = False):
    collection = await _plan_collection(request)
    record = {**body.model_dump(), "id": plan_id, "source": "api", "created_at": time.time()}
    await _custom_call(plan_storage.save, collection, record, only_if_missing, unavailable="规划保存失败，请重试")
    return {"success": True, "plan": record}


@app.delete("/api/plans/{plan_id}")
async def delete_account_plan(plan_id: str, request: Request):
    collection = await _plan_collection(request)
    await _custom_call(plan_storage.delete, collection, plan_id, unavailable="规划删除失败，请重试")
    return {"success": True}


async def _competition_owner(request):
    if not request.headers.get("authorization"):
        raise HTTPException(401, "请先登录后再管理自定义竞赛")
    return await match_history.match_owner(request)


async def _custom_call(operation, *args, unavailable="自定义竞赛暂时无法保存或读取，请稍后重试"):
    try:
        return await asyncio.to_thread(operation, *args)
    except Exception as exc:
        logging.getLogger(__name__).warning("Competition or message storage unavailable (%s)", type(exc).__name__)
        raise HTTPException(503, unavailable) from exc


@app.get("/api/custom-competitions")
async def private_competitions(request: Request, summary: bool = False):
    owner = await _competition_owner(request)
    items = await _custom_call(custom_competitions.list_records, owner)
    items = [with_education(row) for row in items]
    if summary:
        keys = ('id', 'name', 'status', 'public_id', 'education_label')
        items = [{key: item[key] for key in keys if key in item} for item in items]
    return {"success": True, "items": items}


@app.post("/api/custom-competitions")
async def submit_custom_competition(body: custom_competitions.CompetitionInput, request: Request):
    await _require_public_or_admin(request)
    owner = await _competition_owner(request)
    if body.destination == "review" and not body.url:
        raise HTTPException(422, "提交管理员审核时，请填写赛事公开链接")
    record = await _custom_call(custom_competitions.save, owner, body)
    return {"success": True, "item": with_education(record)}


@app.get("/api/admin/competition-submissions")
async def competition_submissions(request: Request):
    if not _is_admin_request(request):
        raise HTTPException(401, "请先登录管理面板")
    items = await _custom_call(custom_competitions.list_records, "pending")
    return {"success": True, "items": [item for item in items if item['status'] == 'pending']}


@app.post("/api/admin/competition-submissions/{submission_id}/publish")
async def publish_competition(submission_id: str, body: custom_competitions.Publication, request: Request):
    if not _is_admin_request(request):
        raise HTTPException(401, "请先登录管理面板")
    published = await _custom_call(custom_competitions.publish, submission_id, body)
    if published is None:
        raise HTTPException(409, "该反馈不存在或已经发布，请刷新后查看")
    return {"success": True, "item": with_education(published)}


@app.post("/api/admin/competition-duplicates")
async def competition_duplicates(body: custom_competitions.DuplicateQuery, request: Request):
    if not _is_admin_request(request):
        raise HTTPException(401, "请先登录管理面板")
    items = await _custom_call(custom_competitions.find_duplicates, body, unavailable="暂时无法检查重复竞赛")
    return {"success": True, "items": items}


@app.post("/api/admin/competition-submissions/{submission_id}/reject")
async def reject_competition(submission_id: str, body: custom_competitions.RejectionInput, request: Request):
    if not _is_admin_request(request):
        raise HTTPException(401, "请先登录管理面板")
    if not await _custom_call(custom_competitions.reject, submission_id, body.reason):
        raise HTTPException(409, "该反馈已处理或撤回，请刷新后查看")
    return {"success": True}


@app.delete("/api/custom-competitions/{competition_id}")
async def delete_private_competition(competition_id: str, request: Request):
    owner = await _competition_owner(request)
    deleted = await _custom_call(custom_competitions.delete_private, owner, competition_id)
    if deleted is None:
        raise HTTPException(404, "没有找到该私有竞赛")
    if not deleted:
        raise HTTPException(409, "赛事状态已更新，请刷新后再删除")
    return {"success": True}


@app.get("/api/custom-competitions/{competition_id}")
async def get_private_competition(competition_id: str, request: Request):
    owner = await _competition_owner(request)
    item = await _custom_call(custom_competitions.get, owner, competition_id)
    if item is None:
        raise HTTPException(404, "没有找到该私有竞赛")
    return {"success": True, "item": with_education(item)}


@app.put("/api/custom-competitions/{competition_id}")
async def update_private_competition_details(competition_id: str, body: custom_competitions.CompetitionDetails, request: Request):
    owner = await _competition_owner(request)
    updated = await _custom_call(custom_competitions.update_private, owner, competition_id, body)
    if updated is None:
        raise HTTPException(404, "没有找到该私有竞赛")
    if updated is False:
        raise HTTPException(409, "赛事状态已更新，请刷新后再次编辑")
    return {"success": True, "item": with_education(updated)}


@app.get("/api/public-custom-competitions")
async def published_competitions():
    return {"success": True, "items": [with_education(row) for row in await _custom_call(custom_competitions.list_records, "public")]}


@app.get("/api/messages")
async def inbox(request: Request):
    owner = await match_history.match_owner(request) if request.headers.get("authorization") else None
    return {"success": True, "items": await _custom_call(messages.inbox, owner, unavailable="暂时无法读取消息，请稍后重试")}


@app.post("/api/admin/announcements")
async def publish_announcement(body: messages.AnnouncementInput, request: Request):
    if not _is_admin_request(request):
        raise HTTPException(401, "请先登录管理面板")
    item = await _custom_call(messages.publish_announcement, body, unavailable="公告发布失败，请稍后重试")
    return {"success": True, "item": item}


@app.get("/api/public-custom-competitions/{competition_id}")
async def published_competition(competition_id: str):
    public = await _custom_call(custom_competitions.get, "public", competition_id)
    if public is None:
        raise HTTPException(404, "竞赛不存在")
    return {"success": True, "item": with_education(public)}


@app.post("/api/custom-competitions/{competition_id}/apply-public")
async def update_private_competition(competition_id: str, request: Request):
    owner = await _competition_owner(request)
    item = await _custom_call(custom_competitions.apply_public_details, owner, competition_id)
    if item is None:
        raise HTTPException(404, "没有可以更新的公开资料")
    return {"success": True, "item": with_education(item)}


@app.post("/api/export/ics")
async def export_ics(body: IcsExportInput):
    """把匹配结果里的截止日期导出为 .ics 日历文件（可导入手机/桌面日历）。

    只导出有明确 YYYY-MM-DD 截止日期的竞赛，跳过「每年5-8月」这类模糊时间。
    """
    events = competitions_to_events(body.competitions, remind_days=body.remind_days)
    ics_text = build_ics(events, remind_days=body.remind_days)
    return StreamingResponse(
        iter([ics_text]),
        media_type="text/calendar",
        headers={"Content-Disposition": "attachment; filename=saifu_competitions.ics"},
    )


@app.get("/api/match/{task_id}/stream")
async def stream_match(task_id: str):
    """SSE 流式返回任务状态 —— 替代前端每 2 秒轮询一次。

    前端可改为 new EventSource(...) 订阅，状态变化即推送，任务结束自动关闭。
    """
    async def gen():
        last_status = None
        for _ in range(600):  # 最多等 10 分钟
            task = _storage.get_task(task_id)
            if task is None:
                yield f"data: {__import__('json').dumps({'status': 'not_found'}, ensure_ascii=False)}\n\n"
                return
            status = task["status"]
            if status != last_status:
                payload = {
                    "status": status,
                    "queue_position": _get_queue_position(task_id) if status == "queued" else 0,
                    "result": task["result"],
                    "error": task["error"],
                }
                yield f"data: {__import__('json').dumps(payload, ensure_ascii=False)}\n\n"
                last_status = status
            if status in ("done", "error"):
                return
            await asyncio.sleep(1)
    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.on_event("startup")
async def startup():
    asyncio.create_task(_cleanup_old_tasks())


# ── 本地开发入口 ──
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
