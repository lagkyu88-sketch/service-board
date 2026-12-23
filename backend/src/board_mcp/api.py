"""서비스 쇼케이스 백엔드: HTTP API(/api)와 원격 MCP(/mcp) (FastAPI).

웹 화면은 web/(React), 모바일 앱은 app/(Expo)에 있고, 둘 다 이 API를 씁니다.

환경 변수
- DATABASE_URL / POSTGRES_URL 등: Postgres 주소 (Vercel + Neon). 없으면 BOARD_DB_PATH의 SQLite를 씁니다.
- ADMIN_TOKEN: 관리자 토큰. 설정하지 않으면 관리자 기능은 꺼집니다.
- SITE_URL: llms.txt·프롬프트·로그인 콜백에 쓸 사이트 주소. 없으면 요청 주소를 씁니다.
- GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, SESSION_SECRET: Google 로그인 (auth.py). 없으면 로그인은 꺼집니다.
- SENTRY_DSN: 오류 추적 (monitoring.py). 없으면 꺼집니다.
"""

from __future__ import annotations

import hmac
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings
from starlette.routing import Route

from . import auth, monitoring
from . import server as mcp_server
from .db import BoardError, BoardStore, Forbidden, database_target

STATIC_DIR = Path(__file__).parent / "static"
GITHUB_REPO = "lagkyu88-sketch/service-board"

CSP = (
    "default-src 'self'; "
    "img-src 'self' data: https://i.ytimg.com https://i.vimeocdn.com https://lh3.googleusercontent.com; "
    "media-src https: ; "
    "frame-src https://www.youtube-nocookie.com https://player.vimeo.com; "
    "style-src 'self'; script-src 'self'; connect-src 'self'; "
    "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
)


@lru_cache(maxsize=1)
def _default_store() -> BoardStore:
    return BoardStore(database_target())


_store_override: BoardStore | None = None


def get_store() -> BoardStore:
    return _store_override or _default_store()


def set_store(store: BoardStore | None) -> None:
    """테스트용: 저장소 교체."""
    global _store_override
    _store_override = store


def admin_token_from(x_admin_token: str | None, authorization: str | None) -> str | None:
    if x_admin_token is not None:
        return x_admin_token
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return None


def is_admin(token: str | None) -> bool:
    expected = os.environ.get("ADMIN_TOKEN", "")
    return bool(expected) and bool(token) and hmac.compare_digest(token, expected)  # type: ignore[arg-type]


def require_admin(token: str | None) -> bool:
    """토큰이 왔으면 검사해 True, 안 왔으면 False. 틀린 토큰은 403."""
    if token is None:
        return False
    if not is_admin(token):
        raise Forbidden("관리자 토큰이 올바르지 않습니다.")
    return True


def site_url(request: Request) -> str:
    return os.environ.get("SITE_URL", "").rstrip("/") or str(request.base_url).rstrip("/")


# ---------------- 요청 본문 ----------------
class PostIn(BaseModel):
    title: str
    description: str
    author: str | None = None  # 로그인했으면 비울 수 있음(계정 이름 사용)
    github_url: str
    demo_url: str
    deploy_url: str
    password: str | None = None  # 로그인했으면 선택
    board: str = "free"


class PostPatch(BaseModel):
    password: str | None = None
    title: str | None = None
    description: str | None = None
    author: str | None = None
    github_url: str | None = None
    demo_url: str | None = None
    deploy_url: str | None = None


class PasswordIn(BaseModel):
    password: str | None = None


class CommentIn(BaseModel):
    content: str
    author: str | None = None
    password: str | None = None


# ---------------- 앱 ----------------
# 원격 MCP: 서버리스(Vercel)에서도 동작하도록 요청마다 세션 없는(stateless) 매니저를 만들어 JSON으로 응답합니다.
# lifespan 실행 여부에 기대지 않습니다. Host 검사는 Vercel이 맡고, 브라우저에서 오는 요청(Origin 헤더)은
# 이 사이트와 로컬 개발 주소만 받습니다.
mcp_server.use_store_provider(lambda: get_store())
MCP_SECURITY = TransportSecuritySettings(
    enable_dns_rebinding_protection=True,
    validate_host=False,
    allowed_origins=[
        "https://service-board-two.vercel.app",
        "http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:8000", "http://127.0.0.1:8000",
    ],
)


class RemoteMCP:
    """/mcp ASGI 엔드포인트."""

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        manager = StreamableHTTPSessionManager(
            app=mcp_server.mcp._lowlevel_server,  # noqa: SLF001 (SDK가 공개 생성자를 따로 두지 않음)
            stateless=True,
            json_response=True,
            security_settings=MCP_SECURITY,
        )
        async with manager.run():
            await manager.handle_request(scope, receive, send)


monitoring.init()  # SENTRY_DSN이 있을 때만

app = FastAPI(
    title="서비스 쇼케이스 API",
    description="웹(React)·앱(Expo)·MCP가 함께 쓰는 게시판 API. 설계 문서: docs/API.md",
    version="1.0.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url=None,
)
app.router.routes.append(Route("/mcp", endpoint=RemoteMCP(), methods=["GET", "POST", "DELETE"]))
app.include_router(auth.router)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    if request.url.path != "/api/docs":  # Swagger 화면은 CDN 스크립트를 씁니다
        response.headers.setdefault("Content-Security-Policy", CSP)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https":
        response.headers.setdefault("Strict-Transport-Security", "max-age=63072000; includeSubDomains")
    if request.url.path.startswith("/api/") and request.url.path != "/api/docs":
        response.headers.setdefault("Cache-Control", "no-store")
    return response


@app.exception_handler(BoardError)
async def board_error_handler(_: Request, exc: BoardError) -> JSONResponse:
    return JSONResponse({"detail": str(exc)}, status_code=exc.status)


@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    missing = [str(e["loc"][-1]) for e in exc.errors() if e.get("type") == "missing"]
    msg = f"필수 항목이 빠졌습니다: {', '.join(missing)}" if missing else "입력 형식이 올바르지 않습니다."
    return JSONResponse({"detail": msg}, status_code=422)


# ---------------- 안내 ----------------
# 웹 화면은 React(web/)가 맡습니다. 백엔드만 띄웠을 때 / 는 안내를 돌려줍니다.
@app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
def root() -> dict[str, str]:
    return {"service": "서비스 쇼케이스 API", "docs": "/api/docs", "mcp": "/mcp", "llms": "/llms.txt"}


def _text_template(name: str, request: Request) -> PlainTextResponse:
    text = (STATIC_DIR / name).read_text(encoding="utf-8")
    text = text.replace("{{SITE}}", site_url(request)).replace("{{REPO}}", GITHUB_REPO)
    return PlainTextResponse(text, media_type="text/plain; charset=utf-8")


@app.api_route("/llms.txt", methods=["GET", "HEAD"], include_in_schema=False)
def llms_txt(request: Request) -> PlainTextResponse:
    return _text_template("llms.txt", request)


@app.api_route("/prompt.txt", methods=["GET", "HEAD"], include_in_schema=False)
def prompt_txt(request: Request) -> PlainTextResponse:
    return _text_template("prompt.txt", request)


@app.api_route("/api/health", methods=["GET", "HEAD"])
def health() -> dict[str, Any]:
    return {"ok": True, "database": "postgres" if get_store().postgres else "sqlite"}


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


# ---------------- 게시글 ----------------
@app.get("/api/posts")
def list_posts(
    request: Request,
    board: str | None = None,
    keyword: str | None = None,
    q: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int | None = Query(None, ge=1, le=100),
    per_page: int | None = Query(None, ge=1, le=100),
) -> dict[str, Any]:
    size = per_page or page_size or 12
    return get_store().list_posts(board, q if q is not None else keyword, page, size, viewer=auth.owner_of(request))


@app.post("/api/posts", status_code=201)
def create_post(body: PostIn, request: Request) -> dict[str, Any]:
    user = auth.current_user(request)
    data = body.model_dump()
    if user and not (data["author"] or "").strip():
        data["author"] = user.name
    return get_store().create_post(**data, owner_id=user.owner_id if user else None)


@app.get("/api/posts/{post_id}")
def get_post(post_id: int, request: Request, view: bool = True) -> dict[str, Any]:
    return get_store().get_post(post_id, increase_views=view, viewer=auth.owner_of(request))


@app.patch("/api/posts/{post_id}")
def update_post(
    post_id: int,
    body: PostPatch,
    request: Request,
    x_post_password: str | None = Header(default=None),
    x_admin_token: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    changes = body.model_dump(exclude={"password"}, exclude_none=True)
    admin = require_admin(admin_token_from(x_admin_token, authorization))
    return get_store().update_post(post_id, body.password or x_post_password, admin=admin,
                                   owner_id=auth.owner_of(request), **changes)


@app.delete("/api/posts/{post_id}", status_code=204)
def delete_post(
    post_id: int,
    request: Request,
    body: PasswordIn | None = None,
    x_post_password: str | None = Header(default=None),
    x_admin_token: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> Response:
    if require_admin(admin_token_from(x_admin_token, authorization)):
        get_store().delete_post(post_id, admin=True)
    else:
        get_store().delete_post(post_id, (body.password if body and body.password else x_post_password),
                                owner_id=auth.owner_of(request))
    return Response(status_code=204)


@app.post("/api/posts/{post_id}/like")
def like_post(post_id: int) -> dict[str, Any]:
    return {"post_id": post_id, "likes": get_store().like_post(post_id)}


@app.get("/api/boards")
def list_boards() -> list[dict[str, Any]]:
    return get_store().list_boards()


# ---------------- 댓글 ----------------
@app.post("/api/posts/{post_id}/comments", status_code=201)
def add_comment(post_id: int, body: CommentIn, request: Request) -> dict[str, Any]:
    user = auth.current_user(request)
    author = body.author if (body.author or "").strip() else (user.name if user else None)
    return get_store().add_comment(post_id, body.content, author, body.password,
                                   owner_id=user.owner_id if user else None)


@app.delete("/api/comments/{comment_id}", status_code=204)
def delete_comment(
    comment_id: int,
    request: Request,
    body: PasswordIn | None = None,
    x_post_password: str | None = Header(default=None),
    x_admin_token: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> Response:
    if require_admin(admin_token_from(x_admin_token, authorization)):
        get_store().delete_comment(comment_id, admin=True)
    else:
        get_store().delete_comment(comment_id, (body.password if body and body.password else x_post_password),
                                   owner_id=auth.owner_of(request))
    return Response(status_code=204)
