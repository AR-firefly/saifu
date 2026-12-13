"""
赛赋(SaiFu) 配置模块 — 统一管理所有配置，API Key 从环境变量读取。
"""
import os
from dotenv import load_dotenv

load_dotenv()  # 从 .env 文件加载环境变量（本地开发用）

# ── LLM API 配置（通用，支持 DeepSeek / 豆包 / 通义千问 等 OpenAI 兼容平台）──
# 注：原实现缺 Key 时 import 即抛 RuntimeError，导致整个后端（含 /api/health、
# 离线测试）都起不来。改为：缺 Key 只告警、置空，AI 调用时才报错。
LLM_API_KEY = os.environ.get("LLM_API_KEY") or os.environ.get("DEEPSEEK_API_KEY") or ""
LLM_CONFIGURED = bool(LLM_API_KEY)
if not LLM_API_KEY:
    import warnings
    warnings.warn(
        "未检测到 LLM_API_KEY / DEEPSEEK_API_KEY，AI 功能将不可用。"
        "可在 backend/.env 中配置（支持 DeepSeek / 豆包 / OpenAI 兼容平台）。",
        stacklevel=1,
    )

LLM_BASE_URL = os.environ.get("LLM_BASE_URL", "https://api.deepseek.com/v1")
LLM_MODEL = os.environ.get("LLM_MODEL", "deepseek-chat")

# LLM 参数
LLM_TEMPERATURE = 0.3
LLM_MAX_TOKENS = 8192

# ── 搜索配置 ──
MAX_SEARCH_RESULTS_PER_QUERY = 8
SLEEP_BETWEEN_QUERIES = 0.5  # 搜索间隔（防 DuckDuckGo 限速）

# ── 匹配配置 ──
MIN_MATCH_SCORE = 50  # 低于此分数的竞赛不展示
MAX_CLOSED_COMPETITIONS = 1  # 已截止竞赛最多保留几条

# ── 公开访问开关 ──
# 设为 "false" 关闭公开访问，仅管理员可用
SAIFU_ENABLED = os.environ.get("SAIFU_ENABLED", "true").lower() != "false"
ADMIN_HASH = os.environ.get(
    "ADMIN_HASH",
)  # SHA256(管理员密码)，必须通过环境变量设置（Render/本地.env）
ADMIN_SESSION_SECRET = os.environ.get("ADMIN_SESSION_SECRET") or LLM_API_KEY or (ADMIN_HASH or "")

# ── 存储配置 ──
SAIFU_DB_PATH = os.environ.get("SAIFU_DB_PATH", "")  # 空则用 storage.py 的默认路径
