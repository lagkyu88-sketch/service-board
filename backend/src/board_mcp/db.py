"""웹 서비스 소개 게시판 저장소.

- 로컬/테스트: SQLite (경로 또는 ':memory:')
- 배포(Vercel): Postgres (postgres:// 또는 postgresql:// URL, 예: Neon)

Postgres 드라이버(psycopg)는 Postgres URL을 쓸 때만 불러옵니다.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import urlparse

SCHEMA_SQLITE = """
CREATE TABLE IF NOT EXISTS posts (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    board         TEXT    NOT NULL DEFAULT 'free',
    title         TEXT    NOT NULL,
    description   TEXT    NOT NULL,
    author        TEXT    NOT NULL,
    github_url    TEXT    NOT NULL,
    demo_url      TEXT    NOT NULL,
    deploy_url    TEXT    NOT NULL,
    password_hash TEXT    NOT NULL,
    views         INTEGER NOT NULL DEFAULT 0,
    likes         INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT    NOT NULL,
    updated_at    TEXT    NOT NULL
);
CREATE TABLE IF NOT EXISTS comments (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id       INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    content       TEXT    NOT NULL,
    author        TEXT    NOT NULL,
    password_hash TEXT    NOT NULL,
    created_at    TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_posts_board ON posts(board, id DESC);
CREATE INDEX IF NOT EXISTS idx_comments_post ON comments(post_id, id)
"""

SCHEMA_PG = """
CREATE TABLE IF NOT EXISTS posts (
    id            BIGSERIAL PRIMARY KEY,
    board         TEXT    NOT NULL DEFAULT 'free',
    title         TEXT    NOT NULL,
    description   TEXT    NOT NULL,
    author        TEXT    NOT NULL,
    github_url    TEXT    NOT NULL,
    demo_url      TEXT    NOT NULL,
    deploy_url    TEXT    NOT NULL,
    password_hash TEXT    NOT NULL,
    views         INTEGER NOT NULL DEFAULT 0,
    likes         INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT    NOT NULL,
    updated_at    TEXT    NOT NULL
);
CREATE TABLE IF NOT EXISTS comments (
    id            BIGSERIAL PRIMARY KEY,
    post_id       BIGINT  NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    content       TEXT    NOT NULL,
    author        TEXT    NOT NULL,
    password_hash TEXT    NOT NULL,
    created_at    TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_posts_board ON posts(board, id DESC);
CREATE INDEX IF NOT EXISTS idx_comments_post ON comments(post_id, id)
"""

PBKDF2_ROUNDS = 200_000
NO_PASSWORD = "!"  # 비밀번호 없이 쓴 댓글 표시 (해시와 겹치지 않음)
POST_COLS = (
    "id, board, title, description, author, github_url, demo_url, deploy_url,"
    " views, likes, created_at, updated_at"
)
COMMENT_COLS = "id, post_id, content, author, created_at"
# 수정 가능한 필드 -> (라벨, 최대 길이)
POST_TEXT_FIELDS = {"title": ("서비스 이름", 200), "description": ("설명", 20_000), "author": ("저자", 50)}
POST_URL_FIELDS = {"github_url": "깃허브 링크", "demo_url": "데모 영상 링크", "deploy_url": "배포 링크"}


# ---------------- 오류 ----------------
class BoardError(Exception):
    """사용자에게 그대로 보여줄 수 있는 게시판 오류."""

    status = 400


class InvalidInput(BoardError):
    status = 422


class NotFound(BoardError):
    status = 404


class Forbidden(BoardError):
    status = 403


# ---------------- 도우미 ----------------
def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def topic(word: str) -> str:
    """'설명은', '링크는'처럼 받침에 맞는 주제 조사를 붙입니다."""
    last = word[-1]
    if "가" <= last <= "힣":
        return word + ("은" if (ord(last) - 0xAC00) % 28 else "는")
    return word + "은(는)"


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ROUNDS)
    return f"{salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    salt_hex, digest_hex = stored.split("$", 1)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), PBKDF2_ROUNDS)
    return hmac.compare_digest(digest.hex(), digest_hex)


def _require(value: str | None, field: str, max_len: int) -> str:
    value = (value or "").strip()
    if not value:
        raise InvalidInput(f"{topic(field)} 비어 있을 수 없습니다.")
    if len(value) > max_len:
        raise InvalidInput(f"{topic(field)} 최대 {max_len}자까지 입력할 수 있습니다.")
    return value


def _require_url(value: str | None, field: str, github: bool = False) -> str:
    value = _require(value, field, 500)
    parsed = urlparse(value)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise InvalidInput(f"{topic(field)} http:// 또는 https://로 시작하는 올바른 주소여야 합니다.")
    if github and parsed.hostname not in ("github.com", "www.github.com"):
        raise InvalidInput(f"{topic(field)} github.com 주소여야 합니다.")
    return value


def _validate_post_field(name: str, value: str | None) -> str:
    if name in POST_TEXT_FIELDS:
        label, max_len = POST_TEXT_FIELDS[name]
        return _require(value, label, max_len)
    return _require_url(value, POST_URL_FIELDS[name], github=name == "github_url")


def _check_new_password(password: str | None) -> str:
    if len(password or "") < 4:
        raise InvalidInput("비밀번호는 4자 이상이어야 합니다.")
    if len(password or "") > 100:
        raise InvalidInput("비밀번호는 100자 이하여야 합니다.")
    return password  # type: ignore[return-value]


def _is_postgres(target: str) -> bool:
    return target.startswith(("postgres://", "postgresql://"))


class _Runner:
    """sqlite3와 psycopg의 차이(자리표시자 ? / %s)를 감춥니다."""

    def __init__(self, conn: Any, postgres: bool) -> None:
        self.conn = conn
        self.postgres = postgres

    def _sql(self, sql: str) -> str:
        return sql.replace("?", "%s") if self.postgres else sql

    def all(self, sql: str, params: tuple | list = ()) -> list[dict[str, Any]]:
        return [dict(r) for r in self.conn.execute(self._sql(sql), params).fetchall()]

    def one(self, sql: str, params: tuple | list = ()) -> dict[str, Any] | None:
        row = self.conn.execute(self._sql(sql), params).fetchone()
        return dict(row) if row is not None else None

    def run(self, sql: str, params: tuple | list = ()) -> int:
        return self.conn.execute(self._sql(sql), params).rowcount


class BoardStore:
    """게시글/댓글 저장소.

    target: ':memory:'(기본, 테스트용), SQLite 파일 경로, 또는 Postgres URL.
    """

    def __init__(self, target: str | Path = ":memory:") -> None:
        self.target = str(target)
        self.postgres = _is_postgres(self.target)
        self._lock = threading.RLock()
        if self.postgres:
            import psycopg  # noqa: F401  (Postgres를 쓸 때만 필요)

            with self._tx() as db:
                for stmt in SCHEMA_PG.split(";"):
                    if stmt.strip():
                        db.run(stmt)
            return

        if self.target != ":memory:":
            Path(self.target).parent.mkdir(parents=True, exist_ok=True)
        self._sqlite = sqlite3.connect(self.target, check_same_thread=False)
        self._sqlite.row_factory = sqlite3.Row
        self._sqlite.execute("PRAGMA foreign_keys = ON")
        cols = {r["name"] for r in self._sqlite.execute("PRAGMA table_info(posts)")}
        if cols and "github_url" not in cols:
            raise RuntimeError(
                f"{self.target}은(는) 이전 형식의 게시판 DB입니다. 다른 BOARD_DB_PATH를 쓰거나 파일을 옮긴 뒤 다시 실행하세요."
            )
        self._sqlite.executescript(SCHEMA_SQLITE)

    @contextmanager
    def _tx(self) -> Iterator[_Runner]:
        """한 트랜잭션. 성공하면 커밋, 예외가 나면 롤백합니다."""
        if self.postgres:
            import psycopg
            from psycopg.rows import dict_row

            # 서버리스 환경이라 작업마다 연결을 새로 엽니다(유휴 연결 끊김 방지).
            with psycopg.connect(self.target, row_factory=dict_row, connect_timeout=10) as conn:
                yield _Runner(conn, True)
        else:
            with self._lock, self._sqlite:
                yield _Runner(self._sqlite, False)

    # ---------- 게시글 ----------
    def create_post(
        self,
        title: str,
        description: str,
        author: str,
        github_url: str,
        demo_url: str,
        deploy_url: str,
        password: str,
        board: str = "free",
    ) -> dict[str, Any]:
        fields = {
            "title": title,
            "description": description,
            "author": author,
            "github_url": github_url,
            "demo_url": demo_url,
            "deploy_url": deploy_url,
        }
        values = {k: _validate_post_field(k, v) for k, v in fields.items()}
        values["board"] = _require(board, "게시판", 30)
        values["password_hash"] = hash_password(_check_new_password(password))
        values["created_at"] = values["updated_at"] = _now()
        cols = ", ".join(values)
        marks = ", ".join("?" * len(values))
        with self._tx() as db:
            row = db.one(f"INSERT INTO posts ({cols}) VALUES ({marks}) RETURNING {POST_COLS}", list(values.values()))
        return row  # type: ignore[return-value]

    def list_posts(
        self, board: str | None = None, keyword: str | None = None, page: int = 1, page_size: int = 10
    ) -> dict[str, Any]:
        page = max(1, page)
        page_size = min(max(1, page_size), 100)
        where, params = [], []
        if board:
            where.append("p.board = ?")
            params.append(board)
        if keyword and keyword.strip():
            where.append("(LOWER(p.title) LIKE ? OR LOWER(p.description) LIKE ? OR LOWER(p.author) LIKE ?)")
            params += [f"%{keyword.strip().lower()}%"] * 3
        clause = f"WHERE {' AND '.join(where)}" if where else ""
        with self._tx() as db:
            total = db.one(f"SELECT COUNT(*) AS n FROM posts p {clause}", params)["n"]  # type: ignore[index]
            rows = db.all(
                "SELECT p.id, p.board, p.title, p.author, p.github_url, p.demo_url, p.deploy_url, p.views, p.likes,"
                " p.created_at, SUBSTR(p.description, 1, 300) AS summary,"
                " (SELECT COUNT(*) FROM comments c WHERE c.post_id = p.id) AS comment_count"
                f" FROM posts p {clause} ORDER BY p.id DESC LIMIT ? OFFSET ?",
                [*params, page_size, (page - 1) * page_size],
            )
        return {
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": (total + page_size - 1) // page_size,
            "posts": rows,
        }

    def get_post(self, post_id: int, increase_views: bool = True) -> dict[str, Any]:
        with self._tx() as db:
            if increase_views:
                db.run("UPDATE posts SET views = views + 1 WHERE id = ?", (post_id,))
            post = self._find_post(db, post_id)
            post["comments"] = db.all(
                f"SELECT {COMMENT_COLS} FROM comments WHERE post_id = ? ORDER BY id", (post_id,)
            )
        return post

    def update_post(self, post_id: int, password: str | None, admin: bool = False, **changes: str | None) -> dict[str, Any]:
        unknown = set(changes) - set(POST_TEXT_FIELDS) - set(POST_URL_FIELDS)
        if unknown:
            raise InvalidInput(f"수정할 수 없는 항목입니다: {', '.join(sorted(unknown))}")
        values = {k: _validate_post_field(k, v) for k, v in changes.items() if v is not None}
        if not values:
            raise InvalidInput("수정할 항목을 하나 이상 입력하세요.")
        values["updated_at"] = _now()
        sets = ", ".join(f"{k} = ?" for k in values)  # k는 위에서 허용한 이름만
        with self._tx() as db:
            if admin:
                self._find_post(db, post_id)
            else:
                self._verify(db, "posts", post_id, password, "게시글")
            db.run(f"UPDATE posts SET {sets} WHERE id = ?", [*values.values(), post_id])
            return self._find_post(db, post_id)

    def delete_post(self, post_id: int, password: str | None = None, admin: bool = False) -> None:
        """작성자 비밀번호 또는 관리자 권한(admin=True)으로 삭제합니다. 댓글도 함께 지워집니다."""
        with self._tx() as db:
            if admin:
                self._find_post(db, post_id)
            else:
                self._verify(db, "posts", post_id, password, "게시글")
            db.run("DELETE FROM posts WHERE id = ?", (post_id,))

    def like_post(self, post_id: int) -> int:
        with self._tx() as db:
            if db.run("UPDATE posts SET likes = likes + 1 WHERE id = ?", (post_id,)) == 0:
                raise NotFound(f"{post_id}번 게시글이 없습니다.")
            return self._find_post(db, post_id)["likes"]

    def list_boards(self) -> list[dict[str, Any]]:
        with self._tx() as db:
            return db.all("SELECT board, COUNT(*) AS post_count FROM posts GROUP BY board ORDER BY board")

    # ---------- 댓글 ----------
    def add_comment(
        self, post_id: int, content: str, author: str | None = None, password: str | None = None
    ) -> dict[str, Any]:
        """댓글. 이름을 비우면 '익명', 비밀번호를 비우면 관리자만 지울 수 있습니다."""
        values = (
            _require(content, "댓글", 2_000),
            _require(author, "작성자", 50) if (author or "").strip() else "익명",
            hash_password(_check_new_password(password)) if password else NO_PASSWORD,
        )
        with self._tx() as db:
            self._find_post(db, post_id)  # 존재 확인
            return db.one(  # type: ignore[return-value]
                "INSERT INTO comments (post_id, content, author, password_hash, created_at)"
                f" VALUES (?, ?, ?, ?, ?) RETURNING {COMMENT_COLS}",
                (post_id, *values, _now()),
            )

    def list_comments(self, post_id: int) -> list[dict[str, Any]]:
        with self._tx() as db:
            return db.all(f"SELECT {COMMENT_COLS} FROM comments WHERE post_id = ? ORDER BY id", (post_id,))

    def delete_comment(self, comment_id: int, password: str | None = None, admin: bool = False) -> None:
        with self._tx() as db:
            if admin:
                if db.one("SELECT id FROM comments WHERE id = ?", (comment_id,)) is None:
                    raise NotFound(f"{comment_id}번 댓글이 없습니다.")
            else:
                self._verify(db, "comments", comment_id, password, "댓글")
            db.run("DELETE FROM comments WHERE id = ?", (comment_id,))

    # ---------- 내부 ----------
    @staticmethod
    def _find_post(db: _Runner, post_id: int) -> dict[str, Any]:
        row = db.one(f"SELECT {POST_COLS} FROM posts WHERE id = ?", (post_id,))
        if row is None:
            raise NotFound(f"{post_id}번 게시글이 없습니다.")
        return row

    @staticmethod
    def _verify(db: _Runner, table: str, row_id: int, password: str | None, label: str) -> None:
        row = db.one(f"SELECT password_hash FROM {table} WHERE id = ?", (row_id,))
        if row is None:
            raise NotFound(f"{row_id}번 {label}이(가) 없습니다.")
        if row["password_hash"] == NO_PASSWORD:
            raise Forbidden(f"비밀번호 없이 쓴 {label}이라 관리자만 지울 수 있습니다.")
        if not password:
            raise Forbidden("비밀번호를 입력하세요.")
        if not verify_password(password, row["password_hash"]):
            raise Forbidden("비밀번호가 맞지 않습니다.")
