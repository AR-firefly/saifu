#!/usr/bin/env python3
"""命令行入口：python backend/scripts/sync_competition_data.py generate|validate"""
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from services.competition_data import main


if __name__ == "__main__":
    raise SystemExit(main())
