"""웹 서비스 소개 게시판 MCP 서버: 소개글/댓글 CRUD를 MCP 도구로 제공합니다."""

from __future__ import annotations

import json
import os
from functools import wraps
from pathlib import Path
from typing import Any, Callable

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from .db import BoardError, BoardStore
from .remote import RemoteBoard

DEFAULT_DB = Path.home() / ".board-mcp" / "board.db"

mcp = MCPServer(
    name="board",
    title="서비스 쇼케이스",
    website_url="https://service-board-two.vercel.app",
    instructions=(
        "직접 만든 웹 서비스를 소개하는 공개 게시판입니다. 소개글에는 서비스 이름, 설명, 저자, GitHub 링크, 데모 영상 링크, "
        "배포 링크가 모두 필수입니다. 하나라도 빠졌으면 지어내지 말고 사용자에게 물어보세요. "
        "공개 사이트이므로 글을 올리거나 고치거나 지우기 전에 6개 항목을 보여 주고 사용자 확인을 받으세요. "
        "수정·삭제에는 작성 시 정한 비밀번호가 필요합니다. 글 주소는 https://service-board-two.vercel.app/posts/{id} 입니다."
    ),
)

_store: BoardStore | RemoteBoard | None = None
_store_provider: Callable[[], BoardStore] | None = None


def use_store_provider(provider: Callable[[], BoardStore] | None) -> None:
    """백엔드(/mcp)에 붙었을 때: HTTP API와 같은 저장소를 쓰게 합니다."""
    global _store_provider
    _store_provider = provider


def get_store() -> BoardStore | RemoteBoard:
    """백엔드에 붙어 있으면 백엔드 저장소, BOARD_API_URL이 있으면 배포된 API, 없으면 로컬 SQLite를 씁니다."""
    global _store
    if _store_provider is not None:
        return _store_provider()
    if _store is None:
        api_url = os.environ.get("BOARD_API_URL", "").strip()
        _store = RemoteBoard(api_url) if api_url else BoardStore(os.environ.get("BOARD_DB_PATH", DEFAULT_DB))
    return _store


def set_store(store: BoardStore | RemoteBoard) -> None:
    """테스트용: 저장소 교체."""
    global _store
    _store = store


def _board_errors(fn: Callable[..., Any]) -> Callable[..., Any]:
    """BoardError를 모델이 읽을 수 있는 ToolError로 변환."""

    @wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        try:
            return fn(*args, **kwargs)
        except BoardError as e:
            raise ToolError(str(e)) from e

    return wrapper


# ---------------- 게시글 ----------------
@mcp.tool(title="웹 서비스 소개글 작성")
@_board_errors
def create_post(
    title: str,
    description: str,
    author: str,
    github_url: str,
    demo_url: str,
    deploy_url: str,
    password: str,
    board: str = "free",
) -> dict[str, Any]:
    """웹 서비스 소개글을 작성합니다. 아래 항목은 모두 필수입니다.

    - title: 서비스 이름
    - description: 서비스 설명
    - author: 저자
    - github_url: 깃허브 저장소 링크 (https://github.com/...)
    - demo_url: 데모 영상 링크 (http/https URL, 예: YouTube)
    - deploy_url: 배포된 서비스 링크 (http/https URL)
    - password: 이후 수정/삭제에 필요한 비밀번호 (4자 이상)
    """
    return get_store().create_post(title, description, author, github_url, demo_url, deploy_url, password, board)


@mcp.tool(title="소개글 목록")
@_board_errors
def list_posts(board: str | None = None, keyword: str | None = None, page: int = 1, page_size: int = 10) -> dict[str, Any]:
    """소개글 목록을 최신순으로 조회합니다. board로 게시판을, keyword로 서비스 이름/설명/저자를 검색합니다."""
    return get_store().list_posts(board, keyword, page, page_size)


@mcp.tool(title="소개글 보기")
@_board_errors
def get_post(post_id: int) -> dict[str, Any]:
    """소개글 전체(설명, 링크)와 댓글을 조회합니다. 조회수가 1 증가합니다."""
    return get_store().get_post(post_id)


@mcp.tool(title="소개글 수정")
@_board_errors
def update_post(
    post_id: int,
    password: str,
    title: str | None = None,
    description: str | None = None,
    author: str | None = None,
    github_url: str | None = None,
    demo_url: str | None = None,
    deploy_url: str | None = None,
) -> dict[str, Any]:
    """소개글을 수정합니다. 바꿀 항목만 넘기면 되고, 빈 값으로 바꿀 수는 없습니다. 작성 시 비밀번호가 필요합니다."""
    return get_store().update_post(
        post_id,
        password,
        title=title,
        description=description,
        author=author,
        github_url=github_url,
        demo_url=demo_url,
        deploy_url=deploy_url,
    )


@mcp.tool(title="소개글 삭제")
@_board_errors
def delete_post(post_id: int, password: str) -> str:
    """게시글과 그 댓글을 삭제합니다. 작성 시 비밀번호가 필요합니다."""
    get_store().delete_post(post_id, password)
    return f"{post_id}번 게시글을 삭제했습니다."


@mcp.tool(title="좋아요")
@_board_errors
def like_post(post_id: int) -> dict[str, Any]:
    """게시글에 좋아요를 누릅니다."""
    return {"post_id": post_id, "likes": get_store().like_post(post_id)}


@mcp.tool(title="분류 목록")
@_board_errors
def list_boards() -> list[dict[str, Any]]:
    """글이 있는 게시판 이름과 글 수를 조회합니다."""
    return get_store().list_boards()


# ---------------- 댓글 ----------------
@mcp.tool(title="댓글 작성")
@_board_errors
def add_comment(post_id: int, content: str, author: str | None = None, password: str | None = None) -> dict[str, Any]:
    """소개글에 댓글을 답니다. author를 비우면 '익명'입니다. password(4자 이상)를 주면 나중에 직접 지울 수 있고,
    비우면 관리자만 지울 수 있습니다."""
    return get_store().add_comment(post_id, content, author, password)


@mcp.tool(title="댓글 삭제")
@_board_errors
def delete_comment(comment_id: int, password: str) -> str:
    """댓글을 삭제합니다. 작성 시 비밀번호가 필요합니다."""
    get_store().delete_comment(comment_id, password)
    return f"{comment_id}번 댓글을 삭제했습니다."


# ---------------- 리소스 / 프롬프트 ----------------
@mcp.resource("board://posts/{post_id}", title="소개글", mime_type="application/json")
def post_resource(post_id: int) -> str:
    """게시글과 댓글 (조회수는 올리지 않음)."""
    return json.dumps(get_store().get_post(int(post_id), increase_views=False), ensure_ascii=False, indent=2)


@mcp.prompt(title="서비스 소개글 요약")
def summarize_post(post_id: int) -> str:
    """게시글과 댓글 반응을 요약하도록 요청합니다."""
    return (
        f"get_post 도구로 {post_id}번 소개글을 읽고, 서비스가 무엇을 하는지 3줄로 요약한 뒤 "
        "깃허브·데모 영상·배포 링크를 정리하고 댓글 반응(칭찬/개선 제안/질문 등)을 정리해 주세요."
    )


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="웹 서비스 소개 게시판 MCP 서버")
    parser.add_argument("--transport", choices=["stdio", "streamable-http"], default="stdio")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    if args.transport == "stdio":
        mcp.run()
    else:
        mcp.run("streamable-http", host=args.host, port=args.port)
