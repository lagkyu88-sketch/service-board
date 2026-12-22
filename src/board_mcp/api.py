"""웹 서비스 소개 게시판 HTTP API + 웹 화면 (FastAPI).

환경 변수
- DATABASE_URL / POSTGRES_URL 등: Postgres 주소 (Vercel + Neon). 없으면 BOARD_DB_PATH의 SQLite를 씁니다.
- ADMIN_TOKEN: 관리자 삭제용 토큰. 설정하지 않으면 관리자 삭제는 꺼집니다.
"""

from __future__ import annotations

import hmac
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .db import BoardError, BoardStore, Forbidden

STATIC_DIR = Path(__file__).parent / "static"
DEFAULT_DB = Path.home() / ".board-mcp" / "board.db"
# Neon/Vercel 연동이 쓰는 이름이 여러 가지라 차례로 찾습니다.
DB_ENV_NAMES = ("DATABASE_URL", "POSTGRES_URL", "DATABASE_URL_UNPOOLED", "POSTGRES_URL_NON_POOLING")

CSP = (
    "default-src 'self'; "
    "img-src 'self' data: https://i.ytimg.com https://i.vimeocdn.com; "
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


def is_admin(token: str | None) -> bool:
    expected = os.environ.get("ADMIN_TOKEN", "")
    return bool(expected) and bool(token) and hmac.compare_digest(token, expected)  # type: ignore[arg-type]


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
    password: str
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
    author: str
    password: str


# ---------------- 앱 ----------------
app = FastAPI(title="웹 서비스 소개 게시판", docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)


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


# 웹 화면 (링크 점검기 등이 보내는 HEAD 요청도 200으로 답합니다)
@app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html", media_type="text/html; charset=utf-8")


@app.api_route("/api/health", methods=["GET", "HEAD"])
def health() -> dict[str, Any]:
    return {"ok": True, "database": "postgres" if get_store().postgres else "sqlite"}


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


# ---------------- 게시글 ----------------
@app.get("/api/posts")
def list_posts(
    board: str | None = None,
    keyword: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=50),
) -> dict[str, Any]:
    return get_store().list_posts(board, keyword, page, page_size)


@app.post("/api/posts", status_code=201)
def create_post(body: PostIn) -> dict[str, Any]:
    return get_store().create_post(**body.model_dump())


@app.get("/api/posts/{post_id}")
def get_post(post_id: int, view: bool = True) -> dict[str, Any]:
    return get_store().get_post(post_id, increase_views=view)


@app.patch("/api/posts/{post_id}")
def update_post(post_id: int, body: PostPatch) -> dict[str, Any]:
    changes = body.model_dump(exclude={"password"}, exclude_none=True)
    return get_store().update_post(post_id, body.password, **changes)


@app.delete("/api/posts/{post_id}", status_code=204)
def delete_post(
    post_id: int,
    body: PasswordIn | None = None,
    x_admin_token: str | None = Header(default=None),
) -> Response:
    if x_admin_token is not None:
        if not is_admin(x_admin_token):
            raise Forbidden("관리자 토큰이 올바르지 않습니다.")
        get_store().delete_post(post_id, admin=True)
    else:
        get_store().delete_post(post_id, (body.password if body else None))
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
    x_admin_token: str | None = Header(default=None),
) -> Response:
    if x_admin_token is not None:
        if not is_admin(x_admin_token):
            raise Forbidden("관리자 토큰이 올바르지 않습니다.")
        get_store().delete_comment(comment_id, admin=True)
    else:
        get_store().delete_comment(comment_id, (body.password if body else None))
    return Response(status_code=204)
