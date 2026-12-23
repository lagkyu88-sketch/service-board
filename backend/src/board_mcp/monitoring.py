"""오류 추적(Sentry). SENTRY_DSN이 있을 때만 켜집니다.

환경 변수
- SENTRY_DSN: Sentry 프로젝트 DSN (없으면 아무것도 하지 않음)
- SENTRY_TRACES_SAMPLE_RATE: 성능 추적 비율 (기본 0.1)
- VERCEL_ENV / VERCEL_GIT_COMMIT_SHA: Vercel이 넣어 주는 환경 이름·커밋 (환경·릴리스 표시에 사용)

개인정보: send_default_pii=False에 더해, 글 비밀번호·관리자 토큰·쿠키 헤더와 요청 본문을 보내지 않습니다.
"""

from __future__ import annotations

import os
from typing import Any

SENSITIVE_HEADERS = {"x-post-password", "x-admin-token", "authorization", "cookie", "set-cookie"}


def scrub(event: dict[str, Any], _hint: Any = None) -> dict[str, Any]:
    request = event.get("request") or {}
    headers = request.get("headers")
    if isinstance(headers, dict):
        request["headers"] = {k: ("[Filtered]" if k.lower() in SENSITIVE_HEADERS else v) for k, v in headers.items()}
    request.pop("cookies", None)
    request.pop("data", None)  # 본문에 password가 들어 있을 수 있음
    return event


def init() -> bool:
    dsn = os.environ.get("SENTRY_DSN")
    if not dsn:
        return False
    import sentry_sdk

    sentry_sdk.init(
        dsn=dsn,
        environment=os.environ.get("VERCEL_ENV", "development"),
        release=os.environ.get("VERCEL_GIT_COMMIT_SHA") or None,
        traces_sample_rate=float(os.environ.get("SENTRY_TRACES_SAMPLE_RATE", "0.1")),
        send_default_pii=False,
        max_request_body_size="never",
        before_send=scrub,
        before_send_transaction=scrub,
    )
    return True
