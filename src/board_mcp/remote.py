"""배포된 게시판 HTTP API를 부르는 클라이언트. BoardStore와 같은 메서드를 제공합니다."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from .db import BoardError, Forbidden, InvalidInput, NotFound

_ERRORS = {403: Forbidden, 404: NotFound, 422: InvalidInput}


class RemoteBoard:
    postgres = None  # 원격 저장소라 로컬 DB 종류는 알 수 없음

    def __init__(self, base_url: str, timeout: float = 20) -> None:
        self.base = base_url.rstrip("/")
        self.timeout = timeout

    def _call(self, method: str, path: str, body: dict | None = None, query: dict | None = None) -> Any:
        url = self.base + path
        if query:
            url += "?" + urllib.parse.urlencode({k: v for k, v in query.items() if v is not None})
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method, headers={
            "Content-Type": "application/json", "Accept": "application/json", "User-Agent": "board-mcp",
        })
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as res:
                raw = res.read()
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            try:
                detail = json.loads(e.read()).get("detail", "")
            except Exception:
                detail = ""
            raise _ERRORS.get(e.code, BoardError)(detail or f"게시판 서버 오류 ({e.code})") from None
        except urllib.error.URLError as e:
            raise BoardError(f"게시판 서버({self.base})에 연결할 수 없습니다: {e.reason}") from None

    # ---------- 게시글 ----------
    def create_post(self, title, description, author, github_url, demo_url, deploy_url, password, board="free"):
        return self._call("POST", "/api/posts", {
            "title": title, "description": description, "author": author, "github_url": github_url,
            "demo_url": demo_url, "deploy_url": deploy_url, "password": password, "board": board,
        })

    def list_posts(self, board=None, keyword=None, page=1, page_size=10):
        return self._call("GET", "/api/posts", query={"board": board, "keyword": keyword, "page": page, "page_size": page_size})

    def get_post(self, post_id, increase_views=True):
        return self._call("GET", f"/api/posts/{int(post_id)}", query={"view": str(increase_views).lower()})

    def update_post(self, post_id, password, admin=False, **changes):
        body = {"password": password, **{k: v for k, v in changes.items() if v is not None}}
        return self._call("PATCH", f"/api/posts/{int(post_id)}", body)

    def delete_post(self, post_id, password=None, admin=False):
        self._call("DELETE", f"/api/posts/{int(post_id)}", {"password": password})

    def like_post(self, post_id):
        return self._call("POST", f"/api/posts/{int(post_id)}/like")["likes"]

    def list_boards(self):
        return self._call("GET", "/api/boards")

    # ---------- 댓글 ----------
    def add_comment(self, post_id, content, author=None, password=None):
        return self._call("POST", f"/api/posts/{int(post_id)}/comments",
                          {"content": content, "author": author, "password": password})

    def list_comments(self, post_id):
        return self.get_post(post_id, increase_views=False)["comments"]

    def delete_comment(self, comment_id, password=None, admin=False):
        self._call("DELETE", f"/api/comments/{int(comment_id)}", {"password": password})
