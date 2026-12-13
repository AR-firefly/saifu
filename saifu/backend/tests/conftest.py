"""测试公共配置：把 backend 目录加入 sys.path，使测试可直接 import 各模块。"""
import os
import sys

BACKEND = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND not in sys.path:
    sys.path.insert(0, BACKEND)
