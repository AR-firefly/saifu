"""赛赋改进版 —— 本地一体化入口（仅本机演示用，不改动线上部署方式）

作用：FastAPI 同时托管 /api/* 与前端静态页，一个端口跑起来，省掉 Vercel + Render 分离。

用法：
    python local_dev.py --port 8031          # 正常模式（联网检索 + LLM 打分，约 3-5 分钟）
    python local_dev.py --port 8031 --demo   # 快速演示模式（本地知识库直出，约 3 秒）
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BACKEND_DIR.parent          # saifu/
FRONTEND_DIR = PROJECT_DIR                # index.html / css / js 都在这层

parser = argparse.ArgumentParser()
parser.add_argument("--host", default="127.0.0.1")
parser.add_argument("--port", type=int, default=8031)
parser.add_argument("--demo", action="store_true", help="快速演示模式：跳过联网与 LLM")
parser.add_argument("--unlimited-demo", action="store_true", help="本机演示时暂停免费次数计数")
args = parser.parse_args()
if args.unlimited_demo and (not args.demo or args.host != "127.0.0.1"):
    parser.error("--unlimited-demo 仅适用于 127.0.0.1 上的 --demo")

if args.demo:
    os.environ["SAIFU_DEMO_MODE"] = "1"

from dotenv import load_dotenv  # noqa: E402

load_dotenv(BACKEND_DIR / ".env", override=not args.demo)

if args.unlimited_demo:
    os.environ["SAIFU_FREE_QUOTA_ENABLED"] = "false"

sys.path.insert(0, str(BACKEND_DIR))
os.chdir(BACKEND_DIR)

from fastapi.staticfiles import StaticFiles  # noqa: E402
from main import app  # noqa: E402

app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn

    print(f"前端目录 : {FRONTEND_DIR}")
    print(f"演示模式 : {'开（本地知识库直出）' if args.demo else '关（真实联网 + LLM）'}")
    print(f"打开网页 : http://{args.host}:{args.port}/")
    uvicorn.run(app, host=args.host, port=args.port)
