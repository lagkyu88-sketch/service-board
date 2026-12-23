"""Google 로그인(OAuth 2.0 + OpenID Connect)과 세션 쿠키.

흐름: /api/auth/google/login → Google 동의 화면 → /api/auth/google/callback → 세션 쿠키 → 원래 화면

환경 변수 (셋 다 있어야 로그인이 켜집니다)
- GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET: Google Cloud 콘솔의 OAuth 클라이언트(웹 애플리케이션)
- SESSION_SECRET: 세션 쿠키 서명 키 (32바이트 이상 무작위 문자열)
선택
- SITE_URL: 콜백 주소를 만들 사이트 주소. 없으면 요청 주소(X-Forwarded-*)로 만듭니다.

보안
- state(위조 요청 방지)와 PKCE(S256)를 씁니다. 둘 다 서명한 단기 쿠키에 담아 콜백에서 확인합니다.
- 세션 쿠키는 HttpOnly·SameSite=Lax·(https면) Secure이고, HMAC-SHA256으로 서명합니다.
- 쓰기 요청에서 Origin 헤더가 이 사이트가 아니면 세션을 쓰지 않습니다(CSRF 방지).
- 로그인 뒤 돌아갈 주소는 이 사이트 안의 경로(/로 시작, //는 거부)만 받습니다.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response

SESSION_COOKIE = "sb_session"
FLOW_COOKIE = "sb_oauth"
SESSION_TTL = 30 * 24 * 3600  # 30일
FLOW_TTL = 10 * 60  # 10분
AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
CALLBACK_PATH = "/api/auth/google/callback"


@dataclass(frozen=True)
class User:
    sub: str
    name: str
    email: str
    picture: str

    @property
    def owner_id(self) -> str:
        return f"google:{self.sub}"

    def public(self) -> dict[str, str]:
        return {"name": self.name, "email": self.email, "picture": self.picture}


# ---------------- 설정 ----------------
def enabled() -> bool:
    return all(os.environ.get(k) for k in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "SESSION_SECRET"))


def _secret() -> bytes:
    return os.environ["SESSION_SECRET"].encode()


def site_origin(request: Request) -> str:
    configured = os.environ.get("SITE_URL", "").rstrip("/")
    if configured:
        return configured
    proto = request.headers.get("x-forwarded-proto", request.url.scheme).split(",")[0].strip()
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc
    return f"{proto}://{host.split(',')[0].strip()}"


def _secure(request: Request) -> bool:
    return site_origin(request).startswith("https://")


# ---------------- 서명 ----------------
def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def sign(payload: dict[str, Any], ttl: int) -> str:
    body = _b64(json.dumps({**payload, "exp": int(time.time()) + ttl}, separators=(",", ":")).encode())
    mac = _b64(hmac.new(_secret(), body.encode(), hashlib.sha256).digest())
    return f"{body}.{mac}"


def unsign(token: str | None) -> dict[str, Any] | None:
    if not token or "." not in token or not enabled():
        return None
    body, mac = token.rsplit(".", 1)
    expected = _b64(hmac.new(_secret(), body.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(mac, expected):
        return None
    try:
        data = json.loads(_unb64(body))
    except (ValueError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict) or data.get("exp", 0) < time.time():
        return None
    return data


# ---------------- 현재 사용자 ----------------
def _same_origin(request: Request) -> bool:
    origin = request.headers.get("origin")
    return origin is None or origin.rstrip("/") == site_origin(request)


def current_user(request: Request) -> User | None:
    """로그인한 사용자. 쓰기 요청이 다른 사이트에서 왔으면(Origin 불일치) 로그인으로 보지 않습니다."""
    data = unsign(request.cookies.get(SESSION_COOKIE))
    if not data or not data.get("sub"):
        return None
    if request.method not in ("GET", "HEAD", "OPTIONS") and not _same_origin(request):
        return None
    return User(sub=str(data["sub"]), name=str(data.get("name", "")), email=str(data.get("email", "")),
                picture=str(data.get("picture", "")))


def owner_of(request: Request) -> str | None:
    user = current_user(request)
    return user.owner_id if user else None


def safe_next(path: str | None) -> str:
    """로그인 뒤 돌아갈 경로: 이 사이트 안의 경로만."""
    if not path or not path.startswith("/") or path.startswith("//") or "\\" in path or path.startswith("/api/"):
        return "/"
    return path[:500]


# ---------------- Google 호출 ----------------
def _post_form(url: str, data: dict[str, str]) -> dict[str, Any]:
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(), method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as res:
        return json.loads(res.read())


def _get_json(url: str, token: str) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as res:
        return json.loads(res.read())


def exchange_code(code: str, verifier: str, redirect_uri: str) -> dict[str, Any]:
    """인가 코드를 토큰으로 바꾸고 사용자 정보를 가져옵니다. 테스트에서 바꿔 끼울 수 있게 함수로 둡니다."""
    tokens = _post_form(TOKEN_URL, {
        "code": code,
        "client_id": os.environ["GOOGLE_CLIENT_ID"],
        "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
        "code_verifier": verifier,
    })
    return _get_json(USERINFO_URL, tokens["access_token"])


# ---------------- 라우터 ----------------
router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.get("/me")
def me(request: Request) -> dict[str, Any]:
    user = current_user(request)
    return {"enabled": enabled(), "user": user.public() if user else None}


@router.get("/google/login")
def google_login(request: Request, next: str | None = None) -> Response:  # noqa: A002 (쿼리 이름)
    if not enabled():
        return JSONResponse({"detail": "Google 로그인이 아직 설정되지 않았습니다."}, status_code=503)
    state = secrets.token_urlsafe(24)
    verifier = secrets.token_urlsafe(48)
    challenge = _b64(hashlib.sha256(verifier.encode()).digest())
    params = {
        "client_id": os.environ["GOOGLE_CLIENT_ID"],
        "redirect_uri": site_origin(request) + CALLBACK_PATH,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "prompt": "select_account",
    }
    res = RedirectResponse(f"{AUTHORIZE_URL}?{urllib.parse.urlencode(params)}", status_code=302)
    res.set_cookie(FLOW_COOKIE, sign({"state": state, "verifier": verifier, "next": safe_next(next)}, FLOW_TTL),
                   max_age=FLOW_TTL, httponly=True, secure=_secure(request), samesite="lax", path="/api/auth")
    return res


def _back(request: Request, path: str, error: str | None = None) -> RedirectResponse:
    target = path if not error else f"{path}{'&' if '?' in path else '?'}login_error={urllib.parse.quote(error)}"
    res = RedirectResponse(target, status_code=302)
    res.delete_cookie(FLOW_COOKIE, path="/api/auth")
    return res


@router.get("/google/callback")
def google_callback(request: Request, code: str | None = None, state: str | None = None,
                    error: str | None = None) -> Response:
    flow = unsign(request.cookies.get(FLOW_COOKIE))
    next_path = safe_next(flow.get("next") if flow else None)
    if error:
        return _back(request, next_path, "로그인을 취소했습니다.")
    if not flow or not state or not code or not hmac.compare_digest(state, str(flow.get("state", ""))):
        return _back(request, next_path, "로그인 요청이 만료되었거나 올바르지 않습니다. 다시 시도하세요.")
    try:
        info = exchange_code(code, str(flow["verifier"]), site_origin(request) + CALLBACK_PATH)
    except (urllib.error.URLError, KeyError, ValueError):
        return _back(request, next_path, "Google과 통신하지 못했습니다. 잠시 뒤 다시 시도하세요.")
    if not info.get("sub"):
        return _back(request, next_path, "Google 계정 정보를 받지 못했습니다.")
    name = str(info.get("name") or info.get("email", "").split("@")[0] or "사용자")[:50]
    session = {"sub": str(info["sub"]), "name": name, "email": str(info.get("email", ""))[:200],
               "picture": str(info.get("picture", ""))[:500]}
    res = _back(request, next_path)
    res.set_cookie(SESSION_COOKIE, sign(session, SESSION_TTL), max_age=SESSION_TTL, httponly=True,
                   secure=_secure(request), samesite="lax", path="/")
    return res


@router.post("/logout", status_code=204)
def logout(request: Request) -> Response:
    res = Response(status_code=204)
    res.delete_cookie(SESSION_COOKIE, path="/")
    return res
