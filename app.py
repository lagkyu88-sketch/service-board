"""Vercel 진입점: FastAPI 앱(`app`)을 내보냅니다.

로컬 실행: uv run uvicorn app:app --reload
"""

import sys
from pathlib import Path

# 패키지가 설치되지 않은 환경(Vercel 함수)에서도 src/의 board_mcp를 찾을 수 있게 합니다.
sys.path.insert(0, str(Path(__file__).parent / "src"))

from board_mcp.api import app  # noqa: E402

__all__ = ["app"]
