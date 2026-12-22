"""서비스 쇼케이스 백엔드: HTTP API(/api)와 원격 MCP(/mcp) (FastAPI).

웹 화면은 web/(React), 모바일 앱은 app/(Expo)에 있고, 둘 다 이 API를 씁니다.

환경 변수
- DATABASE_URL / POSTGRES_URL 등: Postgres 주소 (Vercel + Neon). 없으면 BOARD_DB_PATH의 SQLite를 씁니다.
- ADMIN_TOKEN: 관리자 토큰. 설정하지 않으면 관리자 기능은 꺼집니다.
- SITE_URL: llms.txt·프롬프트에 적을 사이트 주소. 없으면 요청 주소를 씁니다.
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

from . import server as mcp_server
from .db import BoardError, BoardStore, Forbidden

STATIC_DIR = Path(__file__).parent / "static"
DEFAULT_DB = Path.home() / ".board-mcp" / "board.db"
# Neon/Vercel 연동이 쓰는 이름이 여러 가지라 차례로 찾습니다.
DB_ENV_NAMES = ("DATABASE_URL", "POSTGRES_URL", "DATABASE_URL_UNPOOLED", "POSTGRES_URL_NON_POOLING")
GITHUB_REPO = "lagkyu88-sketch/service-board"

CSP = (
    "default-src 'self'; "
    "img-src 'self' data: https://i.ytimg.com https://i.vimeocdn.com; "
    "media-src https: ; "
    "frame-src https://www.youtube-nocookie.com https://player.vimeo.com; "
    "style-src 'self'; script-src 'self'; connect-src 'self'; "
    "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
)


def database_target() -> str:
    for name in DB_ENV_NAMES:
        if os.environ.get(name):
            return os.environ[name]
    return os.environ.get("BOARD_DB_PATH", str(DEFAULT_DB))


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
    author: str
    github_url: str
    demo_url: str
    deploy_url: str
    password: str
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


app = FastAPI(
    title="서비스 쇼케이스 API",
    description="웹(React)·앱(Expo)·MCP가 함께 쓰는 게시판 API. 설계 문서: docs/API.md",
    version="1.0.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url=None,
)
app.router.routes.append(Route("/mcp", endpoint=RemoteMCP(), methods=["GET", "POST", "DELETE"]))


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    if request.url.path != "/api/docs":  # Swagger 화면은 CDN 스크립트를 씁니다
        response.headers.setdefault("Content-Security-Policy", CSP)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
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
    board: str | None = None,
    keyword: str | None = None,
    q: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int | None = Query(None, ge=1, le=100),
    per_page: int | None = Query(None, ge=1, le=100),
) -> dict[str, Any]:
    size = per_page or page_size or 12
    return get_store().list_posts(board, q if q is not None else keyword, page, size)


@app.post("/api/posts", status_code=201)
def create_post(body: PostIn) -> dict[str, Any]:
    return get_store().create_post(**body.model_dump())


@app.get("/api/posts/{post_id}")
def get_post(post_id: int, view: bool = True) -> dict[str, Any]:
    return get_store().get_post(post_id, increase_views=view)


@app.patch("/api/posts/{post_id}")
def update_post(
    post_id: int,
    body: PostPatch,
    x_post_password: str | None = Header(default=None),
    x_admin_token: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    changes = body.model_dump(exclude={"password"}, exclude_none=True)
    admin = require_admin(admin_token_from(x_admin_token, authorization))
    return get_store().update_post(post_id, body.password or x_post_password, admin=admin, **changes)


@app.delete("/api/posts/{post_id}", status_code=204)
def delete_post(
    post_id: int,
    body: PasswordIn | None = None,
    x_post_password: str | None = Header(default=None),
    x_admin_token: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> Response:
    if require_admin(admin_token_from(x_admin_token, authorization)):
        get_store().delete_post(post_id, admin=True)
    else:
        get_store().delete_post(post_id, (body.password if body and body.password else x_post_password))
    return Response(status_code=204)


@app.post("/api/posts/{post_id}/like")
def like_post(post_id: int) -> dict[str, Any]:
    return {"post_id": post_id, "likes": get_store().like_post(post_id)}


@app.get("/api/boards")
def list_boards() -> list[dict[str, Any]]:
    return get_store().list_boards()


# ---------------- 댓글 ----------------
@app.post("/api/posts/{post_id}/comments", status_code=201)
def add_comment(post_id: int, body: CommentIn) -> dict[str, Any]:
    return get_store().add_comment(post_id, body.content, body.author, body.password)


@app.delete("/api/comments/{comment_id}", status_code=204)
def delete_comment(
    comment_id: int,
    body: PasswordIn | None = None,
    x_post_password: str | None = Header(default=None),
    x_admin_token: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> Response:
    if require_admin(admin_token_from(x_admin_token, authorization)):
        get_store().delete_comment(comment_id, admin=True)
    else:
        get_store().delete_comment(comment_id, (body.password if body and body.password else x_post_password))
    return Response(status_code=204)
