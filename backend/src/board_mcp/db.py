"""웹 서비스 소개 게시판 저장소.

- 로컬/테스트: SQLite (경로 또는 ':memory:')
- 배포(Vercel): Postgres (postgres:// 또는 postgresql:// URL, 예: Neon)

연결은 SQLAlchemy 엔진(연결 풀)이 관리하고, 스키마는 Alembic 마이그레이션(migrations/)으로 관리합니다.
저장소를 열 때 마이그레이션을 head까지 자동 적용합니다(Postgres는 advisory lock으로 동시 실행 방지).
Postgres 드라이버(psycopg)는 Postgres URL을 쓸 때만 불러옵니다.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import urlparse

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

PBKDF2_ROUNDS = 200_000  # 이전 해시(salt$digest) 확인용. 새 해시는 Argon2id
_ARGON2 = PasswordHasher()  # Argon2id, OWASP 권장 수준(m=64MiB, t=3, p=4)
NO_PASSWORD = "!"  # 비밀번호 없이 쓴 댓글 표시 (해시와 겹치지 않음)
POST_COLS = (
    "id, board, title, description, author, github_url, demo_url, deploy_url,"
    " views, likes, created_at, updated_at, owner_id"
)
COMMENT_COLS = "id, post_id, content, author, created_at, owner_id"
MIGRATIONS_DIR = Path(__file__).parent / "migrations"
MIGRATION_LOCK_ID = 7_274_001  # Postgres advisory lock 번호(마이그레이션 동시 실행 방지)
DEFAULT_DB = Path.home() / ".board-mcp" / "board.db"
# Neon/Vercel 연동이 쓰는 이름이 여러 가지라 차례로 찾습니다. 풀링(pgbouncer) 주소를 먼저 씁니다.
DB_ENV_NAMES = ("DATABASE_URL", "POSTGRES_URL", "DATABASE_URL_UNPOOLED", "POSTGRES_URL_NON_POOLING")


def database_target() -> str:
    for name in DB_ENV_NAMES:
        if os.environ.get(name):
            return os.environ[name]
    return os.environ.get("BOARD_DB_PATH", str(DEFAULT_DB))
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
    return _ARGON2.hash(password)


def _legacy_hash(password: str) -> str:
    """이전 형식(PBKDF2-SHA256). 테스트와 이전 데이터 확인용."""
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ROUNDS)
    return f"{salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    if stored.startswith("$argon2"):
        try:
            return _ARGON2.verify(stored, password)
        except (VerificationError, InvalidHashError):
            return False
    salt_hex, digest_hex = stored.split("$", 1)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), PBKDF2_ROUNDS)
    return hmac.compare_digest(digest.hex(), digest_hex)


def needs_rehash(stored: str) -> bool:
    return not stored.startswith("$argon2") or _ARGON2.check_needs_rehash(stored)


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


def _public(row: dict[str, Any], viewer: str | None = None) -> dict[str, Any]:
    """owner_id(계정 식별자)는 응답에 내보내지 않고, 로그인 작성 여부(verified)와 내 글 여부(mine)로 바꿉니다."""
    owner = row.pop("owner_id", None)
    row["verified"] = owner is not None
    row["mine"] = owner is not None and viewer is not None and owner == viewer
    return row


def _is_postgres(target: str) -> bool:
    return target.startswith(("postgres://", "postgresql://"))


class _Runner:
    """SQLAlchemy 연결 위에서 드라이버 SQL을 실행합니다. sqlite3와 psycopg의 자리표시자(? / %s) 차이를 감춥니다."""

    def __init__(self, conn: sa.Connection, postgres: bool) -> None:
        self.conn = conn
        self.postgres = postgres

    def _exec(self, sql: str, params: tuple | list) -> sa.CursorResult:
        return self.conn.exec_driver_sql(sql.replace("?", "%s") if self.postgres else sql, tuple(params))

    def all(self, sql: str, params: tuple | list = ()) -> list[dict[str, Any]]:
        return [dict(r) for r in self._exec(sql, params).mappings().all()]

    def one(self, sql: str, params: tuple | list = ()) -> dict[str, Any] | None:
        row = self._exec(sql, params).mappings().first()
        return dict(row) if row is not None else None

    def run(self, sql: str, params: tuple | list = ()) -> int:
        return self._exec(sql, params).rowcount


def _make_engine(target: str, postgres: bool) -> sa.Engine:
    if postgres:
        url = sa.make_url("postgresql+psycopg://" + target.split("://", 1)[1])
        # 서버리스: 인스턴스마다 작은 풀. 끊긴 연결은 pre_ping으로 걸러 냅니다.
        # prepare_threshold=None: Neon 풀러(pgbouncer, transaction 모드)와 충돌하지 않도록 서버측 prepared statement 끔
        return sa.create_engine(url, pool_size=2, max_overflow=3, pool_pre_ping=True, pool_recycle=300,
                                connect_args={"connect_timeout": 10, "prepare_threshold": None})
    if target == ":memory:":
        engine = sa.create_engine("sqlite://", poolclass=sa.pool.StaticPool,
                                  connect_args={"check_same_thread": False})
    else:
        Path(target).parent.mkdir(parents=True, exist_ok=True)
        engine = sa.create_engine(sa.URL.create("sqlite", database=target),
                                  connect_args={"check_same_thread": False})

    @sa.event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn: Any, _: Any) -> None:
        dbapi_conn.execute("PRAGMA foreign_keys = ON")

    return engine


def migrate(engine: sa.Engine, postgres: bool) -> None:
    """Alembic 마이그레이션을 head까지 적용합니다."""
    cfg = Config()
    cfg.set_main_option("script_location", str(MIGRATIONS_DIR))
    with engine.begin() as conn:
        if postgres:
            conn.exec_driver_sql(f"SELECT pg_advisory_xact_lock({MIGRATION_LOCK_ID})")
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")


class BoardStore:
    """게시글/댓글 저장소.

    target: ':memory:'(기본, 테스트용), SQLite 파일 경로, 또는 Postgres URL.
    """

    def __init__(self, target: str | Path = ":memory:") -> None:
        self.target = str(target)
        self.postgres = _is_postgres(self.target)
        self._lock = threading.RLock()
        self._engine = _make_engine(self.target, self.postgres)
        insp = sa.inspect(self._engine)
        if insp.has_table("posts") and "github_url" not in {c["name"] for c in insp.get_columns("posts")}:
            raise RuntimeError(
                f"{self.target}은(는) 이전 형식의 게시판 DB입니다. 다른 BOARD_DB_PATH를 쓰거나 파일을 옮긴 뒤 다시 실행하세요."
            )
        if os.environ.get("BOARD_AUTO_MIGRATE", "1") != "0":
            migrate(self._engine, self.postgres)

    @contextmanager
    def _tx(self) -> Iterator[_Runner]:
        """한 트랜잭션. 성공하면 커밋, 예외가 나면 롤백합니다."""
        if self.postgres:
            with self._engine.begin() as conn:  # 풀에서 연결을 빌려 한 트랜잭션
                yield _Runner(conn, True)
        else:
            with self._lock, self._engine.begin() as conn:  # SQLite는 쓰기를 한 번에 하나씩
                yield _Runner(conn, False)

    # ---------- 게시글 ----------
    def create_post(
        self,
        title: str,
        description: str,
        author: str,
        github_url: str,
        demo_url: str,
        deploy_url: str,
        password: str | None,
        board: str = "free",
        owner_id: str | None = None,
    ) -> dict[str, Any]:
        """owner_id(로그인 계정)가 있으면 비밀번호는 선택입니다. 없으면 4자 이상 비밀번호가 필요합니다."""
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
        if owner_id and not password:
            values["password_hash"] = NO_PASSWORD
        else:
            values["password_hash"] = hash_password(_check_new_password(password))
        values["owner_id"] = owner_id
        values["created_at"] = values["updated_at"] = _now()
        cols = ", ".join(values)
        marks = ", ".join("?" * len(values))
        with self._tx() as db:
            row = db.one(f"INSERT INTO posts ({cols}) VALUES ({marks}) RETURNING {POST_COLS}", list(values.values()))
        return _public(row, owner_id)  # type: ignore[arg-type]

    def list_posts(
        self, board: str | None = None, keyword: str | None = None, page: int = 1, page_size: int = 10,
        viewer: str | None = None,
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
                " p.created_at, p.owner_id, SUBSTR(p.description, 1, 300) AS summary,"
                " (SELECT COUNT(*) FROM comments c WHERE c.post_id = p.id) AS comment_count"
                f" FROM posts p {clause} ORDER BY p.id DESC LIMIT ? OFFSET ?",
                [*params, page_size, (page - 1) * page_size],
            )
        return {
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": (total + page_size - 1) // page_size,
            "posts": [_public(r, viewer) for r in rows],
        }

    def get_post(self, post_id: int, increase_views: bool = True, viewer: str | None = None) -> dict[str, Any]:
        with self._tx() as db:
            if increase_views:
                db.run("UPDATE posts SET views = views + 1 WHERE id = ?", (post_id,))
            post = _public(self._find_post(db, post_id), viewer)
            post["comments"] = [
                _public(c, viewer)
                for c in db.all(f"SELECT {COMMENT_COLS} FROM comments WHERE post_id = ? ORDER BY id", (post_id,))
            ]
        return post

    def update_post(
        self, post_id: int, password: str | None, admin: bool = False, owner_id: str | None = None, **changes: str | None
    ) -> dict[str, Any]:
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
                self._verify(db, "posts", post_id, password, "게시글", owner_id)
            db.run(f"UPDATE posts SET {sets} WHERE id = ?", [*values.values(), post_id])
            return _public(self._find_post(db, post_id), owner_id)

    def delete_post(
        self, post_id: int, password: str | None = None, admin: bool = False, owner_id: str | None = None
    ) -> None:
        """작성자 비밀번호, 작성한 로그인 계정(owner_id), 또는 관리자 권한으로 삭제합니다. 댓글도 함께 지워집니다."""
        with self._tx() as db:
            if admin:
                self._find_post(db, post_id)
            else:
                self._verify(db, "posts", post_id, password, "게시글", owner_id)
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
        self, post_id: int, content: str, author: str | None = None, password: str | None = None,
        owner_id: str | None = None,
    ) -> dict[str, Any]:
        """댓글. 이름을 비우면 '익명', 비밀번호를 비우면 관리자만 지울 수 있습니다."""
        values = (
            _require(content, "댓글", 2_000),
            _require(author, "작성자", 50) if (author or "").strip() else "익명",
            hash_password(_check_new_password(password)) if password else NO_PASSWORD,
        )
        with self._tx() as db:
            self._find_post(db, post_id)  # 존재 확인
            row = db.one(
                "INSERT INTO comments (post_id, content, author, password_hash, owner_id, created_at)"
                f" VALUES (?, ?, ?, ?, ?, ?) RETURNING {COMMENT_COLS}",
                (post_id, *values, owner_id, _now()),
            )
        return _public(row, owner_id)  # type: ignore[arg-type]

    def list_comments(self, post_id: int, viewer: str | None = None) -> list[dict[str, Any]]:
        with self._tx() as db:
            rows = db.all(f"SELECT {COMMENT_COLS} FROM comments WHERE post_id = ? ORDER BY id", (post_id,))
        return [_public(r, viewer) for r in rows]

    def delete_comment(
        self, comment_id: int, password: str | None = None, admin: bool = False, owner_id: str | None = None
    ) -> None:
        with self._tx() as db:
            if admin:
                if db.one("SELECT id FROM comments WHERE id = ?", (comment_id,)) is None:
                    raise NotFound(f"{comment_id}번 댓글이 없습니다.")
            else:
                self._verify(db, "comments", comment_id, password, "댓글", owner_id)
            db.run("DELETE FROM comments WHERE id = ?", (comment_id,))

    # ---------- 내부 ----------
    @staticmethod
    def _find_post(db: _Runner, post_id: int) -> dict[str, Any]:
        row = db.one(f"SELECT {POST_COLS} FROM posts WHERE id = ?", (post_id,))
        if row is None:
            raise NotFound(f"{post_id}번 게시글이 없습니다.")
        return row

    @staticmethod
    def _verify(
        db: _Runner, table: str, row_id: int, password: str | None, label: str, owner_id: str | None = None
    ) -> None:
        row = db.one(f"SELECT password_hash, owner_id FROM {table} WHERE id = ?", (row_id,))
        if row is None:
            raise NotFound(f"{row_id}번 {label}이(가) 없습니다.")
        if owner_id and row["owner_id"] == owner_id:
            return  # 작성한 계정으로 로그인함
        if row["password_hash"] == NO_PASSWORD and row["owner_id"]:
            raise Forbidden(f"이 {label}은 작성한 Google 계정으로 로그인해야 수정·삭제할 수 있습니다.")
        if row["password_hash"] == NO_PASSWORD:
            raise Forbidden(f"비밀번호 없이 쓴 {label}이라 관리자만 지울 수 있습니다.")
        if not password:
            raise Forbidden("비밀번호를 입력하세요.")
        if not verify_password(password, row["password_hash"]):
            raise Forbidden("비밀번호가 맞지 않습니다.")
        if needs_rehash(row["password_hash"]):  # 이전 PBKDF2 해시를 Argon2id로 바꿔 둠
            db.run(f"UPDATE {table} SET password_hash = ? WHERE id = ?", (hash_password(password), row_id))
